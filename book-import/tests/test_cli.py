import importlib.machinery
import importlib.util
from pathlib import Path

from book_import.cli import main
from book_import.slugs import slugify

FIX = Path(__file__).parent / "fixtures"


def fake_lookup(read):
    return {"type": "cite", "name": read.title, "author": read.authors, "olidWork": "OL" + slugify(read.title)}


def run(blog, *args):
    return main([*map(str, args), "--blog", str(blog)], lookup_fn=fake_lookup)


def posts(blog):
    return sorted((Path(blog) / "content/posts").rglob("*.md"))


def test_dry_run_writes_nothing(tmp_path, capsys):
    assert run(tmp_path, FIX / "goodreads.csv") == 0
    assert posts(tmp_path) == []
    assert "would write 4" in capsys.readouterr().out


def test_write_then_rerun_is_noop(tmp_path, capsys):
    run(tmp_path, FIX / "goodreads.csv", "--write")
    first = posts(tmp_path)
    assert len(first) == 4
    capsys.readouterr()
    run(tmp_path, FIX / "goodreads.csv", "--write")
    assert posts(tmp_path) == first and "skipped 4" in capsys.readouterr().out


def test_want_flag(tmp_path):
    run(tmp_path, FIX / "goodreads.csv", "--write", "--want")
    assert len(posts(tmp_path)) == 5


def test_same_day_reads_get_distinct_files(tmp_path):
    csv = tmp_path / "a.csv"
    csv.write_text("title,author,date_finished,rating\nOne,A,2026/01/01,\nTwo,B,2026/01/01,\n")
    run(tmp_path, csv, "--write")
    assert [p.name for p in posts(tmp_path)] == ["120000.md", "120001.md"]


def test_cross_site_same_book_same_day_is_duplicate(tmp_path, capsys):
    a = tmp_path / "a.csv"
    a.write_text("title,author,date_finished,rating\nPiranesi,Susanna Clarke,2023/03/10,5\n")
    run(tmp_path, FIX / "goodreads.csv", "--write")
    capsys.readouterr()
    run(tmp_path, a, "--write")
    assert len(posts(tmp_path)) == 4 and "skipped 1" in capsys.readouterr().out


def test_cross_site_same_book_shares_slug(tmp_path):
    a = tmp_path / "a.csv"
    a.write_text("title,author,date_finished,rating\nPiranesi,Susanna Clarke,2025/01/01,5\n")
    run(tmp_path, FIX / "goodreads.csv", "--write")
    run(tmp_path, a, "--write")
    slugs = [l for p in posts(tmp_path) for l in p.read_text().splitlines() if l == "books: piranesi"]
    assert len(slugs) == 2


def test_missing_open_library_match_is_reported(tmp_path, capsys):
    main([str(FIX / "audible.csv"), "--blog", str(tmp_path)], lookup_fn=lambda r: {"type": "cite", "name": r.title, "author": r.authors})
    assert "no Open Library match: 2" in capsys.readouterr().out


def test_skip_added_date_skips_only_estimated_reads(tmp_path, capsys):
    run(tmp_path, FIX / "goodreads.csv", "--write", "--skip-added-date", "2020/05/06")
    titles = " ".join(p.read_text() for p in posts(tmp_path))
    assert len(posts(tmp_path)) == 3 and "The Dispossessed" not in titles
    assert "skipped 1 undated by --skip-added-date" in capsys.readouterr().out


def test_skip_added_date_keeps_real_dates_on_that_day(tmp_path):
    run(tmp_path, FIX / "goodreads.csv", "--write", "--skip-added-date", "2023/03/10")   # Piranesi's real Date Read
    assert len(posts(tmp_path)) == 4


def test_review_out_lists_posts_and_writes_none(tmp_path):
    out = tmp_path / "review.csv"
    run(tmp_path, FIX / "goodreads.csv", "--review-out", out)
    import csv as _csv
    rows = list(_csv.DictReader(out.open(encoding="utf-8")))
    assert posts(tmp_path) == [] and len(rows) == 4
    assert list(rows[0]) == ["Skip", "Key", "Source", "Date", "Date estimated", "Kind", "Title", "Authors", "Format"]
    piranesi = next(r for r in rows if r["Title"] == "Piranesi")
    assert (piranesi["Key"], piranesi["Date"], piranesi["Date estimated"], piranesi["Format"], piranesi["Skip"]) == \
        ("goodreads:1:0", "2023-03-10", "", "Hardcover", "")
    assert next(r for r in rows if r["Title"] == "The Dispossessed")["Date estimated"] == "yes"


def test_review_skips_marked_rows_only(tmp_path):
    out = tmp_path / "review.csv"
    run(tmp_path, FIX / "goodreads.csv", "--review-out", out)
    import csv as _csv
    rows = list(_csv.DictReader(out.open(encoding="utf-8")))
    for r in rows:
        if r["Title"] in ("Piranesi", "Ulysses"):
            r["Skip"] = "x"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    run(tmp_path, FIX / "goodreads.csv", "--review", out, "--write")
    assert len(posts(tmp_path)) == 2
