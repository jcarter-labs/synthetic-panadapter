from scripts.readme_link_check import extract_links


def test_extract_links_finds_markdown_bare_and_img_links_once_in_order():
    text = ('See [a](https://x.org/a) and https://y.org/b, then <img src="figures/p.png">.\n'
            "```\ngit clone https://y.org/b\n```\nAgain [a](https://x.org/a).")
    assert extract_links(text) == ["https://x.org/a", "https://y.org/b", "figures/p.png"]


def test_extract_links_ignores_text_without_links():
    assert extract_links("no links here, just `code` and (parens)") == []
