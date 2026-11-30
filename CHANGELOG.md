# Changelog

Dates are Asia/Shanghai.

## [0.2.0] - 2026-11-30
- `--sitemap FILE`: check the URLs a sitemap lists against the build folder instead of every file. Errors: `sitemap-url-missing`, `sitemap-url-outside`, `sitemap-child-missing`; warnings: `sitemap-redirect`, `sitemap-noindex`, `sitemap-og-url-mismatch`, `sitemap-duplicate`. Sitemap indexes and `.xml.gz` are followed locally; DOCTYPE / ENTITY declarations are refused and the 50 MB uncompressed limit is enforced. JSON output lists `not_in_sitemap`.
- New `hint` level (never changes the exit code, also with `--strict`): `title-missing`, `title-long`, `meta-description-missing`, `meta-description-long`. `--no-hints`, `--title-max`, `--description-max`. GitHub format prints hints as `::notice`. In the Python API, `Settings.hints` is off by default.
- Example site: a `sitemap.xml`, a meta description on the home page and a long pricing title; `docs/sitemap.svg` screenshot.

## [0.1.0] - 2026-11-29
- Open Graph and Twitter card checks over a build folder; image files inspected (PNG, JPEG, GIF, WebP headers).
- Text, JSON and GitHub annotation output; `--strict`, `--require`, `--exclude`.
