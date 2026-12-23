"""Parse Readwise Export API JSON into normalized Source and Highlight records."""
import base64
from dataclasses import dataclass, field
import datetime as dt
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/New_York")
DEFAULT_SKIP_TAGS = ("liked",)
_TRACKING_EXACT = {"fbclid", "gclid", "mc_cid", "mc_eid", "igsh", "si"}


@dataclass
class Source:
    id: str
    title: str
    author: str
    category: str
    source_app: str = ""
    source_url: str | None = None
    readwise_url: str | None = None
    asin: str | None = None
    tags: list[str] = field(default_factory=list)


@dataclass
class Highlight:
    id: str
    source: Source
    text: str
    note: str
    date: dt.datetime
    date_estimated: bool = False
    location: int | str | None = None
    location_type: str = ""
    url: str | None = None
    tags: list[str] = field(default_factory=list)
    imported_from: str = "readwise"


def _unwrap_redirect(url):
    """Decode ConvertKit newsletter redirect links whose last path segment is base64(url)."""
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if host.startswith("click.convertkit-mail"):
        seg = parts.path.rstrip("/").rsplit("/", 1)[-1]
        if seg:
            try:
                padded = seg + "=" * (-len(seg) % 4)
                decoded = base64.urlsafe_b64decode(padded).decode("utf-8").strip()
                if decoded.startswith(("http://", "https://")):
                    return decoded
            except Exception:
                pass
    return url


def _clean_url(value):
    url = str(value or "").strip()
    if not url.startswith(("http://", "https://")):
        return None
    url = _unwrap_redirect(url)
    parts = urlsplit(url)
    if not parts.query:
        return url
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_EXACT
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept, doseq=True), parts.fragment))


def _parse_iso(value):
    if not value:
        return None
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(TZ)


def normalise_tag(raw):
    """Turn a Readwise tag name into a clean lowercase slug-like Hugo tag."""
    if isinstance(raw, dict):
        raw = raw.get("name", "")
    text = str(raw or "").strip().lstrip("#").strip().lower()
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text


def _collect_tags(*groups, skip=()):
    skip_set = {normalise_tag(s) for s in skip}
    out, seen = [], set()
    for group in groups:
        for item in group or ():
            tag = normalise_tag(item)
            if tag and tag not in seen and tag not in skip_set:
                seen.add(tag)
                out.append(tag)
    return out


def split_authors(author_str):
    """Split a Readwise author string into a list of author names."""
    text = str(author_str or "").strip()
    if not text or text.lower() in ("unknown", "none", "n/a"):
        return []
    if ";" in text:
        parts = [p.strip() for p in text.split(";")]
    elif " and " in text:
        parts = [p.strip() for p in text.split(" and ")]
    elif " & " in text:
        parts = [p.strip() for p in text.split(" & ")]
    else:
        parts = [text]
    return [p for p in parts if p]


def parse_window(spec):
    """Parse --combine-window: '0'/'none', '<N>s', '<N>m', '<N>h', 'day', or 'all'.

    Returns ('none', 0), ('seconds', float), ('day', 0), or ('all', 0).
    """
    s = str(spec or "0").strip().lower()
    if s in ("", "0", "none", "off", "false"):
        return ("none", 0)
    if s == "day":
        return ("day", 0)
    if s == "all":
        return ("all", 0)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(s|sec|secs|m|min|mins|h|hr|hrs)?", s)
    if not m:
        raise ValueError(f"invalid combine window {spec!r} (use e.g. 0, 1m, 2m, 5m, 15m, day, all)")
    val = float(m.group(1))
    unit = m.group(2) or "m"
    mult = 1 if unit.startswith("s") else 3600 if unit.startswith("h") else 60
    return ("none", 0) if val <= 0 else ("seconds", val * mult)


def _loc_key(hl):
    try:
        return (0, int(hl.location))
    except (TypeError, ValueError):
        return (1, 0)


