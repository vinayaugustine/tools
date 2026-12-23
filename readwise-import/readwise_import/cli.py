"""Command line: import Readwise highlights into a blog checkout. See ../README.md."""
import argparse
import csv
import os
import sys
from pathlib import Path

from . import api, openlibrary
from .parse import DEFAULT_SKIP_TAGS, combine_highlights, parse_export, split_authors
from .render import imported_key_for, render_book_quote, render_bookmark_quote
from .site import BookRecord, SlugBook, scan_site


def _parse_categories(raw):
    items = [c.strip().lower() for c in raw.split(",") if c.strip()]
    return None if "all" in items else set(items)


def _format_summary_categories(stats, selected):
    lines = ["Categories in export:"]
    for cat in sorted(stats):
        st = stats[cat]
        flag = "selected" if (selected is None or cat in selected) else "skipped (not selected)"
        extra = f", {st['skipped']} deleted/empty" if st["skipped"] else ""
        lines.append(f"  {cat}: {st['sources']} source(s), {st['highlights']} highlight(s){extra} [{flag}]")
    return "\n".join(lines)


def main(argv=None, fetch_fn=None, lookup_fn=None):
    p = argparse.ArgumentParser(
        prog="readwise-import",
        description="Import Readwise highlights as blog book quotes and bookmark posts.",
    )
    p.add_argument("--blog", type=Path, default=Path.home() / "dev" / "blog", help="blog checkout (default ~/dev/blog)")
    p.add_argument("--categories", default="books,articles",
                   help="comma-separated Readwise categories to import, or 'all' (default: books,articles)")
    p.add_argument("--input", type=Path, metavar="FILE", help="read Readwise export JSON from a local file")
    p.add_argument("--cache", type=Path, default=api.DEFAULT_CACHE, help="cached Readwise export JSON path")
    p.add_argument("--refresh", action="store_true", help="re-fetch from Readwise API even if cache exists")
    p.add_argument("--token", default=None, help="Readwise API token (default: READWISE_TOKEN env var)")
    p.add_argument("--token-stdin", action="store_true", help="read Readwise API token from stdin")
    p.add_argument("--ol-cache", type=Path, default=openlibrary.DEFAULT_CACHE, help="Open Library cache file")
    p.add_argument("--no-openlibrary", action="store_true",
                   help="skip Open Library lookups for unmatched books (use Readwise title/author)")
    p.add_argument("--skip-tag", action="append", default=None, metavar="TAG",
                   help="Readwise tag to omit (repeatable; default: liked)")
    p.add_argument("--no-skip-tags", action="store_true", help="keep all Readwise tags including defaults")
    p.add_argument("--combine-window", default="5m", metavar="SPAN",
                   help="combine consecutive non-book highlights from the same source within this gap "
                        "(e.g. 0, 1m, 2m, 5m, day, all; default: 5m)")
    p.add_argument("--review-out", type=Path, metavar="FILE",
                   help="write a CSV of planned posts (with an empty Skip column) and stop")
    p.add_argument("--review", type=Path, metavar="FILE",
                   help="a --review-out CSV: rows with anything in Skip are not imported")
    p.add_argument("--write", action="store_true", help="write the posts (default: dry run)")
    args = p.parse_args(argv)

    token = args.token or (sys.stdin.read().strip() if args.token_stdin else None) or os.environ.get("READWISE_TOKEN")
    raw_sources, origin = api.load_export(
        input_path=args.input,
        cache_path=args.cache,
        token=token,
        refresh=args.refresh,
        fetch_fn=fetch_fn or api._http_get,
    )
    skip_tags = () if args.no_skip_tags else (args.skip_tag if args.skip_tag is not None else DEFAULT_SKIP_TAGS)
    all_highlights, stats = parse_export(raw_sources, skip_tags=skip_tags)
    selected_cats = _parse_categories(args.categories)
    print(f"Loaded {len(raw_sources)} source(s) from {origin}")
    print(_format_summary_categories(stats, selected_cats))

    highlights = [
        h for h in all_highlights
        if selected_cats is None or h.source.category in selected_cats
    ]

    review_marked = set()
    if args.review:
        with args.review.open(newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r["Skip"].strip():
                    raw_key = r["Key"].strip()
                    review_marked.add(raw_key)
                    if raw_key.startswith("readwise:"):
                        for hid in raw_key.split(":", 1)[1].split(","):
                            if hid.strip():
                                review_marked.add(f"readwise:{hid.strip()}")
        before = len(highlights)
        highlights = [h for h in highlights if f"readwise:{h.id}" not in review_marked]
        review_skipped = before - len(highlights)
        print(f"skipped {review_skipped} highlight(s) marked in {args.review.name}")

    site = scan_site(args.blog)
    fresh = [h for h in highlights if f"readwise:{h.id}" not in site.imported_keys]
    skipped_imported = len(highlights) - len(fresh)
    groups = combine_highlights(fresh, args.combine_window)

    slugs = SlugBook(site.existing_slugs, site.taken_slugs)
    if lookup_fn is None:
        if args.no_openlibrary:
            def lookup_fn(title, authors, isbn):
                return openlibrary._fallback(title, authors, openlibrary.normalise_isbn(isbn))
        else:
            def lookup_fn(title, authors, isbn):
                return openlibrary.lookup(title, authors, isbn=isbn, cache_path=args.ol_cache)

    # Resolve each unique Readwise book once per run.
    book_resolutions = {}  # source.id -> (BookRecord, match_kind)
    matched_books, ol_books, unmatched_books = {}, {}, {}

    def resolve_book(source):
        if source.id in book_resolutions:
            return book_resolutions[source.id]
        authors = split_authors(source.author)
        existing = site.match_book(source.title, authors, isbn=source.asin)
        if existing is not None:
            matched_books[existing.slug] = source.title
            book_resolutions[source.id] = (existing, "site")
            return book_resolutions[source.id]
        ro = lookup_fn(source.title, authors, source.asin)
        # An Open Library lookup might resolve to a work already on the site by olidWork.
        olid = ro.get("olidWork")
        if olid and olid in site.by_olid:
            existing = site.by_olid[olid]
            matched_books[existing.slug] = source.title
            book_resolutions[source.id] = (existing, "site-olid")
            return book_resolutions[source.id]
        slug = slugs.slug_for(ro)
        rec = BookRecord(slug=slug, read_of=ro, authors=list(ro.get("author") or authors))
        if olid:
            ol_books[slug] = (source.title, ro.get("name"), olid)
            kind = "openlibrary"
        else:
            unmatched_books[slug] = (source.title, source.author)
            kind = "fallback"
        book_resolutions[source.id] = (rec, kind)
        return book_resolutions[source.id]

    planned = []
    review_rows = []
    used_paths = set()
    estimated_dates = 0
    no_url_articles = 0

    for group in groups:
        key = imported_key_for(group)
        if key in review_marked:
            continue
        hl0 = group[0]
        first = min(group, key=lambda h: (h.date, h.id))
        if hl0.source.category == "books":
            rec, match_kind = resolve_book(hl0.source)
            second = 0
            while True:
                path, text = render_book_quote(
                    hl0,
                    rec.read_of,
                    rec.slug,
                    authors=rec.authors,
                    series=rec.series,
                    series_numbers=rec.series_numbers,
                    second=second,
                )
                if path not in used_paths and not (args.blog / path).exists():
                    break
                second += 1
            book_slug = rec.slug
            imported_from = hl0.imported_from
        else:
            match_kind = "bookmark"
            book_slug = ""
            imported_from = "instapaper" if any(h.imported_from == "instapaper" for h in group) else hl0.imported_from
            if not (hl0.source.source_url or any(h.url for h in group) or hl0.source.readwise_url):
                no_url_articles += 1
            second = 0
            while True:
                path, text = render_bookmark_quote(group, second=second)
                if path not in used_paths and not (args.blog / path).exists():
                    break
                second += 1
        used_paths.add(path)
        for h in group:
            site.imported_keys.add(f"readwise:{h.id}")
        estimated_dates += first.date_estimated
        tags = []
        for h in group:
            for t in h.tags:
                if t not in tags:
                    tags.append(t)
        planned.append((path, text, group))
        review_rows.append([
            "",
            key,
            hl0.source.category,
            imported_from,
            len(group),
            first.date.isoformat(),
            "yes" if first.date_estimated else "",
            hl0.source.title,
            hl0.source.author,
            match_kind,
            book_slug,
            hl0.source.source_url or next((h.url for h in group if h.url), "") or "",
            "; ".join(tags),
            "\n\n---\n\n".join(h.text for h in group),
            "\n\n".join(h.note for h in group if h.note),
        ])

    if args.review_out:
        fields = [
            "Skip", "Key", "Category", "ImportedFrom", "Highlights", "Date", "Date estimated",
            "Source", "Author", "Match", "BookSlug", "URL", "Tags", "Quote", "Note",
        ]
        with args.review_out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(fields)
            w.writerows(review_rows)
        print(f"wrote {len(review_rows)} rows to {args.review_out}; put anything in Skip to leave a post out")
        return 0

    for path, text, group in planned:
        if args.write:
            target = args.blog / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        else:
            hl0 = group[0]
            count = f" ({len(group)} hls)" if len(group) > 1 else ""
            preview = hl0.text.replace("\n", " ")[:60]
            print(f"  {path}  [{hl0.source.category}{count}] {hl0.source.title}: {preview}")

    verb = "wrote" if args.write else "would write"
    by_cat = {}
    for _, _, group in planned:
        cat = group[0].source.category
        by_cat[cat] = by_cat.get(cat, 0) + 1
    cat_detail = ", ".join(f"{k}: {v}" for k, v in sorted(by_cat.items()))
    print(f"{verb} {len(planned)} ({cat_detail or 'none'}); skipped {skipped_imported} already imported")
    if matched_books or ol_books or unmatched_books:
        print(
            f"books: {len(matched_books)} matched existing site books, "
            f"{len(ol_books)} matched via Open Library, "
            f"{len(unmatched_books)} unmatched (fallback)"
        )
        if ol_books:
            print("  new books via Open Library:")
            for slug, (rw_title, ol_title, olid) in sorted(ol_books.items()):
                print(f"    {slug}: {rw_title!r} -> {ol_title!r} ({olid})")
        if unmatched_books:
            print("  new books without Open Library match:")
            for slug, (rw_title, rw_author) in sorted(unmatched_books.items()):
                print(f"    {slug}: {rw_title!r} by {rw_author!r}")
    if no_url_articles:
        print(f"non-book highlights without URL (written as post_type: quote): {no_url_articles}")
    if estimated_dates:
        print(f"estimated dates (missing highlighted_at): {estimated_dates}")
    if not args.write and planned:
        print("dry run: rerun with --write to create the files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
