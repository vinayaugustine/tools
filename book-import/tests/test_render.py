import datetime as dt

from book_import.parse import Read
from book_import.render import render
from book_import.slugs import read_front_matter

CITE = {"type": "cite", "name": "Piranesi", "author": ["Susanna Clarke"],
        "photo": "https://covers.openlibrary.org/b/id/1-L.jpg", "url": "https://openlibrary.org/works/OL1W",
        "isbn": "9781635575637", "olidEdition": "OL2M", "olidWork": "OL1W"}


def read(**kw):
    base = dict(source="goodreads", source_id="1", title="Piranesi", authors=["Susanna Clarke"], isbn="9781635575637",
                kind="finished", date=dt.date(2023, 3, 10), date_estimated=False, rating=4.0, review="Great.", read_index=0)
    base.update(kw)
    return Read(**base)


def test_finished_post_front_matter():
    path, text = render(read(), CITE, "piranesi")
    assert path == "content/posts/2023/03/10/120000.md"
    assert text == '''---
date: 2023-03-10T12:00:00-05:00
publishDate: 2023-03-10T12:00:00-05:00
title: "Finished Piranesi ★★★★☆"
bookKind: finished
readOf:
  type: cite
  name: "Piranesi"
  author: "Susanna Clarke"
  photo: https://covers.openlibrary.org/b/id/1-L.jpg
  url: https://openlibrary.org/works/OL1W
  isbn: "9781635575637"
  olidEdition: OL2M
  olidWork: OL1W
books: piranesi
readStatus: finished
rating: 4
importedFrom: goodreads
importedKey: "goodreads:1:0"
---
Great.
'''


def test_dst_offset_follows_the_date():
    _, text = render(read(date=dt.date(2023, 7, 1)), CITE, "piranesi")
    assert "date: 2023-07-01T12:00:00-04:00" in text


def test_dnf_title_and_status():
    _, text = render(read(kind="dnf", rating=None), CITE, "piranesi")
    assert 'title: "Stopped reading Piranesi"' in text and "bookKind: dnf" in text and "readStatus: abandoned" in text


def test_want_post():
    _, text = render(read(kind="want", rating=None, review=""), CITE, "piranesi")
    assert 'title: "Want to read: Piranesi by Susanna Clarke"' in text
    assert "readStatus: to-read" in text and "rating" not in text


def test_yaml_safe_titles_and_review():
    cite = dict(CITE, name='Weird: "Title" — 📚', author=["A", "B"])
    _, text = render(read(review="---\n# not front matter\nkey: value"), cite, "weird")
    fm = text.split("\n---\n", 1)[0]
    assert 'name: "Weird: \\"Title\\" — 📚"' in fm
    assert fm.count("---") == 1                       # only the opening fence precedes the first closing one
    assert text.endswith("---\n# not front matter\nkey: value\n")


def test_front_matter_round_trips_through_scan_reader(tmp_path):
    _, text = render(read(), dict(CITE, author=["A", "B"]), "piranesi")
    p = tmp_path / "x.md"
    p.write_text(text)
    fm = read_front_matter(p)
    assert fm["books"] == "piranesi" and fm["readOf"]["author"] == ["A", "B"] and fm["importedKey"] == "goodreads:1:0"


def test_unrated_has_no_rating_or_stars():
    _, text = render(read(rating=None), CITE, "piranesi")
    assert 'title: "Finished Piranesi"' in text and "rating:" not in text


def test_quarter_star_kept_no_title_stars():
    _, text = render(read(rating=4.25), CITE, "piranesi")
    assert "rating: 4.25" in text and 'title: "Finished Piranesi"' in text


def test_estimated_date_flag():
    _, text = render(read(date_estimated=True), CITE, "piranesi")
    assert "dateEstimated: true" in text and "dateUnknown:" not in text


def test_unknown_date_flag():
    _, text = render(read(date_estimated=True, date_unknown=True), CITE, "piranesi")
    assert "dateUnknown: true" in text and "dateEstimated:" not in text


def test_second_offsets_file_name_and_time():
    path, text = render(read(), CITE, "piranesi", second=3)
    assert path.endswith("/120003.md") and "date: 2023-03-10T12:00:03-05:00" in text


def test_audio_finished_title_and_front_matter():
    audio = dict(CITE, format="audio", platform="audible", platformUrl="https://www.audible.com/pd/B08G9PRS1K",
                 platformId="B08G9PRS1K", narrator=["Ray Porter", "Someone Else"])
    _, text = render(read(format="Audible Audio"), audio, "piranesi")
    assert 'title: "Finished listening to Piranesi ★★★★☆"' in text
    assert '''  isbn: "9781635575637"
  format: audio
  platform: audible
  platformUrl: https://www.audible.com/pd/B08G9PRS1K
  platformId: B08G9PRS1K
  narrator:
    - "Ray Porter"
    - "Someone Else"
  olidEdition: OL2M
''' in text


def test_audio_dnf_and_want_wording():
    audio = dict(CITE, format="audio")
    assert 'title: "Stopped listening to Piranesi"' in render(read(kind="dnf", format="Audio CD"), audio, "p")[1]
    assert 'title: "Want to listen to: Piranesi by Susanna Clarke"' in render(
        read(kind="want", format="audio"), audio, "p")[1]


def test_no_format_unchanged_and_ebook_keeps_reading_wording():
    plain = render(read(), CITE, "piranesi")[1]
    assert "format:" not in plain and "platform" not in plain and "narrator" not in plain
    ebook = dict(CITE, format="ebook")
    _, text = render(read(format="Kindle Edition"), ebook, "piranesi")
    assert 'title: "Finished Piranesi ★★★★☆"' in text and "  format: ebook\n" in text
