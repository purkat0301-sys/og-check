"""Read a sitemap (or sitemap index) and map every listed URL to a file in the build folder."""

from __future__ import annotations

import gzip
import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlparse

_NS_LOC = re.compile(r"^\{[^}]*\}loc$|^loc$")
_DECL = re.compile(rb"<!DOCTYPE|<!ENTITY", re.IGNORECASE)
MAX_FILES = 200
MAX_BYTES = 50 * 1024 * 1024  # sitemaps.org limit, uncompressed


class SitemapError(Exception):
    pass


def _read_xml(path: Path) -> ET.Element:
    data = path.read_bytes()
    if data[:2] == b"\x1f\x8b":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
                data = gz.read(MAX_BYTES + 1)
        except (OSError, EOFError) as exc:
            raise SitemapError(f"{path.name}: not a valid gzip file ({exc})") from None
    if len(data) > MAX_BYTES:
        raise SitemapError(f"{path.name}: larger than 50 MB uncompressed, the sitemap protocol limit")
    if _DECL.search(data[:4096]):
        raise SitemapError(f"{path.name}: DOCTYPE or ENTITY declarations are not allowed in a sitemap")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise SitemapError(f"{path.name}: not well-formed XML ({exc})") from None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def url_to_rel(url: str, site_url: str | None) -> str | None:
    """Path inside the build folder for a URL on the site, or None when it is on another host."""
    p = urlparse(url.strip())
    if not p.scheme:
        return unquote(p.path).lstrip("/")
    if not site_url:
        return None
    base = urlparse(site_url)
    if p.netloc.lower() != base.netloc.lower() or p.scheme not in ("http", "https"):
        return None
    prefix = base.path.rstrip("/")
    path = unquote(p.path)
    if prefix and not (path == prefix or path.startswith(prefix + "/")):
        return None
    return path[len(prefix):].lstrip("/")


def page_for(rel: str, root: Path) -> Path | None:
    """The HTML file a static host would serve for a path: the file, dir/index.html or path.html
    (for a trailing slash: dir/index.html, then dir.html)."""
    root_r = root.resolve()
    candidates = []
    if rel == "" or rel.endswith("/"):
        candidates.append(rel + "index.html")
        if rel:
            candidates.append(rel.rstrip("/") + ".html")
    else:
        candidates += [rel, rel + "/index.html", rel + ".html"]
    for c in candidates:
        f = (root / c).resolve()
        try:
            f.relative_to(root_r)
        except ValueError:
            continue
        if f.is_file() and f.suffix.lower() in (".html", ".htm"):
            return f
    return None


def read_locs(sitemap: Path, root: Path, site_url: str | None) -> tuple[list[str], list[str]]:
    """All page URLs in a sitemap; child sitemaps of an index are followed when they are in the build.

    Returns (page URLs, problems). Problems are child sitemaps that cannot be found locally."""
    urls: list[str] = []
    problems: list[str] = []
    queue = [sitemap]
    seen: set[Path] = set()
    while queue:
        current = queue.pop(0)
        if current.resolve() in seen:
            continue
        seen.add(current.resolve())
        if len(seen) > MAX_FILES:
            raise SitemapError(f"more than {MAX_FILES} sitemap files; stopping")
        doc = _read_xml(current)
        kind = _local(doc.tag)
        if kind not in ("urlset", "sitemapindex"):
            raise SitemapError(f"{current.name}: root element is <{kind}>, expected <urlset> or <sitemapindex>")
        for entry in doc:
            loc = next((c.text.strip() for c in entry if _NS_LOC.match(c.tag) and c.text and c.text.strip()), None)
            if not loc:
                continue
            if kind == "urlset":
                urls.append(loc)
                continue
            rel = url_to_rel(loc, site_url)
            child = (root / rel).resolve() if rel is not None else None
            if child is not None:
                try:
                    child.relative_to(root.resolve())
                except ValueError:
                    child = None
            if child is None or not child.is_file():
                problems.append(loc)
            else:
                queue.append(child)
    return urls, problems
