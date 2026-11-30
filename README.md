> **Need to know your link previews will work before you deploy? Start here.**
> og-check reads your built HTML, checks the Open Graph and Twitter card tags, and opens the image files they point to. It fails the build when a share would look broken.

<div align="center">

# og-check

**Catch broken link previews (Open Graph and Twitter cards) in CI, not on launch day.**

[![CI](https://github.com/purkat0301-sys/og-check/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/og-check/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

<img src="docs/report.svg" alt="og-check listing errors and warnings per page of an example site" width="900">

<sub>Real output on the fictional site in <a href="examples/site">examples/site</a>, made with <a href="https://github.com/purkat0301-sys/readme-shots">readme-shots</a>.</sub>

</div>

---

## Why

You post the link, and the preview is a grey box: the image path was relative, the file was never copied into the build, or `og:url` points at the wrong page. Browser-based debuggers check one URL at a time, after the site is live. og-check checks every page of the **build folder** before it is.

- **Whole site at once.** Point it at `dist/`, `_site/` or `public/`.
- **Looks inside the images.** Missing file, under 200x200, below the usual 1200x630, declared size not matching the file, heavy file, SVG, wrong aspect ratio for a large card. Reads PNG, JPEG, GIF and WebP headers itself.
- **Catches the classic typos**: `name=` instead of `property=` (and the reverse for Twitter), a card type that does not exist, `og:url` that disagrees with the canonical link, duplicate tags.
- **Checks your sitemap against the build** (`--sitemap`): every listed URL must have a page, listed pages must not be redirects or `noindex`, and `og:url` should match the listed URL.
- **Search snippet hints**: `<title>` over 60 characters, missing or over-long meta description. Hints never fail a build.
- **CI friendly**: exit code, `--format github` annotations, JSON.
- **Offline and dependency-free.** No network calls.

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/og-check

og-check dist/ --site-url https://example.com
```

`--site-url` lets og-check turn `https://example.com/img/card.png` into `dist/img/card.png` and inspect that file. Without it, absolute image URLs are treated as external and not opened.

## What it checks

| Code | Level | Meaning |
|---|---|---|
| `missing-tag`, `empty-tag` | error | One of `og:title`, `og:type`, `og:image`, `og:url` (the four the Open Graph protocol requires) is absent or empty |
| `image-not-absolute` | error | `og:image` must be a full URL |
| `image-missing-file` | error | The image is not in the build folder |
| `image-too-small` | error | Under 200x200 px |
| `url-not-absolute` | error | `og:url` must be a full URL |
| `twitter-card-invalid`, `twitter-large-no-image` | error | Unknown card type, or a large card without any image |
| `image-below-recommended` | warning | Under 1200x630 px |
| `image-ratio`, `image-heavy`, `image-svg`, `image-http`, `image-size-mismatch` | warning | Aspect ratio far from 1.91:1 on a large card; over 5 MB; SVG; `http://`; `og:image:width/height` not matching the file |
| `image-alt-missing` | warning | No `og:image:alt` or `twitter:image:alt` |
| `missing-description`, `twitter-card-missing` | warning | No `og:description`; no `twitter:card` |
| `url-canonical-mismatch`, `duplicate-tag`, `wrong-attribute` | warning | Tag conflicts and attribute typos |
| `sitemap-url-missing`, `sitemap-url-outside`, `sitemap-child-missing` | error | With `--sitemap`: a listed URL has no page in the build, is not under `--site-url`, or a child sitemap of an index is not in the build |
| `sitemap-redirect`, `sitemap-noindex`, `sitemap-og-url-mismatch`, `sitemap-duplicate` | warning | With `--sitemap`: a listed page is a redirect stub or `noindex`, its `og:url` differs from the listed URL, or a URL is listed twice |
| `title-missing`, `title-long`, `meta-description-missing`, `meta-description-long` | hint | Search-snippet length hints (defaults 60 and 160 characters); never change the exit code |

The numeric limits come from common platform guidance and change over time; override them with `--min-side` and `--max-image-mb`, and treat the warnings as advice.

## Check a sitemap against the build

```bash
og-check dist/ --site-url https://example.com --sitemap sitemap.xml
```

<img src="docs/sitemap.svg" alt="og-check checking the example site's sitemap: one listed URL has no page, one is a redirect" width="900">

Only the pages the sitemap lists are checked. A URL maps to the file a static host would serve: the file itself, `dir/index.html`, or `name.html`. Sitemap indexes and `.xml.gz` files are followed when the child sitemaps are in the build folder. Pages in the build that the sitemap does not list are counted, and listed under `not_in_sitemap` in `--format json`.

## Use it in CI

```yaml
- run: pip install git+https://github.com/purkat0301-sys/og-check
- run: og-check dist/ --site-url https://example.com --format github --exclude 'drafts/*'
```

`--strict` makes warnings fail the build too. `--require og:site_name,twitter:image` adds your own required tags.

## Options

| Option | Meaning |
|---|---|
| `--site-url URL` | Your public URL, to map absolute image URLs to files in the folder |
| `--strict` | Exit 1 on warnings as well as errors |
| `--require TAGS` | Extra required tags, comma separated |
| `--exclude GLOB` | Skip files (relative path, repeatable). `404.html`, `noindex` pages and meta-refresh redirect stubs are skipped automatically; `--include-noindex` checks noindex pages |
| `--no-image-check`, `--min-side PX`, `--max-image-mb MB` | Image checks |
| `--sitemap FILE` | Check the URLs a sitemap (or sitemap index, `.xml.gz` too) lists, instead of every file; needs `--site-url` and one build folder |
| `--no-hints`, `--title-max N`, `--description-max N` | Hide the title and description hints, or change their limits |
| `--format text\|json\|github` | Output format (`github` prints hints as notices) |

Exit codes: `0` clean, `1` errors (or warnings with `--strict`), `2` usage or read error.

## Limitations

- It reads **static HTML** only. Pages that add their tags with JavaScript in the browser are not seen, which is also true for most link-preview crawlers.
- It cannot know what Facebook, X, LinkedIn or Slack will actually render today; their crawlers and rules change. Use their debuggers for a final look, and og-check to catch the mistakes before that.
- External images (other hosts) are not fetched, so nothing is checked about them beyond the URL.
- Only core Open Graph and Twitter card tags are checked. Article, product and video properties are not validated.
- `--sitemap` reads local files only; it does not fetch a live sitemap. Search engines' own title and snippet cut-offs are measured in pixels and change; the character limits are rough guides.
- Tested on small made-up sites, not on large production builds.

## Compared with other options

- **Platform debuggers** (Facebook Sharing Debugger, X/LinkedIn inspectors) show the real result for one live URL; og-check covers a whole build before deploy.
- **[hartez/OpenGraphChecker](https://github.com/hartez/OpenGraphChecker)** (C#) is a command-line checker for the pages of a website; I found it by searching GitHub on 2026-11-29 and did not run it. og-check works on the build folder and inspects image files.

## Develop

```bash
python -m pip install -r requirements-dev.txt -e .
python -m pytest
python scripts/make_examples.py   # rebuild examples/site
```

Dependencies are pinned in `requirements-dev.txt`, and the workflow actions are pinned to commit SHAs. Plan: [ROADMAP.md](ROADMAP.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE).
