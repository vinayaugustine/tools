"""Command line: import exports into a blog checkout. See ../README.md."""
import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

from . import backfill, editions, openlibrary
from .parse import DNF_SHELVES, normalise_format, parse
from .render import render
from .slugs import SlugBook, book_key, read_posts, scan_site


def main(argv=None, lookup_fn=None, fetch_fn=None):
    p = argparse.ArgumentParser(prog="book-import", description="Import Goodreads, StoryGraph or Audible-list CSVs as book posts.")
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--blog", type=Path, default=Path.home() / "dev" / "blog", help="blog checkout (default ~/dev/blog)")
    p.add_argument("--write", action="store_true", help="write the posts (default: dry run)")
    p.add_argument("--want", action="store_true", help="also import to-read shelves as want posts")
    p.add_argument("--dnf-shelf", action="append", help="Goodreads shelf that means did-not-finish (repeatable)")
    p.add_argument("--skip-added-date", action="append", default=[], metavar="YYYY/MM/DD",
                   help="skip reads with no read date whose Date Added is this day (a bulk import); repeatable")
    p.add_argument("--undated-added-date", action="append", default=[], metavar="YYYY/MM/DD",
                   help="mark reads with no read date whose Date Added is this day as dateUnknown: true; repeatable")
    p.add_argument("--review-out", type=Path, metavar="FILE",
                   help="write a CSV of the posts it would create (with an empty Skip column) and stop")
    p.add_argument("--review", type=Path, metavar="FILE",
                   help="a --review-out CSV: rows with anything in Skip are not imported")
    p.add_argument("--backfill-format", action="store_true",
                   help="add format (and audio wording) to already imported posts matching these files; dry run unless --write")
    p.add_argument("--cache", type=Path, default=openlibrary.DEFAULT_CACHE, help="Open Library cache file")
    args = p.parse_args(argv)
    if args.backfill_format:
        c = backfill.run(args.files, args.blog, args.write)
        verb = "patched" if args.write else "would patch"
        print(f"{verb} {c['patched']}; unchanged {c['unchanged']}; no matching post {c['missing']}")
        if not args.write and c["patched"]:
            print("dry run: rerun with --write to patch the files")
        return 0
    lookup_fn = lookup_fn or (lambda read: openlibrary.lookup(read, cache_path=args.cache))

    reads = [r for f in args.files for r in parse(f, want=args.want, dnf_shelves=args.dnf_shelf or DNF_SHELVES)]
    review_rows = {}
    if args.review:
        with args.review.open(newline="", encoding="utf-8-sig") as f:
            review_rows = {r["Key"]: r for r in csv.DictReader(f)}
        marked = {k for k, r in review_rows.items() if r["Skip"].strip()}
        reads = [r for r in reads if f"{r.source}:{r.source_id}:{r.read_index}" not in marked]
        print(f"skipped {len(marked)} marked in {args.review.name}")
    bulk = {d.replace("/", "-") for d in args.skip_added_date}
    before = len(reads)
    reads = [r for r in reads if not (r.date_estimated and r.date.isoformat() in bulk)]
    bulk_skipped = before - len(reads)
    undated_dates = {d.replace("/", "-") for d in args.undated_added_date}
    for r in reads:
        if r.date_estimated and r.date.isoformat() in undated_dates:
            r.date_unknown = True
            r.date_estimated = False
    for r in reads:
        row = review_rows.get(f"{r.source}:{r.source_id}:{r.read_index}")
        if row and row.get("Date", "").strip() and row["Date"].strip() != r.date.isoformat():
            r.date = dt.date.fromisoformat(row["Date"].strip())
            r.date_estimated = bool(row.get("Date estimated", "").strip())
            r.date_unknown = False
    reads.sort(key=lambda r: (r.date, r.source, r.title))

    existing, taken = scan_site(args.blog)
    slugs = SlugBook(existing, taken)
    imported, ended = set(), set()
    for _, fm in read_posts(args.blog):
        imported.add(fm.get("importedKey"))
        if fm.get("bookKind") in ("finished", "dnf"):
            ended.add((book_key(fm["readOf"]), fm["bookKind"], str(fm.get("date", ""))[:10]))

    planned, planned_reads, skipped, unmatched, estimated, unknown = [], [], 0, 0, 0, 0
    used = set()
    for read in reads:
        key = f"{read.source}:{read.source_id}:{read.read_index}"
        if key in imported:
            skipped += 1
            continue
        read_of = dict(lookup_fn(read))
        fmt = normalise_format(read.format)
        if fmt:
            read_of["format"] = fmt
        if read.platform:
            read_of["platform"] = read.platform
        link = editions.lookup_link(read.link, fetch_fn or editions._fetch_text) if read.link else None
        if link:   # the platform's data wins, but Open Library keeps url/olidWork
            read_of.update({k: v for k, v in link.items() if v and k not in ("type", "url", "olidWork")})
            read_of.pop("olidEdition", None)   # it names a print edition, not this one
        bk = book_key(read_of)
        ident = (bk, read.kind, read.date.isoformat())
        if read.kind != "want" and ident in ended:
            skipped += 1
            continue
        slug = slugs.slug_for(read_of)
        second = 0
        while True:
            path, text = render(read, read_of, slug, second)
            if path not in used and not (args.blog / path).exists():
                break
            second += 1
        used.add(path)
        imported.add(key)
        ended.add(ident)
        planned.append((path, text))
        planned_reads.append(read)
        unmatched += "olidWork" not in read_of
        estimated += read.date_estimated
        unknown += read.date_unknown

    if args.review_out:
        fields = ["Skip", "Key", "Source", "Date", "Date estimated", "Kind", "Title", "Authors", "Format"]
        with args.review_out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(fields)
            for r in planned_reads:
                w.writerow(["", f"{r.source}:{r.source_id}:{r.read_index}", r.source, r.date.isoformat(),
                            "yes" if r.date_estimated else "", r.kind, r.title, "; ".join(r.authors), r.format])
        print(f"wrote {len(planned_reads)} rows to {args.review_out}; put anything in Skip to leave a book out")
        return 0
    for path, text in planned:
        if args.write:
            target = args.blog / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        else:
            print(f"  {path}  {text.splitlines()[3][7:]}")
    verb = "wrote" if args.write else "would write"
    print(f"{verb} {len(planned)}; skipped {skipped} already imported or duplicate")
    if bulk:
        print(f"skipped {bulk_skipped} undated by --skip-added-date")
    print(f"no Open Library match: {unmatched}; estimated dates (date added): {estimated}; undated: {unknown}")
    if not args.write and planned:
        print("dry run: rerun with --write to create the files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
