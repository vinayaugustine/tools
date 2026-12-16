"""Open Library lookup (cover, OLIDs) with a JSON cache on disk.

Mirrors the Indiekit book plugin's lookupIsbn, plus a title/author search for
books exported without an ISBN. A lookup never raises: when Open Library is
down or has no match, the cite is built from the export alone.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

OL = "https://openlibrary.org"
DEFAULT_CACHE = Path.home() / ".cache" / "book-import" / "openlibrary.json"


def _http_get(url):
    """Fetch JSON; None for 404; raise on anything else (after one retry)."""
    req = urllib.request.Request(url, headers={"User-Agent": "tools/book-import (generic)"})
    for attempt in (0, 1):
        time.sleep(0.3)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt:
                raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt:
                raise


def normalise_isbn(text):
    cleaned = re.sub(r"[\s-]", "", text or "").upper()
    return cleaned if re.fullmatch(r"\d{9}[\dX]|\d{13}", cleaned) else None


def _last(key):
    return str(key).split("/")[-1]


def _cover(n):
    return f"https://covers.openlibrary.org/b/id/{n}-L.jpg" if isinstance(n, int) and n > 0 else None


def _by_isbn(isbn, fetch):
    edition = fetch(f"{OL}/isbn/{isbn}.json")
    if not edition:
        return None
    work = _last(edition["works"][0]["key"]) if edition.get("works") else None
    keys = [a["key"] for a in edition.get("authors", [])]
    if not keys and work:
        data = fetch(f"{OL}/works/{work}.json") or {}
        keys = [a["author"]["key"] for a in data.get("authors", []) if a.get("author")]
    names = [(fetch(f"{OL}/authors/{_last(k)}.json") or {}).get("name") for k in keys]
    cite = {"type": "cite", "name": edition.get("title"), "author": [n for n in names if n]}
    if work:
        cite["url"] = f"{OL}/works/{work}"
    if _cover((edition.get("covers") or [None])[0]):
        cite["photo"] = _cover(edition["covers"][0])
    cite["isbn"] = isbn
    cite["olidEdition"] = _last(edition["key"])
    if work:
        cite["olidWork"] = work
    return cite


def _by_search(read, fetch):
    q = urllib.parse.urlencode({"title": read.title, "author": read.authors[0] if read.authors else "", "limit": 1})
    docs = (fetch(f"{OL}/search.json?{q}") or {}).get("docs") or []
    if not docs:
        return None
    d = docs[0]
    cite = {"type": "cite", "name": d.get("title") or read.title, "author": d.get("author_name") or read.authors}
    if d.get("cover_i"):
        cite["photo"] = _cover(d["cover_i"])
    cite["url"] = f"{OL}{d['key']}"
    if read.isbn:
        cite["isbn"] = read.isbn
    if d.get("cover_edition_key"):
        cite["olidEdition"] = d["cover_edition_key"]
    cite["olidWork"] = _last(d["key"])
    return cite


def _fallback(read, isbn):
    cite = {"type": "cite", "name": read.title, "author": list(read.authors)}
    if isbn:
        cite["isbn"] = isbn
    return cite


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) >= 4}


def _plausible(read, cite):
    """Open Library sometimes returns another book for an ISBN. Trust it only if its title shares a
    word (4+ letters) with the exported one, or one of the titles has no such word to compare."""
    a, b = _words(read.title), _words(cite.get("name"))
    return not a or not b or bool(a & b)


def _fuller_title(read, cite):
    """Open Library's title is sometimes only the start of the exported one: a stub ("Y" for "Y: The
    Last Man - The Deluxe Edition Book One") or missing the volume ("Saga" for "Saga, Volume 8").
    Then the exported title names the post; cover and OLIDs stay. A dropped subtitle alone is fine."""
    ours, theirs = re.findall(r"[a-z0-9]+", read.title.lower()), re.findall(r"[a-z0-9]+", str(cite.get("name", "")).lower())
    if not (theirs and len(theirs) < len(ours) and ours[:len(theirs)] == theirs):
        return cite
    stub = len("".join(theirs)) < 4                                    # "Y"
    numbered = bool(re.search(r"\b(vol|volume|book|part|deluxe)\b", " ".join(ours[len(theirs):])))   # "Saga" for "Saga, Volume 8"
    if stub or numbered:
        return dict(cite, name=read.title)
    return cite


def lookup(read, fetch=_http_get, cache_path=DEFAULT_CACHE):
    isbn = normalise_isbn(read.isbn)
    key = isbn or f"{read.title.lower()}|{(read.authors or [''])[0].lower()}"
    cache_path = Path(cache_path)
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    if key in cache:
        return _fuller_title(read, cache[key]) if _plausible(read, cache[key]) else _fallback(read, isbn)
    try:
        cite = (_by_isbn(isbn, fetch) if isbn else None) or _by_search(read, fetch)
    except Exception:  # Open Library down: don't cache, use the export's fields
        return _fallback(read, isbn)
    cite = cite or _fallback(read, isbn)
    cache[key] = cite
    cite = _fuller_title(read, cite) if _plausible(read, cite) else _fallback(read, isbn)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return cite
