from pathlib import Path

from book_import import backfill
from book_import.cli import main

HEADER = ("Book Id,Title,Author,Author l-f,Additional Authors,ISBN,ISBN13,My Rating,Average Rating,Publisher,"
          "Binding,Number of Pages,Year Published,Original Publication Year,Date Read,Date Added,Bookshelves,"
          "Bookshelves with positions,Exclusive Shelf,My Review,Spoiler,Private Notes,Read Count,Owned Copies\n")
CSV = (HEADER
       + '1,Audio Book,An Author,"Author, An",,"=""""","=""""",4,4,P,Audible Audio,1,2000,2000,2007/05/01,2007/01/01,,,read,,,,1,0\n'
       + '2,Print Book,Other Author,"Author, Other",,"=""""","=""""",0,4,P,Hardcover,1,2000,2000,2007/06/01,2007/01/01,,,read,,,,1,0\n')


def post(title, key, author="  author: \"An Author\"\n", isbn=True, fmt=""):
    return ("---\ndate: 2007-05-01T12:00:00-04:00\npublishDate: 2007-05-01T12:00:00-04:00\n"
            f"title: \"{title}\"\nbookKind: finished\nreadOf:\n  type: cite\n  name: \"Name\"\n{author}"
            "  photo: https://x/1.jpg\n  url: https://openlibrary.org/works/OL1W\n"
            + ('  isbn: "9780000000000"\n' if isbn else "") + fmt
            + f"  olidWork: OL1W\nbooks: b-{key.replace(':', '-')}\nreadStatus: finished\n"
            f"importedFrom: goodreads\nimportedKey: \"{key}\"\n---\n\nBody text.\n")


def setup(tmp_path):
    d = tmp_path / "content" / "posts" / "2007"
    d.mkdir(parents=True)
    a = d / "a.md"
    b = d / "b.md"
    h = d / "hand.md"
    a.write_text(post("Finished Name ★★★★☆", "goodreads:1:0"))
    b.write_text(post("Finished Name", "goodreads:2:0", author='  author:\n    - "X"\n    - "Y"\n', isbn=False))
    h.write_text("---\ntitle: Hand\nreadOf:\n  type: cite\n  name: Hand\nbooks: hand\n---\nhi\n")
    csv = tmp_path / "gr.csv"
    csv.write_text(CSV)
    return a, b, h, csv


def test_dry_run_changes_nothing(tmp_path):
    a, b, h, csv = setup(tmp_path)
    before = (a.read_text(), b.read_text())
    assert backfill.run([csv], tmp_path, write=False) == {"patched": 2, "unchanged": 0, "missing": 0}
    assert (a.read_text(), b.read_text()) == before


def test_write_patches_then_noop(tmp_path):
    a, b, h, csv = setup(tmp_path)
    hand = h.read_text()
    old_a, old_b = a.read_text(), b.read_text()
    assert backfill.run([csv], tmp_path, write=True)["patched"] == 2
    new_a = a.read_text()
    assert new_a == (old_a.replace('title: "Finished Name ★★★★☆"', 'title: "Finished listening to Name ★★★★☆"')
                     .replace('  isbn: "9780000000000"\n', '  isbn: "9780000000000"\n  format: audio\n'))
    assert b.read_text() == old_b.replace('    - "Y"\n', '    - "Y"\n  format: print\n')
    assert h.read_text() == hand
    assert backfill.run([csv], tmp_path, write=True) == {"patched": 0, "unchanged": 2, "missing": 0}
    assert a.read_text() == new_a


def test_missing_post_untouched(tmp_path):
    a, b, h, csv = setup(tmp_path)
    b.unlink()
    assert backfill.run([csv], tmp_path, write=True) == {"patched": 1, "unchanged": 0, "missing": 1}


def test_cli_flag(tmp_path, capsys):
    a, b, h, csv = setup(tmp_path)
    assert main([str(csv), "--blog", str(tmp_path), "--backfill-format"]) == 0
    assert "would patch 2" in capsys.readouterr().out
    assert "format:" not in a.read_text()
    main([str(csv), "--blog", str(tmp_path), "--backfill-format", "--write"])
    assert "  format: audio\n" in a.read_text()


def test_existing_different_format_is_replaced_not_duplicated(tmp_path):
    a, b, h, csv = setup(tmp_path)
    a.write_text(post("Finished Name ★★★★☆", "goodreads:1:0", fmt="  format: print\n"))
    old = a.read_text()
    assert backfill.run([csv], tmp_path, write=True)["patched"] == 2
    new = a.read_text()
    assert new.count("format:") == 1
    assert new == (old.replace('title: "Finished Name ★★★★☆"', 'title: "Finished listening to Name ★★★★☆"')
                   .replace("  format: print\n", "  format: audio\n"))


def test_string_author_want_title(tmp_path):
    d = tmp_path / "content" / "posts" / "2007"
    d.mkdir(parents=True)
    w = d / "w.md"
    w.write_text(post("Want to read: Name by A Author", "goodreads:3:0", author="  author: A Author\n")
                 .replace("bookKind: finished", "bookKind: want"))
    csv = tmp_path / "gr.csv"
    csv.write_text(HEADER + '3,Name,A Author,"Author, A",,"=""""","=""""",0,4,P,Audible Audio,1,2000,2000,,'
                   '2007/01/01,to-read,to-read (#1),to-read,,,,0,0\n')
    assert backfill.run([csv], tmp_path, write=True)["patched"] == 1
    assert 'title: "Want to listen to: Name by A Author"\n' in w.read_text()
