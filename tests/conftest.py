import struct
import zlib
from pathlib import Path

import pytest


def make_png(path: Path, w: int, h: int) -> bytes:
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = (b"\x00" + b"\x10\x20\x30" * w) * h
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


GOOD_HEAD = """<title>T</title>
<link rel="canonical" href="https://x.example/">
<meta property="og:title" content="T"><meta property="og:type" content="website">
<meta property="og:url" content="https://x.example/"><meta property="og:description" content="D">
<meta property="og:image" content="https://x.example/i.png"><meta property="og:image:alt" content="alt">
<meta name="twitter:card" content="summary_large_image">"""


def write_page(path: Path, head: str = GOOD_HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<!doctype html><html><head>{head}</head><body></body></html>", encoding="utf-8")


@pytest.fixture()
def site(tmp_path):
    """A clean one-page site with a 1200x630 image."""
    make_png(tmp_path / "i.png", 1200, 630)
    write_page(tmp_path / "index.html")
    return tmp_path
