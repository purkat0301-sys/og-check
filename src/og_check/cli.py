from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .htmlscan import scan
from .rules import Issue, Settings, _norm_url, check_page
from .sitemap import SitemapError, page_for, read_locs, url_to_rel

SKIP_NAMES = {"404.html", "404.htm"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="og-check", description="Check Open Graph and Twitter card tags in built HTML.",
                                epilog="Exit codes: 0 clean, 1 errors (or warnings with --strict), 2 usage or read error.")
    p.add_argument("paths", nargs="+", help="a build folder (for example dist/ or _site/) or HTML files")
    p.add_argument("--site-url", help="your site's public URL, so absolute image URLs can be checked as files in the folder")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    p.add_argument("--require", default="", help="extra required tags, comma separated (for example og:site_name,twitter:image)")
    p.add_argument("--exclude", action="append", default=[], help="glob of files to skip, relative to the folder (repeatable)")
    p.add_argument("--no-image-check", action="store_true", help="do not open image files")
    p.add_argument("--min-side", type=int, default=200, help="smallest allowed image side in px (default 200)")
    p.add_argument("--max-image-mb", type=float, default=5.0, help="warn above this image size (default 5)")
    p.add_argument("--format", choices=["text", "json", "github"], default="text", help="github prints workflow annotations")
    p.add_argument("--include-noindex", action="store_true", help="also check pages with a noindex robots tag")
    p.add_argument("--sitemap", help="sitemap.xml (or a sitemap index, .xml.gz too) to check instead of every file: "
                   "each listed URL must exist in the build folder; needs --site-url")
    p.add_argument("--no-hints", action="store_true", help="hide <title> and meta description length hints")
    p.add_argument("--title-max", type=int, default=60, help="hint when <title> is longer (default 60 characters)")
    p.add_argument("--description-max", type=int, default=160, help="hint when the meta description is longer (default 160)")
    p.add_argument("--version", action="version", version=f"og-check {__version__}")
    return p


def find_pages(paths: list[str], excludes: list[str]) -> list[tuple[Path, Path, str]]:
    """Return (file, root, display name) for every HTML file."""
    found = []
    for item in paths:
        p = Path(item)
        if p.is_dir():
            for f in sorted(list(p.rglob("*.html")) + list(p.rglob("*.htm"))):
                rel = f.relative_to(p).as_posix()
                if f.name in SKIP_NAMES or any(fnmatch.fnmatch(rel, g) for g in excludes):
                    continue
                found.append((f, p, rel))
        elif p.is_file():
            found.append((p, p.parent, p.name))
        else:
            raise FileNotFoundError(item)
    return found


