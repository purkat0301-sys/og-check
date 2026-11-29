from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
from pathlib import Path

from . import __version__
from .htmlscan import scan
from .rules import Issue, Settings, check_page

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
                 require=[r.strip() for r in args.require.split(",") if r.strip()], check_images=not args.no_image_check)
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
    for f, root, name in pages:
        try:
            page = scan(f.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            print(f"error: cannot read {f}: {exc}", file=sys.stderr)
            return 2
        if page.refresh and not page.metas:
            skipped += 1  # redirect stub
            continue
        if page.noindex and not args.include_noindex:
            skipped += 1
            continue
        checked += 1
        issues += check_page(page, name, f, root, s)
    errors = [i for i in issues if i.level == "error"]
    warns = [i for i in issues if i.level == "warning"]
    if args.format == "json":
        print(json.dumps({"pages_checked": checked, "pages_skipped": skipped, "errors": len(errors), "warnings": len(warns),
                          "issues": [i.__dict__ for i in issues]}, indent=2))
    elif args.format == "github":
        for i in issues:
            print(f"::{'error' if i.level == 'error' else 'warning'} file={i.file},title=og-check {i.code}::{i.message}")
    else:
        color = use_color(sys.stdout)
        paint = (lambda c, t: f"\x1b[{c}m{t}\x1b[0m") if color else (lambda c, t: t)
        by_file: dict[str, list[Issue]] = {}
        for i in issues:
            by_file.setdefault(i.file, []).append(i)
        for name in sorted(by_file):
            print(paint("1", name))
            for i in sorted(by_file[name], key=lambda x: (x.level != "error", x.code)):
                tag = paint("31", "error  ") if i.level == "error" else paint("33", "warning")
                print(f"  {tag} {i.message}  {paint('2', '[' + i.code + ']')}")
        ok = checked - len(by_file)
        print(f"{checked} page(s) checked" + (f", {skipped} skipped" if skipped else "") + f": {ok} clean, "
              f"{len(errors)} error(s), {len(warns)} warning(s)")
    if errors or (args.strict and warns):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
