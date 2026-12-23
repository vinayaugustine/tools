# tools

Small tools, each in its own folder. Most were built with an AI coding agent; see
[AGENTS.md](AGENTS.md) for how they are made and how to start a new one.

## Photos

- [face-stripes](face-stripes/): Evens out coloured light stripes (prism bands, coloured shadows) on faces in a photo, and saves the fix as a revertible edit in Apple Photos.

## Books

- [book-import](book-import/): Imports Goodreads, StoryGraph and hand-listed Audible reading history as book posts for the blog, so `/books/` and `/books/<year>/` cover past reading.
- [readwise-import](readwise-import/): Imports Readwise highlights from books and articles as blog book quotes and bookmark posts, with a summary of other categories so they can be imported later.

## Starting a tool

Copy a template from [templates/](templates/) (`python`, `swift`, `html`), then
run `uv run scripts/check.py`. A request from another repo ("build a tool in the
tools repo for ...") is made here; see [docs/other-repos.md](docs/other-repos.md).