def combine_highlights(highlights, window_spec):
    """Group consecutive non-book highlights from the same source within window_spec.

    Returns a list of highlight lists (each element is a 1+ Highlight group).
    Book highlights are always returned as singletons.
    """
    mode, gap_sec = parse_window(window_spec)
    if mode == "none":
        return [[h] for h in highlights]

    groups = []
    by_source = {}
    for h in highlights:
        if h.source.category == "books":
            groups.append([h])
        else:
            key = (h.source.category, h.source.source_url or h.source.id)
            by_source.setdefault(key, []).append(h)

    for items in by_source.values():
        items.sort(key=lambda h: (h.date, _loc_key(h), h.id))
        if mode == "all":
            clusters = [items]
        elif mode == "day":
            by_day = {}
            for h in items:
                by_day.setdefault(h.date.date(), []).append(h)
            clusters = [by_day[d] for d in sorted(by_day)]
        else:
            clusters = []
            for h in items:
                if not clusters or (h.date - clusters[-1][-1].date).total_seconds() > gap_sec:
                    clusters.append([h])
                else:
                    clusters[-1].append(h)
        for cluster in clusters:
            # Order combined highlights in reading order when locations are available.
            if all(_loc_key(h)[0] == 0 for h in cluster):
                cluster.sort(key=lambda h: (_loc_key(h), h.date, h.id))
            groups.append(cluster)

    groups.sort(key=lambda g: (min(h.date for h in g), g[0].source.category, g[0].source.title, g[0].id))
    return groups


def parse_export(raw_sources, skip_tags=DEFAULT_SKIP_TAGS):
    """Return (highlights, stats) from Readwise Export API results.

    stats maps each category name to {'sources': int, 'highlights': int, 'skipped': int}.
    Deleted, discarded, and empty highlights are excluded from highlights and counted in 'skipped'.
    """
    highlights = []
    stats = {}
    for raw in raw_sources:
        category = str(raw.get("category") or "unknown").strip().lower()
        cat_stat = stats.setdefault(category, {"sources": 0, "highlights": 0, "skipped": 0})
        source_app = str(raw.get("source") or "").strip().lower()
        raw_book_tags = {normalise_tag(t) for t in raw.get("book_tags") or ()}
        imported_from = "instapaper" if (source_app == "instapaper" or "liked" in raw_book_tags) else "readwise"
        source = Source(
            id=str(raw.get("user_book_id") or raw.get("id") or ""),
            title=str(raw.get("title") or "").strip(),
            author=str(raw.get("author") or "").strip(),
            category=category,
            source_app=source_app,
            source_url=_clean_url(raw.get("source_url")),
            readwise_url=_clean_url(raw.get("readwise_url")),
            asin=str(raw.get("asin") or "").strip() or None,
            tags=_collect_tags(raw.get("book_tags"), skip=skip_tags),
        )
        active = 0
        for h in raw.get("highlights") or ():
            text = str(h.get("text") or "").strip()
            if h.get("is_deleted") or h.get("is_discard") or not text:
                cat_stat["skipped"] += 1
                continue
            when = _parse_iso(h.get("highlighted_at"))
            estimated = False
            if when is None:
                estimated = True
                when = (
                    _parse_iso(h.get("created_at"))
                    or _parse_iso(h.get("updated_at"))
                    or _parse_iso(raw.get("last_highlight_at"))
                    or dt.datetime(1970, 1, 1, 12, tzinfo=TZ)
                )
            hl = Highlight(
                id=str(h.get("id") or ""),
                source=source,
                text=text,
                note=str(h.get("note") or "").strip(),
                date=when,
                date_estimated=estimated,
                location=h.get("location"),
                location_type=str(h.get("location_type") or "").strip().lower(),
                url=_clean_url(h.get("url")),
                tags=_collect_tags(source.tags, h.get("tags"), skip=skip_tags),
                imported_from=imported_from,
            )
            highlights.append(hl)
            active += 1
        if active:
            cat_stat["sources"] += 1
            cat_stat["highlights"] += active
    return highlights, stats
