from pathlib import Path

from book_import.slugs import SlugBook, book_key, scan_site, slugify

def cite(name, author="Some Author", work=None):
    c = {"type": "cite", "name": name, "author": [author]}
    if work:
        c["olidWork"] = work
    return c


def test_title_slug():
    assert SlugBook({}, set()).slug_for(cite("Piranesi", "Susanna Clarke")) == "piranesi"


def test_accents_stripped():
    assert slugify("Les Misérables: Vol. 1") == "les-miserables-vol-1"


def test_same_book_keeps_slug():
    s = SlugBook({book_key(cite("X", work="OL1W")): "x-old"}, {"x-old"})
    assert s.slug_for(cite("X Renamed", work="OL1W")) == "x-old"


def test_digits_get_surname():
    assert SlugBook({}, set()).slug_for(cite("1984", "George Orwell")) == "1984-orwell"


def test_clash_gets_surname():
    assert SlugBook({}, {"dune"}).slug_for(cite("Dune", "Frank Herbert")) == "dune-herbert"


def test_clash_with_surname_taken_gets_number():
    assert SlugBook({}, {"dune", "dune-herbert"}).slug_for(cite("Dune", "Frank Herbert")) == "dune-herbert-2"


def test_second_new_book_sees_first_as_taken():
    s = SlugBook({}, set())
    assert s.slug_for(cite("Dune", "Frank Herbert", "OL1W")) == "dune"
    assert s.slug_for(cite("Dune", "Brian Herbert", "OL2W")) == "dune-herbert"
    assert s.slug_for(cite("Dune", "Frank Herbert", "OL1W")) == "dune"


def test_key_falls_back_to_name_and_author():
    assert book_key(cite("The  Hobbit!", "J.R.R. Tolkien")) == book_key(cite("the hobbit", "j r r tolkien"))


def test_scan_site_reads_existing_posts(tmp_path):
    d = tmp_path / "content/posts/2026/12/14"
    d.mkdir(parents=True)
    (d / "080955.md").write_text(
        "---\ntitle: Started reading Translation State by Ann Leckie\nbookKind: started\nreadOf:\n"
        "  type: cite\n  name: Translation State\n  author: Ann Leckie\n  olidWork: OL31115154W\n"
        "books: translation-state\nimportedKey: goodreads:1:0\n---\nbody\n")
    (d / "other.md").write_text("---\ntitle: Plain\n---\nx\n")
    existing, taken = scan_site(tmp_path)
    assert existing == {"olid:OL31115154W": "translation-state"} and taken == {"translation-state"}
