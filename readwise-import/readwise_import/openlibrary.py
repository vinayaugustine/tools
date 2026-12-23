"""Open Library lookup (cover, OLIDs) with a JSON cache on disk.

Shares the same cache format and default path as book-import so lookups already
cached there are reused without extra network calls. Never raises: when Open
Library is down or has no match, falls back to Readwise's title and author.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .site import normalise_isbn

OL = "https://openlibrary.org"
DEFAULT_CACHE = Path.home() / ".cache" / "book-import" / "openlibrary.json"


def _http_get(url):
    """Fetch JSON; None for 404; raise on anything else (after one retry)."""
    req = urllib.request.Request(url, headers={"User-Agent": "tools/readwise-import (generic)"})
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


def _by_search(title, authors, isbn, fetch):
    q = urllib.parse.urlencode({"title": title, "author": authors[0] if authors else "", "limit": 1})
    docs = (fetch(f"{OL}/search.json?{q}") or {}).get("docs") or []
    if not docs:
        return None
    d = docs[0]
    cite = {"type": "cite", "name": d.get("title") or title, "author": d.get("author_name") or list(authors)}
    if d.get("cover_i"):
        cite["photo"] = _cover(d["cover_i"])
    cite["url"] = f"{OL}{d['key']}"
    if isbn:
        cite["isbn"] = isbn
    if d.get("cover_edition_key"):
        cite["olidEdition"] = d["cover_edition_key"]
    cite["olidWork"] = _last(d["key"])
    return cite


def _fallback(title, authors, isbn):
    cite = {"type": "cite", "name": title, "author": list(authors)}
    if isbn:
        cite["isbn"] = isbn
    return cite


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) >= 4}


def _plausible(title, cite):
    a, b = _words(title), _words(cite.get("name"))
    return not a or not b or bool(a & b)


def _fuller_title(title, cite):
    ours = re.findall(r"[a-z0-9]+", title.lower())
    theirs = re.findall(r"[a-z0-9]+", str(cite.get("name", "")).lower())
    if ours and ours == theirs and title != cite.get("name"):
        return dict(cite, name=title)
    if not (theirs and len(theirs) < len(ours) and ours[:len(theirs)] == theirs):
        return cite
    stub = len("".join(theirs)) < 4
    numbered = bool(re.search(r"\b(vol|volume|book|part|deluxe)\b", " ".join(ours[len(theirs):])))
    if stub or numbered:
        return dict(cite, name=title)
    return cite


def lookup(title, authors, isbn=None, fetch=_http_get, cache_path=DEFAULT_CACHE):
    isbn = normalise_isbn(isbn)
    key = isbn or f"{title.lower()}|{(authors or [''])[0].lower()}"
    cache_path = Path(cache_path)
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    if key in cache:
        return _fuller_title(title, cache[key]) if _plausible(title, cache[key]) else _fallback(title, authors, isbn)
    try:
        cite = (_by_isbn(isbn, fetch) if isbn else None) or _by_search(title, authors, isbn, fetch)
    except Exception:
        return _fallback(title, authors, isbn)
    cite = cite or _fallback(title, authors, isbn)
    cache[key] = cite
    cite = _fuller_title(title, cite) if _plausible(title, cite) else _fallback(title, authors, isbn)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True), encoding="utf-8")
    return cite
