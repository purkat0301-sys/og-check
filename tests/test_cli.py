import json
from pathlib import Path

from conftest import GOOD_HEAD, make_png, write_page

from og_check.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "site"


def test_clean_site_exits_zero(site, capsys):
    assert main([str(site), "--site-url", "https://x.example"]) == 0
    assert "1 page(s) checked: 1 clean, 0 error(s), 0 warning(s)" in capsys.readouterr().out


def test_errors_exit_one_and_warnings_only_with_strict(site, capsys):
    write_page(site / "w.html", GOOD_HEAD.replace('<meta property="og:image:alt" content="alt">', ""))
    assert main([str(site), "--site-url", "https://x.example"]) == 0
    assert main([str(site), "--site-url", "https://x.example", "--strict"]) == 1
    write_page(site / "e.html", "<title>x</title>")
    assert main([str(site)]) == 1


def test_missing_path_and_empty_folder(tmp_path, capsys):
    assert main([str(tmp_path / "nope")]) == 2
    assert main([str(tmp_path)]) == 2
    assert "no HTML files" in capsys.readouterr().err


def test_exclude_skips_files_and_404_is_skipped(site):
    write_page(site / "drafts" / "a.html", "<title>x</title>")
    write_page(site / "404.html", "<title>x</title>")
    assert main([str(site), "--site-url", "https://x.example"]) == 1
    assert main([str(site), "--site-url", "https://x.example", "--exclude", "drafts/*"]) == 0


def test_noindex_and_redirect_pages_are_skipped(site, capsys):
    write_page(site / "n.html", '<meta name="robots" content="noindex"><title>x</title>')
    (site / "r.html").write_text('<meta http-equiv="refresh" content="0;url=/">')
    assert main([str(site), "--site-url", "https://x.example"]) == 0
    assert "2 skipped" in capsys.readouterr().out
    assert main([str(site), "--include-noindex"]) == 1


def test_single_file_argument(site):
    assert main([str(site / "index.html"), "--site-url", "https://x.example"]) == 0


def test_json_and_github_formats(site, capsys):
    write_page(site / "bad.html", "<title>x</title>")
    main([str(site), "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["pages_checked"] == 2 and data["errors"] == 4
    assert {"level", "code", "message", "file"} <= set(data["issues"][0])
    main([str(site), "--format", "github"])
    out = capsys.readouterr().out
    assert out.startswith("::error file=bad.html,title=og-check missing-tag::missing og:")


def test_color_only_when_asked(site, capsys, monkeypatch):
    write_page(site / "bad.html", "<title>x</title>")
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    main([str(site)])
    assert "\x1b[" not in capsys.readouterr().out
    monkeypatch.setenv("FORCE_COLOR", "1")
    main([str(site)])
    assert "\x1b[31m" in capsys.readouterr().out
    monkeypatch.setenv("NO_COLOR", "1")
    main([str(site)])
    assert "\x1b[" not in capsys.readouterr().out


def test_min_side_and_max_image_flags(site, capsys):
    make_png(site / "i.png", 300, 200)
    assert main([str(site), "--site-url", "https://x.example", "--min-side", "400"]) == 1
    assert main([str(site), "--site-url", "https://x.example", "--max-image-mb", "0.0001", "--strict"]) == 1


def test_example_site_regression(capsys, monkeypatch):
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    assert main([str(EXAMPLES), "--site-url", "https://acme.example"]) == 1
    out = capsys.readouterr().out
    assert "4 page(s) checked, 2 skipped: 1 clean, 5 error(s), 4 warning(s)" in out
    assert "drafts" not in out and "old-url" not in out
