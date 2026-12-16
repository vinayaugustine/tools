import datetime as dt

from book_import.openlibrary import lookup
from book_import.parse import Read


def make_read(isbn="9780356517926", title="Translation State", authors=("Ann Leckie",)):
    return Read("goodreads", "1", title, list(authors), isbn, "finished", dt.date(2023, 1, 1), False, None, "")


class Fake:
    """A fetch that serves canned JSON by URL and records the calls."""

    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, url):
        self.calls.append(url)
        if isinstance(self.pages.get(url), Exception):
            raise self.pages[url]
        return self.pages.get(url)  # None = 404


OL = "https://openlibrary.org"
EDITION = {"key": "/books/OL46569089M", "title": "Translation State", "works": [{"key": "/works/OL31115154W"}],
           "authors": [{"key": "/authors/OL1A"}], "covers": [14799186]}
ISBN_PAGES = {f"{OL}/isbn/9780356517926.json": EDITION, f"{OL}/authors/OL1A.json": {"name": "Ann Leckie"}}


def test_isbn_lookup_builds_cite(tmp_path):
    cite = lookup(make_read(), fetch=Fake(ISBN_PAGES), cache_path=tmp_path / "c.json")
    assert cite == {
        "type": "cite", "name": "Translation State", "author": ["Ann Leckie"],
        "photo": "https://covers.openlibrary.org/b/id/14799186-L.jpg",
        "url": f"{OL}/works/OL31115154W", "isbn": "9780356517926",
        "olidEdition": "OL46569089M", "olidWork": "OL31115154W",
    }


def test_not_found_falls_back_to_export_fields(tmp_path):
    cite = lookup(make_read(), fetch=Fake({}), cache_path=tmp_path / "c.json")
    assert cite == {"type": "cite", "name": "Translation State", "author": ["Ann Leckie"], "isbn": "9780356517926"}


def test_search_by_title_author_when_no_isbn(tmp_path):
    url = f"{OL}/search.json?title=Hild&author=Nicola+Griffith&limit=1"
    doc = {"docs": [{"key": "/works/OL1W", "title": "Hild", "author_name": ["Nicola Griffith"],
                     "cover_i": 77, "cover_edition_key": "OL2M"}]}
    cite = lookup(make_read(isbn=None, title="Hild", authors=("Nicola Griffith",)),
                  fetch=Fake({url: doc}), cache_path=tmp_path / "c.json")
    assert cite == {"type": "cite", "name": "Hild", "author": ["Nicola Griffith"],
                    "photo": "https://covers.openlibrary.org/b/id/77-L.jpg", "url": f"{OL}/works/OL1W",
                    "olidEdition": "OL2M", "olidWork": "OL1W"}


def test_network_error_falls_back_and_does_not_raise(tmp_path):
    fetch = Fake({f"{OL}/isbn/9780356517926.json": OSError("down")})
    cite = lookup(make_read(), fetch=fetch, cache_path=tmp_path / "c.json")
    assert cite["name"] == "Translation State" and "olidWork" not in cite
    assert not (tmp_path / "c.json").exists() or "9780356517926" not in (tmp_path / "c.json").read_text()


def test_cache_hit_skips_fetch(tmp_path):
    path = tmp_path / "c.json"
    first = Fake(ISBN_PAGES)
    a = lookup(make_read(), fetch=first, cache_path=path)
    second = Fake({})
    b = lookup(make_read(), fetch=second, cache_path=path)
    assert a == b and second.calls == [] and first.calls


def test_isbn10_and_13_normalised(tmp_path):
    f = Fake(ISBN_PAGES)
    lookup(make_read(isbn="978-0-356-51792-6"), fetch=f, cache_path=tmp_path / "c.json")
    assert f.calls[0] == f"{OL}/isbn/9780356517926.json"


def _wrong_title_pages(title):
    edition = dict(EDITION, title=title)
    return {f"{OL}/isbn/9780356517926.json": edition, f"{OL}/authors/OL1A.json": {"name": "Ann Leckie"}}


def test_title_sharing_no_word_with_export_is_distrusted(tmp_path):
    read = make_read(title="The Persuaders: At the Frontlines of the Fight", authors=("Anand Giridharadas",))
    cite = lookup(read, fetch=Fake(_wrong_title_pages("Persuasion")), cache_path=tmp_path / "c.json")
    assert cite == {"type": "cite", "name": "The Persuaders: At the Frontlines of the Fight",
                    "author": ["Anand Giridharadas"], "isbn": "9780356517926"}


def test_distrust_applies_to_cached_entries(tmp_path):
    read = make_read(title="Scott Pilgrim & The Infinite Sadness", authors=("Bryan Lee O'Malley",))
    cache = tmp_path / "c.json"
    lookup(make_read(title="Untitled"), fetch=Fake(_wrong_title_pages("Untitled")), cache_path=cache)   # cached as found
    cite = lookup(read, fetch=Fake({}), cache_path=cache)
    assert cite["name"] == "Scott Pilgrim & The Infinite Sadness" and "olidWork" not in cite


def test_edition_naming_differences_are_trusted(tmp_path):
    read = make_read(title="Monstress Volume 1: Awakening", authors=("Marjorie Liu",))
    cite = lookup(read, fetch=Fake(_wrong_title_pages("Monstress, Vol. 1")), cache_path=tmp_path / "c.json")
    assert cite["name"] == "Monstress, Vol. 1" and cite["olidWork"] == "OL31115154W"


def test_short_open_library_title_is_replaced_by_the_fuller_export_title(tmp_path):
    read = make_read(title="Y: The Last Man - The Deluxe Edition Book One", authors=("Brian K. Vaughan",))
    cite = lookup(read, fetch=Fake(_wrong_title_pages("Y")), cache_path=tmp_path / "c.json")
    assert cite["name"] == "Y: The Last Man - The Deluxe Edition Book One"
    assert cite["olidWork"] == "OL31115154W" and "covers.openlibrary.org" in cite["photo"]


def test_equal_or_longer_open_library_title_is_kept(tmp_path):
    read = make_read(title="Monstress")
    cite = lookup(read, fetch=Fake(_wrong_title_pages("Monstress, Vol. 1")), cache_path=tmp_path / "c.json")
    assert cite["name"] == "Monstress, Vol. 1"


def test_dropped_subtitle_alone_does_not_change_the_title(tmp_path):
    read = make_read(title="The Audacity of Hope: Thoughts on Reclaiming the American Dream")
    cite = lookup(read, fetch=Fake(_wrong_title_pages("The Audacity of Hope")), cache_path=tmp_path / "c.json")
    assert cite["name"] == "The Audacity of Hope"


def test_volume_number_missing_from_open_library_title_is_restored(tmp_path):
    read = make_read(title="Saga, Volume 8")
    cite = lookup(read, fetch=Fake(_wrong_title_pages("Saga")), cache_path=tmp_path / "c.json")
    assert cite["name"] == "Saga, Volume 8"
