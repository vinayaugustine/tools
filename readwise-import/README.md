# readwise-import

Imports Readwise highlights from books and articles as blog book quotes and bookmark posts, with a summary of other categories so they can be imported later.

## Use

    READWISE_TOKEN=… ./readwise-import --blog ~/dev/blog
    READWISE_TOKEN=… ./readwise-import --blog ~/dev/blog --write

Without `--write` it only prints a summary and the posts it would create. The first API run
caches the raw export JSON at `~/.cache/readwise-import/export.json` so later dry runs, reviews
and other categories work offline (`--refresh` re-fetches from the API; `--input FILE` reads a
local JSON export instead).

Options:

- `--categories LIST`: comma-separated Readwise categories to import, or `all` (default:
  `books,articles`). Every run prints counts for all categories in the export so categories such
  as `tweets`, `podcasts` or `supplementals` can be imported in a later pass.
- `--blog PATH`: blog checkout (default `~/dev/blog`).
- `--token TOKEN` / `--token-stdin`: Readwise API token (default: `READWISE_TOKEN` env var;
  `--token-stdin` reads it from stdin, e.g. piped from `op read`).
- `--cache PATH` / `--refresh` / `--input FILE`: control where the Readwise export JSON comes from.
- `--ol-cache PATH`: Open Library cache file (default `~/.cache/book-import/openlibrary.json`,
  shared with `book-import`). `--no-openlibrary` skips Open Library lookups.
- `--skip-tag TAG` / `--no-skip-tags`: Readwise tags to omit (default: `liked`, Instapaper's
  synthetic tag; `--skip-tag` is repeatable).
- `--combine-window SPAN`: combine consecutive non-book highlights from the same source within
  `SPAN` of the previous one (`0`, `1m`, `2m`, `5m`, `15m`, `day`, `all`; default `5m`).
- `--review-out FILE` / `--review FILE`: write a CSV of planned posts with a `Skip` column,
  mark rows to leave out, then import with `--review FILE --write`.

Tests: `uv run --with pytest pytest`.

## Notes

- One post per highlight, dated to `highlighted_at` in `America/New_York` (falling back to
  `created_at`/`updated_at` with `dateEstimated: true`) and written to
  `content/posts/YYYY/MM/DD/HHMMSS.md` (seconds bumped on same-second collisions).
- **Books** (`category: books`) become untitled `bookKind: quote` posts with `quotation:` and any
  Readwise note as the body. Books already in `content/posts/` are matched first (reusing their
  `books` slug, `readOf`, `authors`, `series` and `seriesNumbers`); unmatched books are looked up
  on Open Library with the same slug rules as `book-import`.
- **Articles** (and other non-book categories when selected) become titled bookmark posts
  (`bookmarkOf: <url>`) with the highlight as a Markdown blockquote and any note below it.
- Every imported post carries the `quotations` tag plus normalized Readwise tags,
  `importedFrom: instapaper` (when Readwise `source` is `instapaper` or tagged `Liked`) or
  `importedFrom: readwise`, and `importedKey: "readwise:<highlight_id>"`. Rerunning skips
  highlights already imported. Deleted, discarded and empty highlights are skipped.

## Origin

Made for https://github.com/vinayaugustine/blog/issues/25.
