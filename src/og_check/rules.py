"""The checks. Every finding has a stable code, a level and a plain-language message."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlparse

from .htmlscan import Page
from .images import probe

REQUIRED = ["og:title", "og:type", "og:image", "og:url"]  # the four properties the Open Graph protocol requires
CARD_TYPES = {"summary", "summary_large_image", "app", "player"}
SINGLE = ["og:title", "og:type", "og:url", "og:description", "og:site_name", "twitter:card"]


@dataclass(frozen=True)
class Issue:
    level: str  # error | warning | hint (hints never change the exit code)
    code: str
    message: str
    file: str = ""


@dataclass
class Settings:
    site_url: str | None = None
    min_side: int = 200
    rec_width: int = 1200
    rec_height: int = 630
    max_bytes: int = 5 * 1024 * 1024
    require: list[str] = field(default_factory=list)
    check_images: bool = True
    hints: bool = False  # the CLI turns hints on unless --no-hints
    title_max: int = 60
    description_max: int = 160


def _norm_url(u: str) -> str:
    p = urlparse(u.strip())
    return f"{p.scheme}://{p.netloc.lower()}{p.path.rstrip('/')}"


def _resolve(url: str, root: Path, page_file: Path, s: Settings) -> Path | str | None:
    """Local file for an image URL, 'external' for another host, None if it cannot be mapped."""
    parsed = urlparse(url)
    rel = None
    if parsed.scheme in ("http", "https"):
        if s.site_url and _norm_url(url).startswith(_norm_url(s.site_url)):
            rel = parsed.path[len(urlparse(s.site_url).path.rstrip("/")):]
        else:
            return "external"
    elif parsed.scheme:
        return None
    elif url.startswith("/"):
        rel = parsed.path
    else:
        candidate = (page_file.parent / unquote(parsed.path)).resolve()
        return candidate if _inside(candidate, root) else None
    candidate = (root / unquote(rel).lstrip("/")).resolve()
    return candidate if _inside(candidate, root) else None


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root.resolve())
        return True
    except ValueError:
        return False


def check_page(page: Page, file: str, page_file: Path, root: Path, s: Settings) -> list[Issue]:
    out: list[Issue] = []

    def add(level, code, msg):
        out.append(Issue(level, code, msg, file))

    for key in SINGLE:
        if len(page.all(key)) > 1:
            add("warning", "duplicate-tag", f"{key} appears {len(page.all(key))} times; platforms use only one of them")
    for m in page.metas:
        k = m.key.lower()
        if m.attr == "name" and k.startswith(("og:", "article:", "fb:")):
            add("warning", "wrong-attribute", f'<meta name="{m.key}"> should be <meta property="{m.key}">')
        if m.attr == "property" and k.startswith("twitter:"):
            add("warning", "wrong-attribute", f'<meta property="{m.key}"> should be <meta name="{m.key}">')

    props = {key: page.get(key) for key in set(REQUIRED + s.require + ["og:description", "twitter:card"])}
    for key in REQUIRED + [r for r in s.require if r not in REQUIRED]:
        tags = page.all(key)
        if not tags:
            add("error", "missing-tag", f"missing {key}")
        elif not props[key]:
            add("error", "empty-tag", f"{key} is present but empty")
    if not page.get("og:description"):
        add("warning", "missing-description", "missing og:description; link previews show no summary")

    url = page.get("og:url")
    if url:
        if not urlparse(url).scheme:
            add("error", "url-not-absolute", f"og:url must be an absolute URL, got {url!r}")
        elif page.canonical and urlparse(page.canonical).scheme and _norm_url(page.canonical) != _norm_url(url):
            add("warning", "url-canonical-mismatch", f"og:url ({url}) differs from <link rel=canonical> ({page.canonical})")

    card = page.get("twitter:card")
    img = page.get("og:image")
    twitter_img = page.get("twitter:image")
    if card is None:
        add("warning", "twitter-card-missing", "no twitter:card; X shows a plain link or a small card")
    elif card not in CARD_TYPES:
        add("error", "twitter-card-invalid", f"twitter:card={card!r}; expected one of {sorted(CARD_TYPES)}")
    elif card == "summary_large_image" and not (img or twitter_img):
        add("error", "twitter-large-no-image", "twitter:card is summary_large_image but there is no og:image or twitter:image")

    for label, value in (("og:image", img), ("twitter:image", twitter_img)):
        if value:
            out += _check_image(label, value, page, file, page_file, root, s, card)
    if s.hints:
        out += length_hints(page, file, s)
    return out


def length_hints(page: Page, file: str, s: Settings) -> list[Issue]:
    """Search-snippet length hints for <title> and <meta name="description">. Hints only."""
    out = []
    title = page.title
    if not title:
        out.append(Issue("hint", "title-missing", "no <title>; search results and browser tabs fall back to the URL", file))
    elif len(title) > s.title_max:
        out.append(Issue("hint", "title-long", f"<title> is {len(title)} characters; search results often cut titles after about {s.title_max}", file))
    desc = next((m.content.strip() for m in page.metas if m.attr == "name" and m.key.lower() == "description"), None)
    if not desc:
        out.append(Issue("hint", "meta-description-missing", 'no <meta name="description">; search engines pick a snippet from the page text', file))
    elif len(desc) > s.description_max:
        out.append(Issue("hint", "meta-description-long", f'<meta name="description"> is {len(desc)} characters; snippets are often cut after about {s.description_max}', file))
    return out


def _check_image(label, value, page, file, page_file, root, s, card) -> list[Issue]:
    out: list[Issue] = []

    def add(level, code, msg):
        out.append(Issue(level, code, msg, file))

    scheme = urlparse(value).scheme
    if not scheme:
        add("error", "image-not-absolute", f"{label} must be an absolute URL (https://...), got {value!r}")
    elif scheme == "http":
        add("warning", "image-http", f"{label} uses http://; use https://")
    if not s.check_images:
        return out
    target = _resolve(value, root, page_file, s)
    if target == "external":
        return out  # nothing local to inspect; the report says so in --verbose
    if target is None:
        add("warning", "image-unmapped", f"{label} {value!r} cannot be mapped to a file in the build folder")
        return out
    if not target.exists():
        add("error", "image-missing-file", f"{label} points to a file that does not exist in the build: {target.relative_to(root.resolve())}")
        return out
    data = target.read_bytes()
    info = probe(data)
    if info is None:
        add("warning", "image-unreadable", f"{label}: {target.name} is not a PNG, JPEG, GIF, WebP or SVG file")
        return out
    fmt, w, h = info
    if fmt == "svg":
        add("warning", "image-svg", f"{label} is an SVG; Facebook, X and most messengers do not render SVG previews")
        return out
    if min(w, h) < s.min_side:
        add("error", "image-too-small", f"{label} is {w}x{h}; platforms ignore images under {s.min_side}x{s.min_side}")
    elif w < s.rec_width or h < s.rec_height:
        add("warning", "image-below-recommended", f"{label} is {w}x{h}; {s.rec_width}x{s.rec_height} is the usual recommendation for large cards")
    if len(data) > s.max_bytes:
        add("warning", "image-heavy", f"{label} is {len(data) / 1048576:.1f} MB; some platforms refuse images over {s.max_bytes // 1048576} MB")
    if label == "og:image" and card == "summary_large_image" and h and not 1.6 <= w / h <= 2.2:
        add("warning", "image-ratio", f"{label} is {w}x{h}; large cards crop to about 1.91:1")
    if label == "og:image":
        dw, dh = page.get("og:image:width"), page.get("og:image:height")
        for declared, actual, name in ((dw, w, "width"), (dh, h, "height")):
            if declared and declared.isdigit() and int(declared) != actual:
                add("warning", "image-size-mismatch", f"og:image:{name} says {declared} but the file is {actual}")
        if not page.get("og:image:alt") and not page.get("twitter:image:alt"):
            add("warning", "image-alt-missing", "no og:image:alt (or twitter:image:alt); link previews have no description for screen readers")
    return out
