import gzip
import json

import pytest

from og_check.cli import main
from og_check.sitemap import SitemapError, page_for, read_locs, url_to_rel

from conftest import GOOD_HEAD, make_png, write_page

NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def urlset(*locs):
    return f'<?xml version="1.0"?><urlset {NS}>' + "".join(f"<url><loc>{u}</loc></url>" for u in locs) + "</urlset>"


@pytest.fixture
def site(tmp_path):
    make_png(tmp_path / "i.png", 1200, 630)
    write_page(tmp_path / "index.html")
    write_page(tmp_path / "docs" / "index.html", GOOD_HEAD.replace('content="https://x.example/"', 'content="https://x.example/docs/"')
               .replace('href="https://x.example/"', 'href="https://x.example/docs/"'))
    write_page(tmp_path / "about.html", GOOD_HEAD.replace('content="https://x.example/"', 'content="https://x.example/about"')
               .replace('href="https://x.example/"', 'href="https://x.example/about"'))
    return tmp_path


def run(site, sitemap_text, capsys, *extra, name="sitemap.xml"):
    (site / name).write_text(sitemap_text, encoding="utf-8")
    code = main([str(site), "--site-url", "https://x.example", "--sitemap", name, "--format", "json", *extra])
    return code, json.loads(capsys.readouterr().out)


def codes(data):
    return sorted(i["code"] for i in data["issues"] if i["level"] != "hint")


def test_every_listed_url_maps_to_a_page(site, capsys):
    code, data = run(site, urlset("https://x.example/", "https://x.example/docs/", "https://x.example/about"), capsys)
    assert code == 0, data
    assert data["pages_checked"] == 3 and codes(data) == [] and data["not_in_sitemap"] == []


def test_missing_page_outside_url_and_unlisted_pages(site, capsys):
    code, data = run(site, urlset("https://x.example/", "https://x.example/gone/", "https://other.example/a"), capsys)
    assert code == 1
    assert codes(data) == ["sitemap-url-missing", "sitemap-url-outside"]
    assert data["pages_checked"] == 1
    assert data["not_in_sitemap"] == ["about.html", "docs/index.html"]


def test_og_url_mismatch_duplicate_noindex_and_redirect(site, capsys):
    write_page(site / "n.html", GOOD_HEAD + '<meta name="robots" content="noindex">')
    (site / "r.html").write_text('<meta http-equiv="refresh" content="0;url=/">', encoding="utf-8")
    code, data = run(site, urlset("https://x.example/about.html", "https://x.example/about.html",
                                  "https://x.example/n.html", "https://x.example/r.html"), capsys)
    assert code == 0  # warnings only
    assert codes(data) == ["sitemap-duplicate", "sitemap-noindex", "sitemap-og-url-mismatch", "sitemap-redirect"]


def test_sitemap_index_and_gzip_children(site, capsys):
    (site / "pages.xml.gz").write_bytes(gzip.compress(urlset("https://x.example/docs/").encode()))
    idx = (f'<sitemapindex {NS}><sitemap><loc>https://x.example/pages.xml.gz</loc></sitemap>'
           f'<sitemap><loc>https://x.example/missing.xml</loc></sitemap></sitemapindex>')
    code, data = run(site, idx, capsys)
    assert code == 1
    assert codes(data) == ["sitemap-child-missing"] and data["pages_checked"] == 1


def test_bad_sitemaps_are_usage_errors(site, capsys):
    (site / "s.xml").write_text('<!DOCTYPE x [<!ENTITY a "b">]><urlset/>', encoding="utf-8")
    assert main([str(site), "--site-url", "https://x.example", "--sitemap", "s.xml"]) == 2
    (site / "s.xml").write_text("<html></html>", encoding="utf-8")
    assert main([str(site), "--site-url", "https://x.example", "--sitemap", "s.xml"]) == 2
    (site / "s.xml").write_text("<urlset", encoding="utf-8")
    assert main([str(site), "--site-url", "https://x.example", "--sitemap", "s.xml"]) == 2
    assert main([str(site), "--sitemap", "s.xml"]) == 2  # needs --site-url
    assert main([str(site), "--site-url", "https://x.example", "--sitemap", "nope.xml"]) == 2
    assert "not found" in capsys.readouterr().err


def test_url_mapping_helpers(site):
    assert url_to_rel("https://x.example/a/b", "https://x.example") == "a/b"
    assert url_to_rel("https://x.example/sub/a", "https://x.example/sub/") == "a"
    assert url_to_rel("https://x.example/subway", "https://x.example/sub") is None
    assert url_to_rel("https://X.EXAMPLE/a", "https://x.example") == "a"
    assert url_to_rel("ftp://x.example/a", "https://x.example") is None
    assert page_for("", site).name == "index.html"
    assert page_for("docs/", site).as_posix().endswith("docs/index.html")
    assert page_for("docs", site).as_posix().endswith("docs/index.html")
    assert page_for("about", site).name == "about.html"
    assert page_for("about/", site).name == "about.html"
    assert page_for("../etc/passwd", site) is None
    with pytest.raises(SitemapError):
        (site / "bad.xml").write_bytes(b"\x1f\x8bnotgzip")
        read_locs(site / "bad.xml", site, "https://x.example")


def test_title_and_description_hints(tmp_path, capsys):
    make_png(tmp_path / "i.png", 1200, 630)
    long_title = "A" * 70
    write_page(tmp_path / "index.html", GOOD_HEAD.replace("<title>T</title>", f"<title>{long_title}</title>")
               + '<meta name="description" content="' + "d" * 170 + '">')
    write_page(tmp_path / "b.html", GOOD_HEAD.replace("<title>T</title>", ""))
    assert main([str(tmp_path), "--site-url", "https://x.example", "--strict", "--format", "json"]) == 0  # hints never fail
    data = json.loads(capsys.readouterr().out)
    hints = sorted((i["file"], i["code"]) for i in data["issues"] if i["level"] == "hint")
    assert hints == [("b.html", "meta-description-missing"), ("b.html", "title-missing"),
                     ("index.html", "meta-description-long"), ("index.html", "title-long")]
    assert data["hints"] == 4
    main([str(tmp_path), "--site-url", "https://x.example", "--format", "json", "--title-max", "80", "--description-max", "200"])
    data = json.loads(capsys.readouterr().out)
    assert sorted(i["code"] for i in data["issues"] if i["file"] == "index.html") == []
    main([str(tmp_path), "--site-url", "https://x.example", "--format", "json", "--no-hints"])
    assert json.loads(capsys.readouterr().out)["hints"] == 0
    main([str(tmp_path), "--site-url", "https://x.example", "--format", "github"])
    assert "::notice file=b.html,title=og-check title-missing::" in capsys.readouterr().out


def test_example_site_sitemap(capsys):
    from pathlib import Path
    ex = Path(__file__).resolve().parents[1] / "examples" / "site"
    assert main([str(ex), "--site-url", "https://acme.example", "--sitemap", "sitemap.xml", "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert "sitemap-url-missing" in {i["code"] for i in data["issues"]}
    assert data["not_in_sitemap"] == ["drafts/wip.html"]
