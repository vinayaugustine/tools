from readwise_import.parse import normalise_tag, parse_export, split_authors


SAMPLE_EXPORT = [
    {
        "user_book_id": 101,
        "title": "Piranesi",
        "author": "Susanna Clarke",
        "category": "books",
        "asin": "B081234567",
        "source_url": None,
        "readwise_url": "https://readwise.io/bookreview/101",
        "book_tags": [{"id": 1, "name": "Fantasy"}],
        "highlights": [
            {
                "id": 1001,
                "text": "The Beauty of the House is immeasurable; its Kindness infinite.",
                "note": "Opening lines.",
                "location": 19,
                "location_type": "page",
                "highlighted_at": "2024-03-10T18:30:00Z",
                "created_at": "2024-03-11T01:00:00Z",
                "tags": [{"id": 2, "name": "#Favorite Quotes"}, {"id": 3, "name": "fantasy"}],
                "is_deleted": False,
                "is_discard": False,
            },
            {
                "id": 1002,
                "text": "Discarded highlight",
                "note": "",
                "highlighted_at": "2024-03-10T18:31:00Z",
                "is_discard": True,
            },
            {
                "id": 1003,
                "text": "   ",
                "note": "",
                "highlighted_at": "2024-03-10T18:32:00Z",
            },
        ],
    },
    {
        "user_book_id": 202,
        "title": "ADHD Simulator",
        "author": "Straits Times",
        "category": "articles",
        "source_url": "https://example.com/adhd",
        "readwise_url": "https://readwise.io/bookreview/202",
        "book_tags": [],
        "highlights": [
            {
                "id": 2001,
                "text": "Focus drifts easily.",
                "note": "",
                "highlighted_at": None,
                "created_at": "2025-01-15T17:00:00Z",
                "tags": [{"id": 4, "name": "ADHD"}],
            }
        ],
    },
    {
        "user_book_id": 303,
        "title": "Tweets from Someone",
        "author": "@someone",
        "category": "tweets",
        "source_url": "https://twitter.com/someone/status/1",
        "highlights": [
            {
                "id": 3001,
                "text": "A tweet worth saving.",
                "note": "",
                "highlighted_at": "2023-07-04T12:00:00Z",
            }
        ],
    },
]


def test_parse_export_extracts_highlights_and_stats():
    highlights, stats = parse_export(SAMPLE_EXPORT)
    assert len(highlights) == 3
    assert stats == {
        "books": {"sources": 1, "highlights": 1, "skipped": 2},
        "articles": {"sources": 1, "highlights": 1, "skipped": 0},
        "tweets": {"sources": 1, "highlights": 1, "skipped": 0},
    }

    h0 = highlights[0]
    assert h0.id == "1001"
    assert h0.source.title == "Piranesi"
    assert h0.date.isoformat() == "2024-03-10T14:30:00-04:00"  # DST in America/New_York
    assert h0.date_estimated is False
    assert h0.tags == ["fantasy", "favorite-quotes"]
    assert h0.location == 19
    assert h0.location_type == "page"

    h1 = highlights[1]
    assert h1.id == "2001"
    assert h1.date.isoformat() == "2025-01-15T12:00:00-05:00"
    assert h1.date_estimated is True
    assert h1.tags == ["adhd"]


def test_normalise_tag_and_split_authors():
    assert normalise_tag("#Book_Notes ") == "book-notes"
    assert normalise_tag({"name": "  Flowing Data "}) == "flowing-data"
    assert split_authors("Terry Pratchett and Neil Gaiman") == ["Terry Pratchett", "Neil Gaiman"]
    assert split_authors("Unknown") == []
    assert split_authors("Susanna Clarke") == ["Susanna Clarke"]


def test_strips_tracking_params_and_skips_liked_tag():
    raw = [
        {
            "user_book_id": 500,
            "title": "Tracked",
            "author": "Author",
            "category": "articles",
            "source_url": "https://example.com/post?id=42&utm_source=fb&fbclid=abc#sec",
            "book_tags": [{"name": "Liked"}, {"name": "code reviews"}],
            "highlights": [
                {
                    "id": 5001,
                    "text": "Clean URL please.",
                    "note": "",
                    "highlighted_at": "2024-05-01T12:00:00Z",
                    "tags": [{"name": "favorite"}],
                }
            ],
        }
    ]
    hls, _ = parse_export(raw)
    assert hls[0].source.source_url == "https://example.com/post?id=42#sec"
    assert hls[0].tags == ["code-reviews", "favorite"]
    assert hls[0].imported_from == "instapaper"
    hls_all, _ = parse_export(raw, skip_tags=())
    assert hls_all[0].tags == ["liked", "code-reviews", "favorite"]
    assert hls_all[0].imported_from == "instapaper"

    raw_ip = [
        {
            "user_book_id": 501,
            "title": "Unliked Instapaper",
            "author": "Author",
            "category": "articles",
            "source": "instapaper",
            "source_url": "https://click.convertkit-mail4.com/abc/def/aHR0cHM6Ly9mcy5ibG9nL3doeS13cml0ZS8=",
            "book_tags": [],
            "highlights": [{"id": 5002, "text": "Hi", "note": "", "highlighted_at": "2024-05-01T12:00:00Z"}],
        }
    ]
    ip_hl = parse_export(raw_ip)[0][0]
    assert ip_hl.imported_from == "instapaper"
    assert ip_hl.source.source_url == "https://fs.blog/why-write/"

