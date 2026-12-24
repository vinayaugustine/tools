"""Turn one Read plus its Open Library cite into a book post file."""
import datetime as dt
import json
from zoneinfo import ZoneInfo

from .parse import normalise_format

TZ = ZoneInfo("America/New_York")
STATUS = {"finished": "finished", "dnf": "abandoned", "want": "to-read"}
FROM = {"goodreads": "Goodreads", "storygraph": "StoryGraph", "audible": "Audible"}


def _q(text):
    return json.dumps(str(text), ensure_ascii=False)


def _num(x):
    return str(int(x)) if float(x) == int(x) else str(x)


def _by(authors):
    if not authors:
        return ""
    names = [authors] if isinstance(authors, str) else list(authors)
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f" by {joined}"


def _title(read, read_of):
    name = read_of["name"]
    audio = normalise_format(read.format) == "audio"
    if read.kind == "want":
        return f"Want to {'listen to' if audio else 'read'}: {name}{_by(read_of.get('author'))}"
    if read.kind == "dnf":
        return f"Stopped {'listening to' if audio else 'reading'} {name}"
    r = read.rating
    stars = f" {'★' * int(r)}{'☆' * (5 - int(r))}" if r and float(r).is_integer() and 1 <= r <= 5 else ""
    return f"Finished {'listening to ' if audio else ''}{name}{stars}"


def render(read, read_of, slug, second=0):
    """Return (path relative to the blog root, file text)."""
    when = dt.datetime.combine(read.date, dt.time(12), tzinfo=TZ) + dt.timedelta(seconds=second)
    stamp = when.isoformat()
    authors = [a for a in (read_of.get("author") or []) if a]
    lines = [
        "---", f"date: {stamp}", f"publishDate: {stamp}", f"title: {_q(_title(read, read_of))}",
        f"bookKind: {read.kind}", "readOf:", "  type: cite", f"  name: {_q(read_of['name'])}",
    ]
    if len(authors) == 1:
        lines.append(f"  author: {_q(authors[0])}")
    elif authors:
        lines += ["  author:"] + [f"    - {_q(a)}" for a in authors]
    for key in ("photo", "url"):
        if read_of.get(key):
            lines.append(f"  {key}: {read_of[key]}")
    if read_of.get("isbn"):
        lines.append(f"  isbn: {_q(read_of['isbn'])}")
    for key in ("format", "platform", "platformUrl", "platformId"):
        if read_of.get(key):
            lines.append(f"  {key}: {read_of[key]}")
    if read_of.get("narrator"):
        lines += ["  narrator:"] + [f"    - {_q(n)}" for n in read_of["narrator"]]
    for key in ("olidEdition", "olidWork"):
        if read_of.get(key):
            lines.append(f"  {key}: {read_of[key]}")
    lines += [f"books: {slug}", f"readStatus: {STATUS[read.kind]}"]
    if read.rating:
        lines.append(f"rating: {_num(read.rating)}")
    lines += [f"importedFrom: {read.source}", f"importedKey: {_q(f'{read.source}:{read.source_id}:{read.read_index}')}"]
    if read.date_unknown:
        lines.append("dateUnknown: true")
    elif read.date_estimated:
        lines.append("dateEstimated: true")
    lines.append("---")
    body = (read.review.rstrip() + "\n") if read.review else ""
    path = f"content/posts/{when:%Y/%m/%d}/{when:%H%M%S}.md"
    return path, "\n".join(lines) + "\n" + body
