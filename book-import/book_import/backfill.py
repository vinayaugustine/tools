"""Add `format` (and audio wording) to posts imported before editions existed.

Line-level edits of the front matter, no YAML round trip, so diffs stay minimal.
"""
from .parse import normalise_format, parse
from .render import _q, _title
from .slugs import read_posts


def _patch(text, fmt, title):
    lines = text.splitlines(keepends=True)
    start = next(i for i, l in enumerate(lines) if l.rstrip("\r\n") == "readOf:")
    end = start + 1
    while end < len(lines) and lines[end].startswith("  "):
        end += 1
    block = range(start + 1, end)
    existing = next((i for i in block if lines[i].startswith("  format:")), None)
    if existing is not None:
        eol = "\r\n" if lines[existing].endswith("\r\n") else "\n"
        lines[existing] = f"  format: {fmt}{eol}"
        return _retitle(lines, title, eol)
    after = next((i for i in block if lines[i].startswith("  isbn:")), None)
    if after is None:
        after = next((i for i in block if lines[i].startswith("  name:")), start)
        for i in block:
            if lines[i].startswith("  author:") or (i > after and lines[i].startswith("    - ")):
                after = max(after, i)
    eol = "\r\n" if lines[after].endswith("\r\n") else "\n"
    lines.insert(after + 1, f"  format: {fmt}{eol}")
    return _retitle(lines, title, eol)


def _retitle(lines, title, eol):
    if title:
        i = next(i for i, l in enumerate(lines) if l.startswith("title:"))
        lines[i] = f"title: {_q(title)}{eol}"
    return "".join(lines)


def run(files, blog, write):
    posts = {}
    for path, fm in read_posts(blog):
        if fm.get("importedKey"):
            posts[fm["importedKey"]] = (path, fm)
    counts = {"patched": 0, "unchanged": 0, "missing": 0}
    for f in files:
        for read in parse(f, want=True):
            fmt = normalise_format(read.format)
            found = posts.get(f"{read.source}:{read.source_id}:{read.read_index}")
            if not found:
                counts["missing"] += 1
                continue
            path, fm = found
            if not fmt or (fm["readOf"] or {}).get("format") == fmt:
                counts["unchanged"] += 1
                continue
            counts["patched"] += 1
            if write:
                title = _title(read, fm["readOf"]) if fmt == "audio" else None
                with open(path, newline="", encoding="utf-8") as fh:
                    text = fh.read()
                with open(path, "w", newline="", encoding="utf-8") as fh:
                    fh.write(_patch(text, fmt, title))
    return counts
