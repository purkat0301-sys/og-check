#!/usr/bin/env python3
"""Write the fictional example site in examples/site (pure standard library)."""

import struct
import zlib
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "examples" / "site"


def png(path: Path, w: int, h: int, rgb=(40, 90, 200)) -> None:
    row = b"\x00" + bytes(rgb) * w
    raw = row * h
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def page(path: Path, head: str, body: str = "<h1>Example</h1>") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n{head}\n</head>\n<body>{body}</body>\n</html>\n", encoding="utf-8")


png(SITE / "img" / "social.png", 1200, 630)
png(SITE / "img" / "tiny.png", 120, 90, (200, 80, 60))

page(SITE / "index.html", """<title>Acme Tools</title>
<meta name="description" content="Acme Tools makes small, reliable tools for small teams: timers, checklists and shared notes.">
<link rel="canonical" href="https://acme.example/">
<meta property="og:title" content="Acme Tools">
<meta property="og:type" content="website">
<meta property="og:url" content="https://acme.example/">
<meta property="og:description" content="Small tools for small teams.">
<meta property="og:image" content="https://acme.example/img/social.png">
<meta property="og:image:alt" content="Acme Tools logo on a blue background">
<meta name="twitter:card" content="summary_large_image">""")

page(SITE / "about.html", """<title>About</title>
<meta property="og:title" content="About Acme">
<meta property="og:type" content="website">
<meta property="og:description" content="Who we are.">
<meta property="og:image" content="/img/social.png">
<meta name="twitter:card" content="summary_large">""")

page(SITE / "blog" / "post.html", """<title>Launch post</title>
<link rel="canonical" href="https://acme.example/blog/post/">
<meta name="og:title" content="We launched">
<meta property="og:type" content="article">
<meta property="og:url" content="https://acme.example/blog/launch/">
<meta property="og:description" content="Our launch post.">
<meta property="og:image" content="https://acme.example/img/missing.png">
<meta name="twitter:card" content="summary_large_image">""")

page(SITE / "pricing.html", """<title>Pricing for Acme Tools: plans for teams of every size, billed monthly or yearly</title>
<meta name="description" content="Plans for teams of one to one hundred.">
<meta property="og:title" content="Pricing">
<meta property="og:type" content="website">
<meta property="og:url" content="https://acme.example/pricing/">
<meta property="og:description" content="Plans.">
<meta property="og:image" content="https://acme.example/img/tiny.png">
<meta name="twitter:card" content="summary">""")

page(SITE / "drafts" / "wip.html", '<meta name="robots" content="noindex">\n<title>Draft</title>')
(SITE / "old-url.html").write_text('<!doctype html><meta http-equiv="refresh" content="0; url=/">', encoding="utf-8")
(SITE / "sitemap.xml").write_text("""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://acme.example/</loc></url>
  <url><loc>https://acme.example/about.html</loc></url>
  <url><loc>https://acme.example/blog/post/</loc></url>
  <url><loc>https://acme.example/pricing/</loc></url>
  <url><loc>https://acme.example/old-url.html</loc></url>
  <url><loc>https://acme.example/features/</loc></url>
</urlset>
""", encoding="utf-8")
print("examples written to", SITE)
