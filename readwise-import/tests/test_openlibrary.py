from readwise_import.openlibrary import _fuller_title, lookup


def test_preserves_title_casing_when_words_match(tmp_path):
    cache = tmp_path / "ol.json"

    def fake_fetch(url):
        return {
            "docs": [
                {
                    "title": "These wilds beyond our fences",
                    "author_name": ["Bayo Akomolafe"],
                    "key": "/works/OL19764630W",
                    "cover_i": 12345,
                }
            ]
        }

    cite = lookup("These Wilds Beyond Our Fences", ["Bayo Akomolafe"], fetch=fake_fetch, cache_path=cache)
    assert cite["name"] == "These Wilds Beyond Our Fences"
    assert cite["olidWork"] == "OL19764630W"
    assert cite["photo"] == "https://covers.openlibrary.org/b/id/12345-L.jpg"


def test_fuller_title_keeps_volume_suffix():
    cite = {"name": "Saga", "olidWork": "OL1W"}
    assert _fuller_title("Saga, Volume 8", cite)["name"] == "Saga, Volume 8"
