import struct

import pytest
from conftest import GOOD_HEAD, make_png, write_page

from og_check.htmlscan import scan
from og_check.images import probe
from og_check.rules import Settings, check_page

SITE = "https://x.example"


def run(root, head=GOOD_HEAD, settings=None, name="index.html"):
    write_page(root / name, head)
    return check_page(scan((root / name).read_text()), name, root / name, root, settings or Settings(site_url=SITE))


def codes(issues, level=None):
    return sorted(i.code for i in issues if level in (None, i.level))


def test_clean_page_has_no_issues(site):
    assert run(site) == []


@pytest.mark.parametrize("tag", ["og:title", "og:type", "og:url", "og:image"])
def test_each_required_tag_is_reported_when_missing(site, tag):
    head = "\n".join(l for l in GOOD_HEAD.replace("><", ">\n<").splitlines() if f'"{tag}"' not in l)
    issues = run(site, head)
    assert any(i.code == "missing-tag" and tag in i.message for i in issues)


def test_empty_content_is_an_error(site):
    issues = run(site, GOOD_HEAD.replace('property="og:title" content="T"', 'property="og:title" content=" "'))
    assert "empty-tag" in codes(issues, "error")


def test_missing_description_is_a_warning(site):
    issues = run(site, GOOD_HEAD.replace('<meta property="og:description" content="D">', ""))
    assert codes(issues) == ["missing-description"]


def test_og_url_must_be_absolute_and_match_canonical(site):
    assert "url-not-absolute" in codes(run(site, GOOD_HEAD.replace('og:url" content="https://x.example/"', 'og:url" content="/home"')))
    assert "url-canonical-mismatch" in codes(run(site, GOOD_HEAD.replace('og:url" content="https://x.example/"', 'og:url" content="https://x.example/other/"')))
    assert codes(run(site, GOOD_HEAD.replace('og:url" content="https://x.example/"', 'og:url" content="https://X.example"'))) == []


def test_twitter_card_rules(site):
    no_card = GOOD_HEAD.replace('<meta name="twitter:card" content="summary_large_image">', "")
    assert codes(run(site, no_card)) == ["twitter-card-missing"]
    assert "twitter-card-invalid" in codes(run(site, GOOD_HEAD.replace("summary_large_image", "big")), "error")
    no_img = "\n".join(l for l in GOOD_HEAD.replace("><", ">\n<").splitlines() if "og:image" not in l)
    assert "twitter-large-no-image" in codes(run(site, no_img), "error")


def test_wrong_attribute_and_duplicates(site):
    head = GOOD_HEAD + '<meta name="og:locale" content="en"><meta property="twitter:site" content="@x"><meta property="og:title" content="Again">'
    c = codes(run(site, head))
    assert c.count("wrong-attribute") == 2 and "duplicate-tag" in c


def test_relative_and_http_image_urls(site):
    assert "image-not-absolute" in codes(run(site, GOOD_HEAD.replace("https://x.example/i.png", "/i.png")), "error")
    assert "image-http" in codes(run(site, GOOD_HEAD.replace("https://x.example/i.png", "http://x.example/i.png")), "warning")


def test_missing_image_file(site):
    issues = run(site, GOOD_HEAD.replace("i.png", "gone.png"))
    assert "image-missing-file" in codes(issues, "error")


def test_external_image_is_not_inspected(site):
    assert codes(run(site, GOOD_HEAD.replace("https://x.example/i.png", "https://cdn.other.example/i.png"))) == []


def test_without_site_url_absolute_images_are_external(site):
    assert run(site, settings=Settings()) == []


def test_small_and_below_recommended_images(site):
    make_png(site / "i.png", 150, 100)
    assert "image-too-small" in codes(run(site), "error")
    make_png(site / "i.png", 600, 315)
    assert codes(run(site)) == ["image-below-recommended"]


def test_image_ratio_for_large_card(site):
    make_png(site / "i.png", 1200, 1200)
    assert "image-ratio" in codes(run(site), "warning")
    summary = GOOD_HEAD.replace("summary_large_image", "summary")
    assert "image-ratio" not in codes(run(site, summary))


