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
