import pytest

from scripts.readme_link_check import ROOT, check_local, extract_links, pages
from synthetic_panadapter.config import parse_args


def test_extract_links_finds_markdown_bare_and_img_links_once_in_order():
    text = ('See [a](https://x.org/a) and https://y.org/b, then <img src="figures/p.png">.\n'
            "```\ngit clone https://y.org/b\n```\nAgain [a](https://x.org/a).")
    assert extract_links(text) == ["https://x.org/a", "https://y.org/b", "figures/p.png"]


def test_extract_links_ignores_text_without_links():
    assert extract_links("no links here, just `code` and (parens)") == []


def test_every_local_link_in_the_pages_resolves():
    links = [(p, link) for p in pages() for link in extract_links(p.read_text(encoding="utf-8")) if "://" not in link]
    assert len(links) > 10
    assert [(p.name, link) for p, link in links if check_local(p, link) != "exists"] == []
    assert check_local(ROOT / "docs" / "usage.md", "#no-such-heading") == "no such heading"
    assert check_local(ROOT / "docs" / "usage.md", "no-such-page.md") == "missing"


def test_the_help_page_shows_the_real_help(monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "80")
    with pytest.raises(SystemExit):
        parse_args(["--help"])
    assert capsys.readouterr().out.strip() in (ROOT / "docs" / "command-line.md").read_text(encoding="utf-8")
