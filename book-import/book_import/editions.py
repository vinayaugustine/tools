"""Edition links: recognise an Audible or Spotify link and read an Audible page.

A port of the Indiekit book plugin's lib/editions.js. `lookup_link` fetches only
the canonical Audible URL that `identify_link` builds (never the pasted link);
any other host, Spotify included, is recognised but never fetched.
"""
import json
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

_ENTITIES = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'"}
_AUDIBLE_HOST = re.compile(r"^(?:www\.)?audible\.(?:com|co\.uk|com\.au|ca|de|fr|it|es|co\.jp|in)$")
_AUDIBLE_PATH = re.compile(r"^/pd/(?:[^/]+/)?([0-9A-Za-z]{10})/?$")
_SPOTIFY_PATH = re.compile(r"^/(audiobook|show)/([0-9A-Za-z]+)/?$")
_LD_JSON = re.compile(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>([\s\S]*?)</script>", re.I)


def _decode(text):
    """Decode entities in a single pass, so `&amp;lt;` becomes `&lt;`."""
    return re.sub(r"&(?:amp|lt|gt|quot|#39);", lambda m: _ENTITIES[m.group(0)], str(text))


def identify_link(url):
    """Canonical {platform, platformUrl[, platformId]} for a pasted link, or None."""
    try:
        parts = urlsplit(str(url).strip())
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    bare = re.sub(r"^www\.", "", host)

    if _AUDIBLE_HOST.match(host):
        m = _AUDIBLE_PATH.match(parts.path)
        if m:
            return {"platform": "audible", "platformUrl": f"https://www.{bare}/pd/{m.group(1)}",
                    "platformId": m.group(1)}
    if host == "open.spotify.com":
        m = _SPOTIFY_PATH.match(parts.path)
        if m:
            return {"platform": "spotify", "platformUrl": f"https://open.spotify.com/{m.group(1)}/{m.group(2)}",
                    "platformId": m.group(2)}
    origin = f"{parts.scheme}://{host}" + (f":{port}" if port else "")
    return {"platform": bare, "platformUrl": f"{origin}{parts.path}"}


def _names(value):
    items = value if isinstance(value, list) else [value]
    out = []
    for entry in items:
        name = entry if isinstance(entry, str) else (entry.get("name", "") if isinstance(entry, dict) else "")
        name = _decode(name).strip()
        if name:
            out.append(name)
    return out


def _ld_objects(html):
    objects = []
    for m in _LD_JSON.finditer(html):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue   # malformed block: ignore it
        objects.extend(data if isinstance(data, list) else [data])
    return objects


def parse_audible(html, link):
    """Read-of fields from an Audible product page; ValueError if it has no Audiobook block."""
    for item in _ld_objects(html):
        kind = item.get("@type") if isinstance(item, dict) else None
        if "Audiobook" in (kind if isinstance(kind, list) else [kind]):
            book = item
            break
    else:
        raise ValueError("No audiobook data on page")
    result = {"type": "cite", "name": _decode(book.get("name") or "").strip(), "author": _names(book.get("author"))}
    narrator = _names(book.get("readBy"))
    if narrator:
        result["narrator"] = narrator
    result["photo"] = book.get("image")
    result.update(format="audio", platform=link["platform"], platformUrl=link["platformUrl"],
                  platformId=link.get("platformId"))
    return result


def _fetch_text(url):
    """Fetch a page as text (generic User-Agent, 5s timeout, one retry); raises on failure."""
    req = urllib.request.Request(url, headers={"User-Agent": "tools/book-import (generic)"})
    for attempt in (0, 1):
        time.sleep(0.3)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt:
                raise


def lookup_link(url, fetch=_fetch_text):
    """Edition fields for a pasted link, or None if it is not a usable link.

    Only a canonical Audible URL is fetched; any other host, and any failed or
    unparseable fetch, yields just the platform fields.
    """
    link = identify_link(url)
    if not link or link["platform"] != "audible":
        return link
    try:
        return parse_audible(fetch(link["platformUrl"]), link)
    except Exception:
        return link
