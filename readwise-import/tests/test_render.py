import datetime as dt
from zoneinfo import ZoneInfo

from readwise_import.parse import Highlight, Source
from readwise_import.render import render_book_quote, render_bookmark_quote

TZ = ZoneInfo("America/New_York")


def test_render_book_quote_golden():
    src = Source(id="1", title="Piranesi", author="Susanna Clarke", category="books")
    hl = Highlight(
        id="42",
        source=src,
        text='The "Beauty": line 1\nline 2',
        note="Loved this passage.",
        date=dt.datetime(2024, 3, 10, 14, 30, 0, tzinfo=TZ),
        location=53,
        location_type="page",
        tags=["fantasy", "quotations"],
    )
    read_of = {
        "type": "cite",
        "name": "Piranesi",
        "author": "Susanna Clarke",
        "photo": "https://covers.openlibrary.org/b/id/10393933-L.jpg",
        "url": "https://openlibrary.org/works/OL20806436W",
        "olidWork": "OL20806436W",
    }
    path, text = render_book_quote(
        hl, read_of, "piranesi", authors=["Susanna Clarke"], series=["Test Series"], series_numbers=["1"]
    )
    assert path == "content/posts/2024/03/10/143000.md"
    assert text == (
        "---\n"
        "date: 2024-03-10T14:30:00-04:00\n"
        "publishDate: 2024-03-10T14:30:00-04:00\n"
        "bookKind: quote\n"
        "readOf:\n"
        "  type: cite\n"
        '  name: "Piranesi"\n'
        '  author: "Susanna Clarke"\n'
        "  photo: https://covers.openlibrary.org/b/id/10393933-L.jpg\n"
        "  url: https://openlibrary.org/works/OL20806436W\n"
        "  olidWork: OL20806436W\n"
        "books: piranesi\n"
        "authors:\n"
        '  - "Susanna Clarke"\n'
        "series:\n"
        '  - "Test Series"\n'
        "seriesNumbers:\n"
        '  - "1"\n'
        'quotation: "The \\"Beauty\\": line 1\\nline 2"\n'
        'progress: "p. 53"\n'
        "tags:\n"
        '  - "quotations"\n'
        '  - "fantasy"\n'
        "importedFrom: readwise\n"
        'importedKey: "readwise:42"\n'
        "---\n"
        "\n"
        "Loved this passage.\n"
    )


def test_render_bookmark_quote_adhd_format():
    src = Source(
        id="2",
        title="ADHD Simulator",
        author="Straits Times",
        category="articles",
        source_url="https://example.com/adhd",
    )
    hl = Highlight(
        id="99",
        source=src,
        text="First paragraph.\n\nSecond paragraph.",
        note="Reminded me of coffee.",
        date=dt.datetime(2025, 1, 15, 12, 0, 0, tzinfo=TZ),
        date_estimated=True,
        tags=["adhd"],
    )
    path, text = render_bookmark_quote(hl)
    assert path == "content/posts/2025/01/15/120000.md"
    assert text == (
        "---\n"
        "date: 2025-01-15T12:00:00-05:00\n"
        "publishDate: 2025-01-15T12:00:00-05:00\n"
        'title: "ADHD Simulator"\n'
        "bookmarkOf: https://example.com/adhd\n"
        "tags:\n"
        '  - "quotations"\n'
        '  - "adhd"\n'
        "importedFrom: readwise\n"
        'importedKey: "readwise:99"\n'
        "dateEstimated: true\n"
        "---\n"
        "\n"
        "> First paragraph.\n"
        ">\n"
        "> Second paragraph.\n"
        "\n"
        "Reminded me of coffee.\n"
    )


def test_render_bookmark_quote_without_url_falls_back_to_quote():
    src = Source(id="3", title="Email Newsletter", author="", category="articles")
    hl = Highlight(
        id="100",
        source=src,
        text="A neat thought.",
        note="",
        date=dt.datetime(2025, 1, 16, 9, 0, 0, tzinfo=TZ),
    )
    _, text = render_bookmark_quote(hl)
    assert "bookmarkOf:" not in text
    assert 'post_type: "quote"' in text
    assert "\n> A neat thought.\n" in text


def test_render_combined_bookmark_quotes():
    src = Source(id="4", title="Long Essay", author="Writer", category="articles", source_url="https://example.com/long")
    h1 = Highlight(
        id="201", source=src, text="First quote.", note="Note 1.",
        date=dt.datetime(2025, 2, 1, 10, 0, 0, tzinfo=TZ), tags=["ai"], imported_from="readwise",
    )
    h2 = Highlight(
        id="202", source=src, text="Second quote.", note="",
        date=dt.datetime(2025, 2, 1, 10, 1, 30, tzinfo=TZ), tags=["writing"], imported_from="instapaper",
    )
    path, text = render_bookmark_quote([h1, h2])
    assert path == "content/posts/2025/02/01/100000.md"
    assert "importedFrom: instapaper\n" in text
    assert 'importedKey: "readwise:201,202"\n' in text
    assert text.endswith(
        "---\n\n"
        "> First quote.\n\n"
        "Note 1.\n\n"
        "> Second quote.\n"
    )