def test_declared_size_must_match_file(site):
    head = GOOD_HEAD + '<meta property="og:image:width" content="800"><meta property="og:image:height" content="630">'
    issues = [i for i in run(site, head) if i.code == "image-size-mismatch"]
    assert len(issues) == 1 and "width" in issues[0].message


def test_alt_text_accepts_twitter_alt(site):
    head = GOOD_HEAD.replace('<meta property="og:image:alt" content="alt">', '<meta name="twitter:image:alt" content="alt">')
    assert run(site, head) == []


def test_heavy_image(site):
    assert "image-heavy" in codes(run(site, settings=Settings(site_url=SITE, max_bytes=100)), "warning")


def test_unreadable_and_svg_images(site):
    (site / "i.png").write_text("not an image")
    assert "image-unreadable" in codes(run(site))
    (site / "i.png").write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>')
    assert "image-svg" in codes(run(site))


def test_image_url_cannot_escape_the_folder(site, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "secret.png"
    make_png(outside, 1200, 630)
    head = GOOD_HEAD.replace("https://x.example/i.png", "https://x.example/../../" + outside.name)
    assert "image-missing-file" in codes(run(site, head)) or "image-unmapped" in codes(run(site, head))
    root_rel = GOOD_HEAD.replace("https://x.example/i.png", "/../" + outside.name)
    assert "image-unmapped" in codes(run(site, root_rel), "warning") or "image-not-absolute" in codes(run(site, root_rel))


def test_extra_required_tags(site):
    issues = run(site, settings=Settings(site_url=SITE, require=["og:site_name"]))
    assert any("og:site_name" in i.message for i in issues)


def test_no_image_check_flag(site):
    assert run(site, GOOD_HEAD.replace("i.png", "gone.png"), Settings(site_url=SITE, check_images=False)) == []


# image header probing
def test_probe_formats(tmp_path):
    assert probe(make_png(tmp_path / "a.png", 7, 5)) == ("png", 7, 5)
    assert probe(b"GIF89a" + struct.pack("<HH", 30, 20) + b"\x00" * 10) == ("gif", 30, 20)
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", 630, 1200) + b"\x03" + b"\x00" * 9
    assert probe(jpeg) == ("jpeg", 1200, 630)
    vp8x = b"RIFF\x00\x00\x00\x00WEBPVP8X" + b"\x0a\x00\x00\x00" + b"\x00" * 4 + (1199).to_bytes(3, "little") + (629).to_bytes(3, "little")
    assert probe(vp8x) == ("webp", 1200, 630)
    vp8 = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 7 + b"\x9d\x01\x2a" + struct.pack("<HH", 640, 480)
    assert probe(vp8)[1:] == (640, 480)
    bits = (399) | (299 << 14)
    vp8l = b"RIFF\x00\x00\x00\x00WEBPVP8L" + b"\x00\x00\x00\x00" + b"\x2f" + bits.to_bytes(4, "little")
    assert probe(vp8l) == ("webp", 400, 300)
    assert probe(b"<svg></svg>")[0] == "svg"
    assert probe(b"plain text") is None and probe(b"") is None


def test_scan_reads_canonical_title_and_flags():
    p = scan('<html lang="en"><head><title> A  B </title><link rel="Canonical nofollow" href=" /x "><meta name="robots" content="NoIndex, follow">'
             '<meta http-equiv="refresh" content="0;url=/"></head></html>')
    assert p.title == "A B" and p.canonical == "/x" and p.noindex and p.refresh and p.lang == "en"


@pytest.mark.parametrize("name,fmt", [("real.jpg", "jpeg"), ("real.webp", "webp"), ("real.gif", "gif"), ("real.png", "png")])
def test_probe_real_files_made_by_imagemagick(name, fmt):
    from pathlib import Path
    data = (Path(__file__).parent / "fixtures" / name).read_bytes()
    assert probe(data) == (fmt, 64, 32)
