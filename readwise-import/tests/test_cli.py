import csv
import json

from readwise_import.cli import main

EXISTING_BOOK = """---
date: 2022-05-01T12:00:00-04:00
title: "Finished Piranesi"
bookKind: finished
readOf:
  type: cite
  name: "Piranesi"
  author: "Susanna Clarke"
  photo: https://covers.openlibrary.org/b/id/10393933-L.jpg
  url: https://openlibrary.org/works/OL20806436W
  olidWork: OL20806436W
books: piranesi
authors:
  - "Susanna Clarke"
---
"""

EXPORT_DATA = {
    "results": [
        {
            "user_book_id": 1,
            "title": "Piranesi",
            "author": "Susanna Clarke",
            "category": "books",
            "highlights": [
                {
                    "id": 11,
                    "text": "The House is infinite.",
                    "note": "",
                    "highlighted_at": "2022-04-20T16:00:00Z",
                },
                {
                    "id": 12,
                    "text": "Same second collision test.",
                    "note": "",
                    "highlighted_at": "2022-04-20T16:00:00Z",
                },
            ],
        },
        {
            "user_book_id": 2,
            "title": "New Book",
            "author": "Jane Doe",
            "category": "books",
            "highlights": [
                {
                    "id": 21,
                    "text": "A brand new book quote.",
                    "note": "Check this out.",
                    "highlighted_at": "2023-06-01T14:00:00Z",
                }
            ],
        },
        {
            "user_book_id": 3,
            "title": "Great Essay",
            "author": "Writer",
            "category": "articles",
            "source_url": "https://example.com/essay",
            "highlights": [
                {
                    "id": 31,
                    "text": "An insightful sentence.",
                    "note": "Agreed.",
                    "highlighted_at": "2024-02-01T15:00:00Z",
                }
            ],
        },
        {
            "user_book_id": 4,
            "title": "Cool Podcast",
            "author": "Host",
            "category": "podcasts",
            "source_url": "https://example.com/pod",
            "highlights": [
                {
                    "id": 41,
                    "text": "Audio clip transcript.",
                    "note": "",
                    "highlighted_at": "2024-03-01T15:00:00Z",
                }
            ],
        },
    ]
}


def _fake_lookup(title, authors, isbn):
    if title == "New Book":
        return {
            "type": "cite",
            "name": "New Book",
            "author": ["Jane Doe"],
            "url": "https://openlibrary.org/works/OL999W",
            "olidWork": "OL999W",
        }
    return {"type": "cite", "name": title, "author": list(authors)}


def test_cli_dry_run_write_rerun_and_other_categories(tmp_path, capsys):
    blog = tmp_path / "blog"
    existing = blog / "content/posts/2022/05/01/120000.md"
    existing.parent.mkdir(parents=True)
    existing.write_text(EXISTING_BOOK, encoding="utf-8")

    export_file = tmp_path / "export.json"
    export_file.write_text(json.dumps(EXPORT_DATA), encoding="utf-8")

    # Dry run: default categories books,articles; reports podcasts as skipped; writes nothing.
    rc = main(["--blog", str(blog), "--input", str(export_file)], lookup_fn=_fake_lookup)
    assert rc == 0
    out = capsys.readouterr().out
    assert "podcasts: 1 source(s), 1 highlight(s) [skipped (not selected)]" in out
    assert "would write 4 (articles: 1, books: 3)" in out
    assert "1 matched existing site books, 1 matched via Open Library" in out
    assert not (blog / "content/posts/2022/04/20").exists()

    # Write run creates 4 posts (with same-second collision bumped to 120001.md).
    rc = main(["--blog", str(blog), "--input", str(export_file), "--write"], lookup_fn=_fake_lookup)
    assert rc == 0
    capsys.readouterr()
    assert (blog / "content/posts/2022/04/20/120000.md").exists()
    assert (blog / "content/posts/2022/04/20/120001.md").exists()
    assert (blog / "content/posts/2023/06/01/100000.md").exists()
    assert (blog / "content/posts/2024/02/01/100000.md").exists()
    assert not (blog / "content/posts/2024/03/01").exists()

    # Rerun is a no-op.
    rc = main(["--blog", str(blog), "--input", str(export_file), "--write"], lookup_fn=_fake_lookup)
    assert rc == 0
    out = capsys.readouterr().out
    assert "wrote 0 (none); skipped 4 already imported" in out

    # Later pass for podcasts works cleanly.
    rc = main(
        ["--blog", str(blog), "--input", str(export_file), "--categories", "podcasts", "--write"],
        lookup_fn=_fake_lookup,
    )
    assert rc == 0
    assert (blog / "content/posts/2024/03/01/100000.md").exists()


def test_cli_review_workflow(tmp_path):
    blog = tmp_path / "blog"
    (blog / "content/posts").mkdir(parents=True)
    export_file = tmp_path / "export.json"
    export_file.write_text(json.dumps(EXPORT_DATA), encoding="utf-8")
    review_csv = tmp_path / "review.csv"

    assert main(["--blog", str(blog), "--input", str(export_file), "--review-out", str(review_csv)],
                lookup_fn=_fake_lookup) == 0

    with review_csv.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4
    rows[0]["Skip"] = "x"
    with review_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    assert main(
        ["--blog", str(blog), "--input", str(export_file), "--review", str(review_csv), "--write"],
        lookup_fn=_fake_lookup,
    ) == 0
    written = list((blog / "content/posts").rglob("*.md"))
    assert len(written) == 3


def test_cli_combine_window_and_idempotent_rerun(tmp_path):
    blog = tmp_path / "blog"
    (blog / "content/posts").mkdir(parents=True)
    export_file = tmp_path / "export.json"
    export_file.write_text(json.dumps({
        "results": [
            {
                "user_book_id": 9,
                "title": "Essay",
                "author": "Author",
                "category": "articles",
                "source_url": "https://example.com/essay",
                "highlights": [
                    {"id": 91, "text": "Part B", "note": "", "location": 200, "highlighted_at": "2024-05-01T12:00:00Z"},
                    {"id": 92, "text": "Part A", "note": "", "location": 100, "highlighted_at": "2024-05-01T12:01:00Z"},
                    {"id": 93, "text": "Later", "note": "", "location": 500, "highlighted_at": "2024-05-01T12:20:00Z"},
                ],
            }
        ]
    }), encoding="utf-8")

    # 5m combines 91+92 (ordered by location -> Part A then Part B) and keeps 93 separate.
    assert main(["--blog", str(blog), "--input", str(export_file), "--combine-window", "5m", "--write"]) == 0
    files = sorted((blog / "content/posts").rglob("*.md"))
    assert len(files) == 2
    first_post = files[0].read_text(encoding="utf-8")
    assert 'importedKey: "readwise:92,91"' in first_post
    assert first_post.index("> Part A") < first_post.index("> Part B")

    # Rerunning with a different window (--combine-window 0) still skips all 3 highlights.
    assert main(["--blog", str(blog), "--input", str(export_file), "--combine-window", "0", "--write"]) == 0
    assert len(list((blog / "content/posts").rglob("*.md"))) == 2

