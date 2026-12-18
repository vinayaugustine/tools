"""Book keys and slugs, ported from the Indiekit book plugin (lib/books.js).

scan_site reads the book posts already in the blog so an imported book reuses
the slug of a book posted there, and never takes a taken one.
"""
import re
import unicodedata
from pathlib import Path


def _strip(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _normalise(text):
    return re.sub(r"[^\w]+", " ", _strip(text)).strip()


def slugify(text):
    return re.sub(r"[^\w]+", "-", _strip(text)).strip("-")


_VOLUME = re.compile(r"\b(vol|volume|book|part|deluxe)\b", re.I)


def slug_base(name):
    """slugify(name), shortened: drop a parenthetical, a subtitle after a colon and a trailing
    "Movie Tie-in Edition". A colon is left alone when the rest names a volume ("Saga: Volume
    Three") or the cut would leave a stub of under 4 characters ("Y: The Last Man")."""
    name = str(name or "")
    name = re.sub(r"\s*\(.*$", "", name)
    if ":" in name:
        head, rest = name.split(":", 1)
        if len(slugify(head)) >= 4 and not _VOLUME.search(rest):
            name = head
    name = re.sub(r"[\s,-]*movie tie-in edition$", "", name, flags=re.I)
    return slugify(name)


def _first_author(read_of):
    a = read_of.get("author")
    a = a[0] if isinstance(a, list) and a else a
    return a if isinstance(a, str) else ""


def book_key(read_of):
    work = read_of.get("olidWork") or read_of.get("olid-work")
    if work:
        return f"olid:{work}"
    return f"name:{_normalise(read_of.get('name'))}|{_normalise(_first_author(read_of))}"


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
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'" else v


def read_front_matter(path):
    """A flat reading of a post's front matter: top-level scalars, plus readOf as a dict."""
    text = Path(path).read_text(encoding="utf-8")
    m = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return {}
    fm, nested, sub = {}, None, "author"
    for line in m.group(1).splitlines():
        if line.startswith("  - ") and nested:
            fm[nested].setdefault("author", []).append(_unquote(line[4:]))
        elif line.startswith("    - ") and nested:
            # a list item belongs to the readOf key that opened it (author, narrator, ...)
            items = fm[nested].setdefault(sub, [])
            if isinstance(items, list):
                items.append(_unquote(line[6:]))
        elif line.startswith("  ") and nested and ":" in line:
            k, v = line.strip().split(":", 1)
            if v.strip():
                fm[nested][k] = _unquote(v)
            else:
                fm[nested].setdefault(k, [])
                sub = k
        elif ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            if v.strip():
                fm[k], nested = _unquote(v), None
            else:
                nested = k
                fm[k] = {}
    return fm


def read_posts(blog_root):
    """Yield (path, front matter) for every book post under content/posts."""
    for path in sorted(Path(blog_root, "content", "posts").rglob("*.md")):
        fm = read_front_matter(path)
        if isinstance(fm.get("readOf"), dict) and fm.get("books"):
            yield path, fm


def scan_site(blog_root):
    existing, taken = {}, set()
    for _, fm in read_posts(blog_root):
        existing[book_key(fm["readOf"])] = fm["books"]
        taken.add(fm["books"])
    return existing, taken
