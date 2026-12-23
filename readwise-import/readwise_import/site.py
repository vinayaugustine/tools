"""Scan an existing blog checkout for imported keys, books, authors and series.

Matches Readwise books against books already on the site (both .md and .html
posts) so quotes attach to the right /books/<slug>/ page and keep the book's
existing readOf metadata, authors and series.
"""
from dataclasses import dataclass, field
import json
import re
import unicodedata
from pathlib import Path

WORK_FIELDS = ("type", "name", "author", "display", "photo", "url", "isbn", "olidEdition", "olidWork")


def _strip(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def normalise(text):
    return re.sub(r"[^\w]+", " ", _strip(text)).strip()


def slugify(text):
    return re.sub(r"[^\w]+", "-", _strip(text)).strip("-")


_VOLUME = re.compile(r"\b(vol|volume|book|part|deluxe)\b", re.I)


def slug_base(name):
    """Shortened title slug, ported from the Indiekit book plugin and book-import."""
    name = str(name or "")
    name = re.sub(r"\s*\(.*$", "", name)
    if ":" in name:
        head, rest = name.split(":", 1)
        if len(slugify(head)) >= 4 and not _VOLUME.search(rest):
            name = head
    name = re.sub(r"[\s,-]*movie tie-in edition$", "", name, flags=re.I)
    return slugify(name)


def normalise_isbn(text):
    cleaned = re.sub(r"[\s-]", "", text or "").upper()
    return cleaned if re.fullmatch(r"\d{9}[\dX]|\d{13}", cleaned) else None


def _first_author(read_of):
    a = read_of.get("author")
    a = a[0] if isinstance(a, list) and a else a
    return a if isinstance(a, str) else ""


def _surname(author):
    parts = normalise(author).split()
    return parts[-1] if parts else ""


def book_key(read_of):
    work = read_of.get("olidWork") or read_of.get("olid-work")
    if work:
        return f"olid:{work}"
    return f"name:{normalise(read_of.get('name'))}|{normalise(_first_author(read_of))}"


class SlugBook:
    def __init__(self, existing, taken):
        self.existing = dict(existing)
        self.taken = set(taken)

    def slug_for(self, read_of):
        key = book_key(read_of)
        if key in self.existing:
            return self.existing[key]
        title = slug_base(read_of.get("name"))
        parts = _first_author(read_of).split()
        surname = slugify(parts[-1]) if parts else ""
        if not re.fullmatch(r"\d+", title) and title not in self.taken:
            slug = title
        elif surname and f"{title}-{surname}" not in self.taken:
            slug = f"{title}-{surname}"
        else:
            base = f"{title}-{surname}" if surname else title
            n = 2
            while f"{base}-{n}" in self.taken:
                n += 1
            slug = f"{base}-{n}"
        self.existing[key] = slug
        self.taken.add(slug)
        return slug


def _unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v[1:-1]
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        return v[1:-1]
    return v


def _parse_flow_list(v):
    inner = v.strip()[1:-1].strip()
    if not inner:
        return []
    try:
        parsed = json.loads(v)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except json.JSONDecodeError:
        pass
    return [_unquote(part) for part in inner.split(",") if part.strip()]


def read_front_matter(path):
    """Read top-level scalars/lists and the nested readOf mapping from a post."""
    text = Path(path).read_text(encoding="utf-8")
    m = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return {}
    fm = {}
    nested_key = None
    sub_key = None
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("    - ") and nested_key and isinstance(fm.get(nested_key), dict) and sub_key:
            items = fm[nested_key].setdefault(sub_key, [])
            if isinstance(items, list):
                items.append(_unquote(line[6:]))
        elif line.startswith("  - ") and nested_key:
            if isinstance(fm.get(nested_key), dict) and not fm[nested_key]:
                fm[nested_key] = []
            if isinstance(fm.get(nested_key), list):
                fm[nested_key].append(_unquote(line[4:]))
            elif isinstance(fm.get(nested_key), dict) and sub_key:
                items = fm[nested_key].setdefault(sub_key, [])
                if isinstance(items, list):
                    items.append(_unquote(line[4:]))
        elif line.startswith("  ") and nested_key and ":" in line:
            if not isinstance(fm.get(nested_key), dict):
                fm[nested_key] = {}
            k, v = line.strip().split(":", 1)
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                fm[nested_key][k] = _parse_flow_list(v)
                sub_key = None
            elif v:
                fm[nested_key][k] = _unquote(v)
                sub_key = None
            else:
                fm[nested_key].setdefault(k, [])
                sub_key = k
        elif ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                fm[k] = _parse_flow_list(v)
                nested_key, sub_key = None, None
            elif v:
                fm[k] = _unquote(v)
                nested_key, sub_key = None, None
            else:
                nested_key, sub_key = k, None
                fm[k] = {}
    return fm


def work_read_of(read_of):
    """Copy work-level cite fields, leaving out edition-specific audio/platform fields."""
    out = {"type": "cite"}
    for key in WORK_FIELDS:
        if key == "type":
            continue
        val = read_of.get(key)
        if val:
            out[key] = list(val) if isinstance(val, list) else val
    return out


def _as_list(val):
    if isinstance(val, list):
        return [str(x) for x in val if x]
    if isinstance(val, str) and val:
        return [val]
    return []


@dataclass
class BookRecord:
    slug: str
    read_of: dict
    authors: list[str] = field(default_factory=list)
    series: list[str] = field(default_factory=list)
    series_numbers: list[str] = field(default_factory=list)
    date: str = ""


class SiteIndex:
    def __init__(self, records, imported_keys):
        self.records = dict(records)  # slug -> BookRecord
        self.imported_keys = set(imported_keys)
        self.existing_slugs = {}
        self.taken_slugs = set()
        self.by_olid = {}
        self.by_isbn = {}
        self.by_title_author = {}
        self.by_short_surname = {}
        self.by_title = {}
        self.by_short = {}
        for slug, rec in self.records.items():
            self.taken_slugs.add(slug)
            self.existing_slugs[book_key(rec.read_of)] = slug
            olid = rec.read_of.get("olidWork")
            if olid:
                self.by_olid[olid] = rec
            isbn = normalise_isbn(rec.read_of.get("isbn"))
            if isbn:
                self.by_isbn[isbn] = rec
            title_norm = normalise(rec.read_of.get("name"))
            short = slug_base(rec.read_of.get("name"))
            authors = rec.authors or _as_list(rec.read_of.get("author"))
            for a in authors or [""]:
                self.by_title_author[(title_norm, normalise(a))] = rec
                if short and _surname(a):
                    self.by_short_surname[(short, _surname(a))] = rec
            if title_norm:
                self.by_title.setdefault(title_norm, []).append(rec)
            if short:
                self.by_short.setdefault(short, []).append(rec)

    def match_book(self, title, authors, isbn=None):
        """Find a matching existing BookRecord, or None."""
        isbn = normalise_isbn(isbn)
        if isbn and isbn in self.by_isbn:
            return self.by_isbn[isbn]
        title_norm = normalise(title)
        short = slug_base(title)
        for a in authors or [""]:
            hit = self.by_title_author.get((title_norm, normalise(a)))
            if hit:
                return hit
        for a in authors or [""]:
            if short and _surname(a):
                hit = self.by_short_surname.get((short, _surname(a)))
                if hit:
                    return hit
        # Unique exact title match when Readwise author formatting differs (or is missing).
        candidates = self.by_title.get(title_norm) or self.by_short.get(short) or []
        if len(candidates) == 1:
            return candidates[0]
        return None


def scan_site(blog_root):
    """Scan content/posts/**/*.{md,html} and return a SiteIndex."""
    posts_dir = Path(blog_root) / "content" / "posts"
    imported_keys = set()
    records = {}
    if not posts_dir.exists():
        return SiteIndex(records, imported_keys)
    paths = sorted(list(posts_dir.rglob("*.md")) + list(posts_dir.rglob("*.html")))
    for path in paths:
        fm = read_front_matter(path)
        if fm.get("importedKey"):
            raw_key = str(fm["importedKey"])
            imported_keys.add(raw_key)
            if raw_key.startswith("readwise:"):
                for hid in raw_key.split(":", 1)[1].split(","):
                    if hid.strip():
                        imported_keys.add(f"readwise:{hid.strip()}")
        read_of = fm.get("readOf")
        slug_val = fm.get("books")
        if isinstance(slug_val, list):
            slug_val = slug_val[0] if slug_val else None
        if not (isinstance(read_of, dict) and slug_val):
            continue
        slug = str(slug_val)
        date = str(fm.get("date") or "")
        authors = _as_list(fm.get("authors"))
        series = _as_list(fm.get("series"))
        series_numbers = _as_list(fm.get("seriesNumbers"))
        clean_ro = work_read_of(read_of)
        prev = records.get(slug)
        if prev is None or date >= prev.date:
            # Prefer newer readOf, but preserve authors/series/display/photo/olidWork if absent on newer post.
            if prev is not None:
                for k in ("display", "photo", "url", "isbn", "olidEdition", "olidWork"):
                    if k not in clean_ro and k in prev.read_of:
                        clean_ro[k] = prev.read_of[k]
                authors = authors or prev.authors
                series = series or prev.series
                series_numbers = series_numbers or prev.series_numbers
            records[slug] = BookRecord(
                slug=slug,
                read_of=clean_ro,
                authors=authors,
                series=series,
                series_numbers=series_numbers,
                date=date,
            )
        else:
            # Older post might still supply authors/series/olidWork missing on the newer one.
            for k in ("display", "photo", "url", "isbn", "olidEdition", "olidWork"):
                if k not in prev.read_of and k in clean_ro:
                    prev.read_of[k] = clean_ro[k]
            if not prev.authors and authors:
                prev.authors = authors
            if not prev.series and series:
                prev.series = series
                prev.series_numbers = series_numbers
    return SiteIndex(records, imported_keys)