def use_color(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    force = os.environ.get("FORCE_COLOR", "")
    return (force not in ("", "0")) or stream.isatty()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    s = Settings(site_url=args.site_url, min_side=args.min_side, max_bytes=int(args.max_image_mb * 1048576),
                 require=[r.strip() for r in args.require.split(",") if r.strip()], check_images=not args.no_image_check,
                 hints=not args.no_hints, title_max=args.title_max, description_max=args.description_max)
    try:
        pages = find_pages(args.paths, args.exclude)
    except FileNotFoundError as exc:
        print(f"error: not found: {exc}", file=sys.stderr)
        return 2
    if not pages:
        print("error: no HTML files found", file=sys.stderr)
        return 2
    issues: list[Issue] = []
    checked = skipped = 0
    checked_names: set[str] = set()
    expected_url: dict[Path, str] = {}
    not_listed: list[str] = []
    if args.sitemap:
        roots = [Path(p) for p in args.paths if Path(p).is_dir()]
        if len(roots) != 1 or len(args.paths) != 1:
            print("error: --sitemap needs exactly one build folder as the path", file=sys.stderr)
            return 2
        if not args.site_url:
            print("error: --sitemap needs --site-url, so sitemap URLs can be mapped to files", file=sys.stderr)
            return 2
        root = roots[0]
        sm = Path(args.sitemap)
        if not sm.is_file() and (root / args.sitemap).is_file():
            sm = root / args.sitemap
        if not sm.is_file():
            print(f"error: not found: {args.sitemap}", file=sys.stderr)
            return 2
        try:
            locs, missing_children = read_locs(sm, root, args.site_url)
        except (SitemapError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        smname = sm.name
        for loc in missing_children:
            issues.append(Issue("error", "sitemap-child-missing", f"child sitemap {loc} is not in the build folder", smname))
        by_file = {f.resolve(): (f, r, n) for f, r, n in pages}
        selected = []
        seen_urls: set[str] = set()
        for loc in locs:
            key = _norm_url(loc)
            if key in seen_urls:
                issues.append(Issue("warning", "sitemap-duplicate", f"{loc} is listed more than once", smname))
                continue
            seen_urls.add(key)
            rel = url_to_rel(loc, args.site_url)
            if rel is None:
                issues.append(Issue("error", "sitemap-url-outside", f"{loc} is not under --site-url {args.site_url}", smname))
                continue
            f = page_for(rel, root)
            if f is None:
                issues.append(Issue("error", "sitemap-url-missing", f"{loc} is in the sitemap but no page for it is in the build", smname))
                continue
            entry = by_file.get(f.resolve())
            if entry is None:  # excluded with --exclude or a 404 page
                entry = (f, root, f.resolve().relative_to(root.resolve()).as_posix())
            selected.append(entry)
            expected_url[f.resolve()] = loc
        not_listed = sorted(n for f, r, n in pages if f.resolve() not in expected_url)
        pages = selected
    for f, root, name in pages:
        try:
            page = scan(f.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            print(f"error: cannot read {f}: {exc}", file=sys.stderr)
            return 2
        loc = expected_url.get(f.resolve())
        if page.refresh and not page.metas:
            skipped += 1  # redirect stub
            if loc:
                issues.append(Issue("warning", "sitemap-redirect", f"listed in the sitemap as {loc} but the page is a redirect", name))
            continue
        if page.noindex and not args.include_noindex:
            skipped += 1
            if loc:
                issues.append(Issue("warning", "sitemap-noindex", f"listed in the sitemap as {loc} but the page says noindex", name))
            continue
        checked += 1
        checked_names.add(name)
        issues += check_page(page, name, f, root, s)
        og_url = page.get("og:url")
        if loc and og_url and urlparse(og_url).scheme and _norm_url(og_url) != _norm_url(loc):
            issues.append(Issue("warning", "sitemap-og-url-mismatch", f"og:url ({og_url}) differs from the sitemap URL ({loc})", name))
    errors = [i for i in issues if i.level == "error"]
    warns = [i for i in issues if i.level == "warning"]
    hints = [i for i in issues if i.level == "hint"]
    if args.format == "json":
        out = {"pages_checked": checked, "pages_skipped": skipped, "errors": len(errors), "warnings": len(warns),
               "hints": len(hints), "issues": [i.__dict__ for i in issues]}
        if args.sitemap:
            out["not_in_sitemap"] = not_listed
        print(json.dumps(out, indent=2))
    elif args.format == "github":
        for i in issues:
            kind = {"error": "error", "warning": "warning"}.get(i.level, "notice")
            print(f"::{kind} file={i.file},title=og-check {i.code}::{i.message}")
    else:
        color = use_color(sys.stdout)
        paint = (lambda c, t: f"\x1b[{c}m{t}\x1b[0m") if color else (lambda c, t: t)
        by_file: dict[str, list[Issue]] = {}
        for i in issues:
            by_file.setdefault(i.file, []).append(i)
        for name in sorted(by_file):
            print(paint("1", name))
            for i in sorted(by_file[name], key=lambda x: ({"error": 0, "warning": 1}.get(x.level, 2), x.code)):
                tag = paint("31", "error  ") if i.level == "error" else paint("33", "warning") if i.level == "warning" \
                    else paint("36", "hint   ")
                print(f"  {tag} {i.message}  {paint('2', '[' + i.code + ']')}")
        ok = checked - len({i.file for i in issues if i.level != "hint"} & checked_names)
        print(f"{checked} page(s) checked" + (f", {skipped} skipped" if skipped else "") + f": {ok} clean, "
              f"{len(errors)} error(s), {len(warns)} warning(s)" + (f", {len(hints)} hint(s)" if hints else ""))
        if args.sitemap and not_listed:
            print(f"{len(not_listed)} HTML page(s) in the build are not in the sitemap (see --format json)")
    if errors or (args.strict and warns):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
