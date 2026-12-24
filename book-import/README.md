# book-import

Imports Goodreads, StoryGraph and hand-listed Audible reading history as book posts for the blog, so `/books/` and `/books/<year>/` cover past reading.

## Use

    ./book-import goodreads_library_export.csv storygraph.csv audible.csv --blog ~/dev/blog
    ./book-import goodreads_library_export.csv --blog ~/dev/blog --write

Without `--write` it only lists what it would create. Options: `--want` also imports
to-read shelves (off by default), `--dnf-shelf NAME` names a Goodreads shelf that means
did-not-finish (default `dnf`, `did-not-finish`), `--cache PATH` moves the Open Library cache
(default `~/.cache/book-import/openlibrary.json`). `--skip-added-date YYYY/MM/DD` (repeatable)
skips reads that have no read date and were added on that day, for bulk imports whose *Date Added* means nothing.
`--undated-added-date YYYY/MM/DD` (repeatable) imports those bulk reads instead with `dateUnknown: true`
(so the blog files them under `/books/undated/` instead of that year).

The Audible list is a CSV you write by hand (Audible has no export):

    title,author,date_finished,rating
    Project Hail Mary,Andy Weir,2026/03/04,5

Every Audible-list row is recorded as an audiobook (`format: audio`, so the post says "listening").
An optional `url` column takes an Audible product link (`https://www.audible.com/pd/...`); the importer
fetches that page for the cover and narrator and records `platform`, `platformUrl` and `platformId`.
Any other link is stored as a platform and link only, without fetching it, and a failed fetch does the same.

To add the edition format to posts imported earlier, pass the same export files with `--backfill-format`
(dry run unless `--write`). Each read whose `importedKey` matches a post gets `format:` in `readOf`, and an
audio post's title is rewritten to "listening" wording. Nothing else in the file changes, and rerunning is a no-op.

A reading list kept by hand (a spreadsheet export) also works. *Platform* is `Book` for print,
or where it was listened to (`Audible`, `Libby`, `Spotify`: format `audio`); anything in *Approximate*
sets `dateEstimated`. Posts get `importedFrom: list`, which the blog hides from `/blog/` without a
"Migrated from" note:

    ,Finished,Title,Author,Platform,Approximate,
    ,11/14/2026,A Parade of Horribles,Matt Dinniman,Audible,,
    ,8/1/2026,Legends and Lattes,Travis Baldree,Book,1,

To review before importing, write a CSV of the posts it would create, mark rows to leave out in
the `Skip` column (anything non-empty), then import with it:

    ./book-import goodreads.csv storygraph.csv --review-out review.csv
    ./book-import goodreads.csv storygraph.csv --review review.csv --write

Tests: `uv run --with pytest pytest`.

## Notes

- One post per read: `finished`, `dnf` (readStatus `abandoned`) or, with `--want`, `want`.
  Currently-reading is never imported. StoryGraph *Dates Read* gives one post per read; Goodreads
  gives one (its *Read Count* does not say when the earlier reads were).
- Posts are dated noon New York time on the day read, written to `content/posts/YYYY/MM/DD/HHMMSS.md`
  (seconds bumped on a same-day clash) with `importedFrom` and `importedKey` in the front matter.
  A read with no date uses *Date Added* and gets `dateEstimated: true`.
- Covers and OLIDs come from Open Library by ISBN, else by title and author. If it has no match, or is
  unreachable, the post is still written without them.
- Slugs follow the Indiekit book plugin and reuse the slug of any book already posted on the site.
  The plugin itself can't see posts written this way, so a later post about an imported book relies on
  that match when you write the slug by hand.
- Rerunning is safe: reads already imported, or the same book finished the same day from another site,
  are skipped.

- There is no Audible library fetch. An `audible-fetch` script (unofficial `audible` client) was
  tried and removed: it never worked, because Amazon's sign-in never sent the CVF one-time code,
  and the browser sign-in fallback was never run. Audiobooks come from a hand-kept list instead.

## Origin

Made for https://github.com/vinayaugustine/blog/issues/14.
