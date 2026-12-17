import json
from pathlib import Path

import pytest

from book_import.editions import identify_link, parse_audible

FIXTURE = (Path(__file__).parent / "fixtures" / "audible-pd.html").read_text(encoding="utf-8")
LINK = {"platform": "audible", "platformUrl": "https://www.audible.com/pd/B08G9PRS1K", "platformId": "B08G9PRS1K"}


def ld(data):
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def audiobook(**extra):
    base = {"@type": "Audiobook", "name": "X", "author": {"@type": "Person", "name": "A"},
            "readBy": [{"@type": "Person", "name": "N"}], "image": "https://m.media-amazon.com/images/I/x.jpg"}
    base.update(extra)
    return {k: v for k, v in base.items() if v is not None}


def test_canonicalises_audible_link():
    assert identify_link("https://www.audible.com/pd/Project-Hail-Mary-Audiobook/B08G9PRS1K?ref=x&source_code=y") == LINK


def test_audible_without_slug_keeps_tld():
    assert identify_link("https://www.audible.co.uk/pd/B08G9PRS1K") == {
        "platform": "audible", "platformUrl": "https://www.audible.co.uk/pd/B08G9PRS1K", "platformId": "B08G9PRS1K"}


def test_canonicalises_spotify_link():
    assert identify_link("https://open.spotify.com/show/7cO1MHiwF7D2VTE7seRYhH?si=abc") == {
        "platform": "spotify", "platformUrl": "https://open.spotify.com/show/7cO1MHiwF7D2VTE7seRYhH",
        "platformId": "7cO1MHiwF7D2VTE7seRYhH"}


def test_other_links_use_hostname_without_query_or_fragment():
    assert identify_link("https://www.kobo.com/us/en/audiobook/x?x=1#top") == {
        "platform": "kobo.com", "platformUrl": "https://www.kobo.com/us/en/audiobook/x"}


@pytest.mark.parametrize("url", [
    "https://audible.evil.com/pd/B08G9PRS1K",
    "https://audible.com.evil.net/pd/B08G9PRS1K",
    "https://evil.audible.x/pd/B08G9PRS1K",
    "https://open.spotify.com.evil.net/show/abc",
    "https://evil.open.spotify.com/show/abc",
])
def test_lookalike_hosts_are_not_audible_or_spotify(url):
    result = identify_link(url)
    assert result["platform"] not in ("audible", "spotify")
    assert "platformId" not in result
    assert result["platform"] == url.split("/")[2]


def test_non_http_or_unparsable_is_none():
    assert identify_link("not a url") is None
    assert identify_link("ftp://x") is None


def test_parse_audible_real_page():
    assert parse_audible(FIXTURE, LINK) == {
        "type": "cite", "name": "Project Hail Mary", "author": ["Andy Weir"], "narrator": ["Ray Porter"],
        "photo": "https://m.media-amazon.com/images/I/51POf8gOyLL._SL500_.jpg", "format": "audio",
        "platform": "audible", "platformUrl": LINK["platformUrl"], "platformId": LINK["platformId"]}


def test_parse_audible_without_audiobook_raises():
    with pytest.raises(ValueError, match="No audiobook data on page"):
        parse_audible(ld({"@type": "Product", "name": "x"}), LINK)


def test_parse_audible_decodes_entities_once():
    assert parse_audible(ld(audiobook(name="Fire &amp; Blood")), LINK)["name"] == "Fire & Blood"
    assert parse_audible(ld(audiobook(name="a &amp;lt; b")), LINK)["name"] == "a &lt; b"


def test_parse_audible_returns_every_author():
    html = ld(audiobook(author=[{"@type": "Person", "name": "Neil Gaiman"}, {"@type": "Person", "name": "Terry Pratchett"}]))
    assert parse_audible(html, LINK)["author"] == ["Neil Gaiman", "Terry Pratchett"]


def test_parse_audible_in_array_skipping_malformed_blocks():
    html = '<script type="application/ld+json">{ not json</script>\n' + ld(
        [{"@type": "Product", "name": "P"}, audiobook(name="In Array")])
    assert parse_audible(html, LINK)["name"] == "In Array"


def test_parse_audible_omits_narrator_when_none():
    assert "narrator" not in parse_audible(ld(audiobook(readBy=None)), LINK)
