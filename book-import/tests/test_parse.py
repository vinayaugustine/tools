import datetime as dt
from pathlib import Path

from book_import.parse import detect, parse

FIX = Path(__file__).parent / "fixtures"
GR, SG, AU = FIX / "goodreads.csv", FIX / "storygraph.csv", FIX / "audible.csv"


def by_title(reads, title):
    return [r for r in reads if r.title == title]


def test_detect_by_headers():
    assert detect(GR) == "goodreads"
    assert detect(SG) == "storygraph"
    assert detect(AU) == "audible"


def test_goodreads_read_dated():
    r = by_title(parse(GR), "Piranesi")[0]
    assert (r.kind, r.date, r.date_estimated, r.rating) == ("finished", dt.date(2023, 3, 10), False, 5.0)
    assert r.authors == ["Susanna Clarke"]
    assert r.source == "goodreads" and r.source_id == "1" and r.read_index == 0


def test_goodreads_undated_uses_date_added():
    r = by_title(parse(GR), "The Dispossessed")[0]
    assert (r.date, r.date_estimated) == (dt.date(2020, 5, 6), True)


def test_goodreads_isbn_wrapper_stripped():
    reads = parse(GR)
    assert by_title(reads, "Piranesi")[0].isbn == "9781635575637"
    assert by_title(reads, "The Dispossessed")[0].isbn is None


def test_goodreads_rating_zero_is_none():
    assert by_title(parse(GR), "The Dispossessed")[0].rating is None


def test_goodreads_dnf_shelf():
    r = by_title(parse(GR), "Ulysses")[0]
    assert (r.kind, r.date) == ("dnf", dt.date(2021, 2, 2))


def test_goodreads_to_read_and_current_skipped_unless_want():
    titles = {r.title for r in parse(GR)}
    assert "Dune" not in titles and "Hild" not in titles
    want = by_title(parse(GR, want=True), "Dune")[0]
    assert (want.kind, want.date) == ("want", dt.date(2019, 1, 1))
    assert "Hild" not in {r.title for r in parse(GR, want=True)}


def test_goodreads_review_html_to_markdown():
    assert by_title(parse(GR), "Piranesi")[0].review == "Great.\n\nI & *loved* it."


def test_goodreads_reread_count_does_not_invent_dates():
    reads = by_title(parse(GR), "Ancillary Justice")
    assert len(reads) == 1 and reads[0].date == dt.date(2022, 7, 7)
    assert reads[0].authors == ["Ann Leckie", "Someone Else"]


def test_storygraph_rereads():
    reads = by_title(parse(SG), "Gideon the Ninth")
    assert [(r.read_index, r.date) for r in reads] == [(0, dt.date(2023, 1, 20)), (1, dt.date(2024, 3, 1))]
    assert all(r.kind == "finished" and not r.date_estimated for r in reads)


def test_storygraph_quarter_star_kept():
    assert by_title(parse(SG), "Gideon the Ninth")[0].rating == 4.25


def test_storygraph_statuses():
    reads = parse(SG)
    assert by_title(reads, "Some DNF")[0].kind == "dnf"
    assert by_title(reads, "Some DNF")[0].date == dt.date(2022, 4, 4)
    titles = {r.title for r in reads}
    assert "Reading Now" not in titles and "Wishlist" not in titles
    assert by_title(parse(SG, want=True), "Wishlist")[0].kind == "want"
    assert by_title(parse(SG, want=True), "Wishlist")[0].authors == ["C. Author", "D. Author"]


def test_storygraph_read_without_read_dates_is_estimated():
    r = by_title(parse(SG), "No Dates")[0]
    assert (r.date, r.date_estimated, r.rating) == (dt.date(2021, 6, 6), True, 3.5)


def test_audible_rows():
    reads = parse(AU)
    a = by_title(reads, "Project Hail Mary")[0]
    assert (a.source, a.kind, a.date, a.rating, a.authors) == ("audible", "finished", dt.date(2026, 3, 4), 5.0, ["Andy Weir"])
    assert by_title(reads, "Some Audio")[0].rating is None


def test_goodreads_exclusive_dnf_shelf(tmp_path):
    lines = GR.read_text().splitlines()
    row = lines[3].replace(",read,", ",did-not-finish,").replace(",dnf,dnf [#1],", ",,,")
    path = tmp_path / "gr.csv"
    path.write_text("\n".join([lines[0], row]) + "\n")
    r = parse(path)[0]
    assert (r.title, r.kind, r.date_estimated) == ("Ulysses", "dnf", False)


def test_goodreads_series_suffix_stripped_from_title(tmp_path):
    lines = GR.read_text().splitlines()
    path = tmp_path / "gr.csv"
    path.write_text("\n".join([lines[0], lines[1].replace(",Piranesi,", ",Piranesi (Vera Wong #2),")]) + "\n")
    assert parse(path)[0].title == "Piranesi"


def test_format_is_kept():
    assert by_title(parse(GR), "Piranesi")[0].format == "Hardcover"
    assert by_title(parse(SG), "Gideon the Ninth")[0].format == "paperback"


import pytest

from book_import.parse import normalise_format


@pytest.mark.parametrize("text,expected", [
    ("Audible Audio", "audio"), ("Audio CD", "audio"), ("audio", "audio"),
    ("Kindle Edition", "ebook"), ("ebook", "ebook"), ("digital", "ebook"),
    ("Paperback", "print"), ("hardcover", "print"), ("Mass Market Paperback", "print"),
    ("Board Book", "print"), ("Unknown Binding", ""), ("unknown", ""), ("", ""),
    ("MP3 CD", "audio"), ("mp3", "audio"), ("Nook", "ebook"), ("Kobo eBook", "ebook"), ("kobo", "ebook"),
])
def test_normalise_format(text, expected):
    assert normalise_format(text) == expected


def test_reading_list(tmp_path):
    f = tmp_path / "2026 Books.csv"
    f.write_text(",Finished,Title,Author,Platform,Approximate,\n"
                 ",11/14/2026,A Parade of Horribles,Matt Dinniman,Audible,,\n"
                 ",8/1/2026,Legends and Lattes,Travis Baldtree,Book,1,\n"
                 ",7/1/2026,Yellowface,,Book,1,\n"
                 ",5/9/2025,Abundance,Ezra Klein & Derek Thompson,Spotify,,\n"
                 ",3/1/2026,Feed,Mira Grant,Libby,,\n", encoding="utf-8")
    assert detect(f) == "list"
    parade, lattes, yellow, abundance, feed = parse(f)
    assert (parade.source, parade.kind, parade.date, parade.date_estimated) == ("list", "finished", dt.date(2026, 11, 14), False)
    assert (parade.format, parade.platform) == ("audio", "audible")
    assert (lattes.format, lattes.platform, lattes.date_estimated) == ("print", "", True)
    assert yellow.authors == []
    assert abundance.authors == ["Ezra Klein", "Derek Thompson"]
    assert (abundance.format, abundance.platform) == ("audio", "spotify")
    assert (feed.format, feed.platform) == ("audio", "libby")
    assert parade.source_id == "a parade of horribles|matt dinniman"
