"""Render Readwise highlights as Hugo posts (book quotes and article bookmarks)."""
import datetime as dt
import json


def _q(text):
    return json.dumps(str(text), ensure_ascii=False)


def _as_list(val):
    if isinstance(val, list):
        return [str(x) for x in val if x]
    if isinstance(val, str) and val:
        return [val]
    return []


def _tags_for(highlights):
    items = highlights if isinstance(highlights, (list, tuple)) else [highlights]
    out = ["quotations"]
    for hl in items:
        for t in hl.tags:
            if t and t not in out:
                out.append(t)
    return out


def imported_key_for(highlights):
    items = highlights if isinstance(highlights, (list, tuple)) else [highlights]
    return "readwise:" + ",".join(h.id for h in items)


def _blockquote(text):
    lines = []
    for line in text.strip().splitlines():
        lines.append(f"> {line}" if line.strip() else ">")
    return "\n".join(lines)


def _progress_for(highlight):
    if highlight.location_type == "page" and highlight.location not in (None, "", 0, "0"):
        return f"p. {highlight.location}"
    return None


def render_book_quote(highlight, read_of, slug, authors=None, series=None, series_numbers=None, second=0):
    """Return (path relative to blog root, markdown text) for a book quote post."""
    when = highlight.date + dt.timedelta(seconds=second)
    stamp = when.isoformat()
    ro_authors = _as_list(read_of.get("author"))
    filed_authors = list(authors) if authors else list(ro_authors)
    lines = [
        "---",
        f"date: {stamp}",
        f"publishDate: {stamp}",
        "bookKind: quote",
        "readOf:",
        "  type: cite",
        f"  name: {_q(read_of['name'])}",
    ]
    if len(ro_authors) == 1:
        lines.append(f"  author: {_q(ro_authors[0])}")
    elif ro_authors:
        lines += ["  author:"] + [f"    - {_q(a)}" for a in ro_authors]
    if read_of.get("display"):
        lines.append(f"  display: {_q(read_of['display'])}")
    for key in ("photo", "url"):
        if read_of.get(key):
            lines.append(f"  {key}: {read_of[key]}")
    if read_of.get("isbn"):
        lines.append(f"  isbn: {_q(read_of['isbn'])}")
    for key in ("olidEdition", "olidWork"):
        if read_of.get(key):
            lines.append(f"  {key}: {read_of[key]}")
    lines.append(f"books: {slug}")
    if filed_authors:
        lines += ["authors:"] + [f"  - {_q(a)}" for a in filed_authors]
    if series:
        lines += ["series:"] + [f"  - {_q(s)}" for s in series]
        if series_numbers and any(series_numbers):
            padded = list(series_numbers) + [""] * max(0, len(series) - len(series_numbers))
            lines += ["seriesNumbers:"] + [f"  - {_q(n)}" for n in padded[:len(series)]]
    lines.append(f"quotation: {_q(highlight.text)}")
    progress = _progress_for(highlight)
    if progress:
        lines.append(f"progress: {_q(progress)}")
    lines += ["tags:"] + [f"  - {_q(t)}" for t in _tags_for(highlight)]
    lines += [
        f"importedFrom: {highlight.imported_from}",
        f"importedKey: {_q(f'readwise:{highlight.id}')}",
    ]
    if highlight.date_estimated:
        lines.append("dateEstimated: true")
    lines.append("---")
    body = f"\n{highlight.note.rstrip()}\n" if highlight.note else ""
    path = f"content/posts/{when:%Y/%m/%d}/{when:%H%M%S}.md"
    return path, "\n".join(lines) + "\n" + body


def render_bookmark_quote(highlights, second=0):
    """Return (path relative to blog root, markdown text) for one or more combined highlights."""
    items = list(highlights) if isinstance(highlights, (list, tuple)) else [highlights]
    first = min(items, key=lambda h: (h.date, h.id))
    when = first.date + dt.timedelta(seconds=second)
    stamp = when.isoformat()
    src = items[0].source
    bookmark_url = src.source_url or next((h.url for h in items if h.url), None) or src.readwise_url
    title = src.title or bookmark_url or "Untitled highlight"
    imported_from = "instapaper" if any(h.imported_from == "instapaper" for h in items) else items[0].imported_from
    lines = [
        "---",
        f"date: {stamp}",
        f"publishDate: {stamp}",
        f"title: {_q(title)}",
    ]
    if bookmark_url:
        lines.append(f"bookmarkOf: {bookmark_url}")
    else:
        lines.append('post_type: "quote"')
    lines += ["tags:"] + [f"  - {_q(t)}" for t in _tags_for(items)]
    lines += [
        f"importedFrom: {imported_from}",
        f"importedKey: {_q(imported_key_for(items))}",
    ]
    if first.date_estimated:
        lines.append("dateEstimated: true")
    lines.append("---")
    parts = []
    for hl in items:
        parts.append(_blockquote(hl.text))
        if hl.note:
            parts.append(hl.note.rstrip())
    body = "\n" + "\n\n".join(parts) + "\n"
    path = f"content/posts/{when:%Y/%m/%d}/{when:%H%M%S}.md"
    return path, "\n".join(lines) + "\n" + body
