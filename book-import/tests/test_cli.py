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


def test_undated_added_date_marks_only_estimated_reads(tmp_path, capsys):
    run(tmp_path, FIX / "goodreads.csv", "--write", "--undated-added-date", "2020/05/06")
    by_name = {p.read_text(): p for p in posts(tmp_path)}
    disp = next(t for t in by_name if "The Dispossessed" in t)
    assert "dateUnknown: true" in disp and "dateEstimated:" not in disp
    assert "undated: 1" in capsys.readouterr().out


def test_review_date_override_sets_exact_date(tmp_path):
    out = tmp_path / "review.csv"
    run(tmp_path, FIX / "goodreads.csv", "--review-out", out)
    import csv as _csv
    rows = list(_csv.DictReader(out.open(encoding="utf-8")))
    for r in rows:
        if r["Title"] == "The Dispossessed":
            r["Date"] = "2004-04-18"
            r["Date estimated"] = ""
    with out.open("w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    run(tmp_path, FIX / "goodreads.csv", "--review", out, "--undated-added-date", "2020/05/06", "--write")
    disp = next(p for p in posts(tmp_path) if "The Dispossessed" in p.read_text())
    assert "2004/04/18/" in str(disp)
    assert "dateUnknown:" not in disp.read_text() and "dateEstimated:" not in disp.read_text()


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


AUDIBLE_HTML = (FIX / "audible-pd.html").read_text(encoding="utf-8")
AUDIBLE_URL = "https://www.audible.com/pd/Project-Hail-Mary-Audiobook/B08G9PRS1K?ref=x"


def audible_csv(tmp_path, url=None):
    f = tmp_path / "list.csv"
    if url is None:
        f.write_text("title,author,date_finished,rating\nProject Hail Mary,Andy Weir,2026/03/04,5\n")
    else:
        f.write_text(f"title,author,date_finished,rating,url\nProject Hail Mary,Andy Weir,2026/03/04,5,{url}\n")
    return f


def run_with_fetch(blog, csv_path, fetch):
    main([str(csv_path), "--write", "--blog", str(blog)], lookup_fn=fake_lookup, fetch_fn=fetch)
    (post,) = posts(blog)
    return post.read_text()


def test_audible_url_adds_edition_fields(tmp_path):
    seen = []
    text = run_with_fetch(tmp_path, audible_csv(tmp_path, AUDIBLE_URL), lambda u: seen.append(u) or AUDIBLE_HTML)
    assert seen == ["https://www.audible.com/pd/B08G9PRS1K"]
    for line in ('title: "Finished listening to Project Hail Mary ', "  format: audio", "  platform: audible",
                 "  platformUrl: https://www.audible.com/pd/B08G9PRS1K", "  platformId: B08G9PRS1K",
                 "  photo: https://m.media-amazon.com/images/I/51POf8gOyLL._SL500_.jpg",
                 "  narrator:", '    - "Ray Porter"', "  olidWork: OLproject-hail-mary"):
        assert line in text, line


def test_audible_row_without_url_is_audio_only(tmp_path):
    text = run_with_fetch(tmp_path, audible_csv(tmp_path), lambda u: 1 / 0)
    assert "  format: audio" in text
    assert "platform" not in text and "narrator" not in text


def test_failed_fetch_keeps_platform_fields(tmp_path):
    def boom(url):
        raise OSError("down")
    text = run_with_fetch(tmp_path, audible_csv(tmp_path, AUDIBLE_URL), boom)
    assert "  platform: audible" in text and "  platformId: B08G9PRS1K" in text
    assert "narrator" not in text and 'title: "Finished listening to Project Hail Mary ' in text


def test_non_audible_url_is_not_fetched(tmp_path):
    text = run_with_fetch(tmp_path, audible_csv(tmp_path, "https://www.example.com/book?x=1"), lambda u: 1 / 0)
    assert "  platform: example.com" in text and "  platformUrl: https://www.example.com/book" in text


def test_goodreads_audio_binding_gets_listening_title(tmp_path):
    f = tmp_path / "gr.csv"
    header = (FIX / "goodreads.csv").read_text().splitlines()[0]
    f.write_text(header + "\n" + '1,Piranesi,Susanna Clarke,"Clarke, Susanna",,,,5,4.2,X,Audible Audio,272,2020,2020,2023/03/10,2023/01/01,,,read,,,,1,0\n')
    main([str(f), "--write", "--blog", str(tmp_path)], lookup_fn=fake_lookup)
    (post,) = posts(tmp_path)
    text = post.read_text()
    assert "  format: audio" in text and 'title: "Finished listening to Piranesi ' in text


def test_link_data_drops_print_olid_edition(tmp_path):
    def lookup(read):
        return {**fake_lookup(read), "url": "https://openlibrary.org/works/OLx", "olidEdition": "OL1M"}
    main([str(audible_csv(tmp_path, AUDIBLE_URL)), "--write", "--blog", str(tmp_path)],
         lookup_fn=lookup, fetch_fn=lambda u: AUDIBLE_HTML)
    (post,) = posts(tmp_path)
    text = post.read_text()
    assert "olidEdition" not in text
    assert "  url: https://openlibrary.org/works/OLx" in text and "  olidWork: OLproject-hail-mary" in text
    assert "  platform: audible" in text


def test_reading_list_platform_and_approximate(tmp_path):
    f = tmp_path / "books.csv"
    f.write_text(",Finished,Title,Author,Platform,Approximate,\n,3/25/2026,Project Hail Mary,Andy Weir,Libby,1,\n")
    text = run_with_fetch(tmp_path, f, lambda u: 1 / 0)
    for line in ("  format: audio", "  platform: libby", "importedFrom: list", "dateEstimated: true",
                 'title: "Finished listening to Project Hail Mary'):
        assert line in text, line
    assert "date: 2026-03-25T12:00:00-04:00" in text


def test_reading_list_url_adds_edition_fields(tmp_path):
    f = tmp_path / "books.csv"
    f.write_text(f",Finished,Title,Author,Platform,Approximate,URL\n,3/25/2026,Project Hail Mary,Andy Weir,Audible,,{AUDIBLE_URL}\n")
    text = run_with_fetch(tmp_path, f, lambda u: AUDIBLE_HTML)
    for line in ("  platform: audible", "  platformId: B08G9PRS1K", '    - "Ray Porter"', "importedFrom: list"):
        assert line in text, line
