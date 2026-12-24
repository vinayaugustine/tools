"""Read Goodreads, StoryGraph and Audible-list CSVs into one record type."""
import csv
import datetime as dt
import html
import re
from dataclasses import dataclass
from pathlib import Path

DNF_SHELVES = ("dnf", "did-not-finish")


@dataclass
class Read:
    source: str
    source_id: str
    title: str
    authors: list
    isbn: str | None
    kind: str  # finished | dnf | want
    date: dt.date
    date_estimated: bool
    rating: float | None
    review: str
    read_index: int = 0
    date_unknown: bool = False
    format: str = ""   # Goodreads Binding / StoryGraph Format
    link: str = ""     # Audible-list url column
    platform: str = "" # reading-list Platform column: audible | libby | spotify


def normalise_format(text) -> str:
    """Goodreads Binding / StoryGraph Format to print | ebook | audio ("" when unknown)."""
    t = (text or "").strip().lower()
    if not t or "unknown" in t:
        return ""
    if "audio" in t or "mp3" in t:
        return "audio"
    if any(w in t for w in ("kindle", "ebook", "e-book", "digital", "nook", "kobo")):
        return "ebook"
    return "print"


def detect(path) -> str:
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = set(next(csv.reader(f)))
    if {"Book Id", "Exclusive Shelf"} <= header:
        return "goodreads"
    if {"Read Status", "Star Rating"} <= header:
        return "storygraph"
    if {"title", "author", "date_finished"} <= header:
        return "audible"
    if {"Finished", "Title", "Author", "Platform"} <= header:
        return "list"
    raise ValueError(f"{path}: not a Goodreads, StoryGraph, Audible-list or reading-list CSV")


def parse(path, want=False, dnf_shelves=DNF_SHELVES) -> list:
    source = detect(path)
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    fn = {"goodreads": _goodreads, "storygraph": _storygraph, "audible": _audible, "list": _list}[source]
    out = []
    for row in rows:
        out.extend(fn(row, want, tuple(dnf_shelves)))
    return out


def _date(text):
    text = (text or "").strip()
    return dt.datetime.strptime(text, "%Y/%m/%d").date() if text else None


def _isbn(text):
    digits = re.sub(r"[^0-9Xx]", "", text or "")
    return digits.upper() if len(digits) in (10, 13) else None


def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _rating(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _html_to_markdown(text):
    text = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"</?(i|em)>", "*", text, flags=re.I)
    text = re.sub(r"</?(b|strong)>", "**", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _goodreads(row, want, dnf_shelves):
    shelf = row["Exclusive Shelf"].strip()
    shelves = {s.strip() for s in row["Bookshelves"].split(",")}
    if shelf in dnf_shelves or any(s in shelves for s in dnf_shelves):
        kind = "dnf"
    elif shelf == "read":
        kind = "finished"
    elif shelf == "to-read" and want:
        kind = "want"
    else:
        return []
    added = _date(row["Date Added"])
    read = _date(row["Date Read"]) if kind != "want" else None
    authors = [row["Author"].strip()] + [a.strip() for a in row["Additional Authors"].split(",") if a.strip()]
    title = re.sub(r"\s+\([^()]*#\d+[^()]*\)$", "", row["Title"].strip())   # "Title (Series, #2)"
    return [Read("goodreads", row["Book Id"], title, authors,
                 _isbn(row["ISBN13"]) or _isbn(row["ISBN"]), kind, read or added, read is None and kind != "want",
                 _rating(row["My Rating"]), _html_to_markdown(row["My Review"]), format=row["Binding"].strip())]


def _storygraph(row, want, dnf_shelves):
    status = row["Read Status"].strip()
    kind = {"read": "finished", "did-not-finish": "dnf", "to-read": "want" if want else None}.get(status)
    if kind is None:
        return []
    authors = [a.strip() for a in row["Authors"].split(",") if a.strip()]
    uid = row["ISBN/UID"].strip()
    sid = uid or f"{_norm(row['Title'])}|{_norm(authors[0] if authors else '')}"
    common = dict(source="storygraph", source_id=sid, title=row["Title"].strip(), authors=authors,
                  isbn=_isbn(uid), kind=kind, rating=_rating(row["Star Rating"]), review=row["Review"].strip(),
                  format=row["Format"].strip())
    if kind == "want":
        return [Read(date=_date(row["Date Added"]), date_estimated=False, **common)]
    ends = []
    for part in row["Dates Read"].split(","):
        part = part.strip()
        if part:
            ends.append(_date(part.split("-")[-1]))
    if ends:
        return [Read(date=d, date_estimated=False, read_index=i, **common) for i, d in enumerate(ends)]
    last = _date(row["Last Date Read"])
    return [Read(date=last or _date(row["Date Added"]), date_estimated=last is None, **common)]


def _audible(row, want, dnf_shelves):
    author = row["author"].strip()
    return [Read("audible", f"{_norm(row['title'])}|{_norm(author)}", row["title"].strip(), [author], None,
                 "finished", _date(row["date_finished"]), False, _rating(row.get("rating")), "",
                 format="audio", link=(row.get("url") or "").strip())]


def _list(row, want, dnf_shelves):
    """A hand-kept reading list: Finished (M/D/YYYY), Title, Author, Platform (Book or where it was
    listened to), Approximate (non-empty when the date is a guess), and optionally URL
    (an Audible or Spotify page, as in the Audible list)."""
    title = row["Title"].strip()
    if not title or not row["Finished"].strip():
        return []
    authors = [a.strip() for a in re.split(r"\s*(?:&|\band\b|,)\s*", row["Author"] or "") if a.strip()]
    platform = (row["Platform"] or "").strip().lower()
    audio = platform not in ("", "book")
    return [Read("list", f"{_norm(title)}|{_norm(authors[0] if authors else '')}", title, authors, None,
                 "finished", dt.datetime.strptime(row["Finished"].strip(), "%m/%d/%Y").date(),
                 bool((row.get("Approximate") or "").strip()), None, "",
                 format="audio" if audio else "print", platform=platform if audio else "",
                 link=(row.get("URL") or row.get("url") or "").strip())]
