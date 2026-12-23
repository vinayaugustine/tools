from readwise_import.site import SlugBook, scan_site

BOOK_MD = """---
date: 2026-03-04T12:00:00-05:00
title: "Finished Project Hail Mary"
bookKind: finished
readOf:
  type: cite
  name: "Project Hail Mary"
  author: "Andy Weir"
  photo: https://covers.openlibrary.org/b/id/10738184-L.jpg
  url: https://openlibrary.org/works/OL24227920W
  isbn: "9780593135204"
  format: audio
  platform: audible
  narrator:
    - "Ray Porter"
  olidWork: OL24227920W
books: project-hail-mary
authors:
  - "Andy Weir"
importedFrom: audible
importedKey: "audible:project hail mary|andy weir:0"
---
"""

BOOK_HTML = """---
title: "Walkaway"
date: "2019-05-31T10:00:00-04:00"
bookKind: quote
readOf:
  type: cite
  name: "Walkaway: A Novel"
  author: "Cory Doctorow"
  photo: https://covers.openlibrary.org/b/id/8573822-L.jpg
  url: https://openlibrary.org/works/OL17801248W
  olidWork: OL17801248W
books: walkaway
authors:
  - "Cory Doctorow"
series:
  - "Walkaway"
seriesNumbers:
  - "1"
---
<blockquote><p>Hi</p></blockquote>
"""


def test_scan_site_reads_md_and_html_and_strips_audio_fields(tmp_path):
    p1 = tmp_path / "content/posts/2026/03/04/120000.md"
    p2 = tmp_path / "content/posts/2019/05/31/walkaway.html"
    p1.parent.mkdir(parents=True)
    p2.parent.mkdir(parents=True)
    p1.write_text(BOOK_MD, encoding="utf-8")
    p2.write_text(BOOK_HTML, encoding="utf-8")

    idx = scan_site(tmp_path)
    assert "audible:project hail mary|andy weir:0" in idx.imported_keys

    phm = idx.match_book("Project Hail Mary", ["Andy Weir"])
    assert phm is not None
    assert phm.slug == "project-hail-mary"
    assert "format" not in phm.read_of
    assert "narrator" not in phm.read_of
    assert phm.read_of["olidWork"] == "OL24227920W"

    # Subtitle dropped in Readwise still matches "Walkaway: A Novel" by short title + surname
    wk = idx.match_book("Walkaway", ["Doctorow, Cory"])
    assert wk is not None
    assert wk.slug == "walkaway"
    assert wk.series == ["Walkaway"]
    assert wk.series_numbers == ["1"]

    # Match by ISBN even if title differs slightly
    by_isbn = idx.match_book("Project Hail Mary (Special Edition)", ["Weir"], isbn="978-0-593-13520-4")
    assert by_isbn is not None
    assert by_isbn.slug == "project-hail-mary"


def test_slug_book_rules():
    sb = SlugBook({}, {"1984", "foundation"})
    assert sb.slug_for({"name": "1984", "author": "George Orwell"}) == "1984-orwell"
    assert sb.slug_for({"name": "Foundation", "author": "Isaac Asimov"}) == "foundation-asimov"
    assert sb.slug_for({"name": "Foundation", "author": "Other Asimov"}) == "foundation-asimov-2"
