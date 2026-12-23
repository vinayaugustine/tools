"""Fetch and cache highlights from the Readwise Export API (v2/export)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

EXPORT_URL = "https://readwise.io/api/v2/export/"
DEFAULT_CACHE = Path.home() / ".cache" / "readwise-import" / "export.json"


def _http_get(url, token, sleep_fn=time.sleep):
    """Fetch JSON from Readwise; retry once on 429 or transient errors."""
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Token {token}",
            "User-Agent": "tools/readwise-import (generic)",
        },
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                retry_after = e.headers.get("Retry-After") if e.headers else None
                wait = int(retry_after) if retry_after and retry_after.isdigit() else 60
                sleep_fn(wait)
                continue
            if e.code >= 500 and attempt < 2:
                sleep_fn(2)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt < 2:
                sleep_fn(2)
                continue
            raise


def fetch_export(token, fetch_fn=_http_get, updated_after=None):
    """Paginate through /api/v2/export/ and return the combined results list."""
    results = []
    cursor = None
    while True:
        params = {}
        if cursor:
            params["pageCursor"] = cursor
        if updated_after:
            params["updatedAfter"] = updated_after
        url = EXPORT_URL + (f"?{urllib.parse.urlencode(params)}" if params else "")
        page = fetch_fn(url, token)
        results.extend(page.get("results") or [])
        cursor = page.get("nextPageCursor")
        if not cursor:
            break
    return results


def _unwrap(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("results"), list):
        return data["results"]
    raise ValueError("Readwise export JSON must be a list or an object with a 'results' list")


def load_export(input_path=None, cache_path=DEFAULT_CACHE, token=None, refresh=False, fetch_fn=_http_get):
    """Load Readwise export results from --input, local cache, or the API.

    Returns (results, origin) where origin is 'input', 'cache', or 'api'.
    """
    if input_path is not None:
        return _unwrap(json.loads(Path(input_path).read_text(encoding="utf-8"))), "input"
    cache_path = Path(cache_path)
    if cache_path.exists() and not refresh:
        return _unwrap(json.loads(cache_path.read_text(encoding="utf-8"))), "cache"
    if not token:
        raise RuntimeError(
            "Readwise API token required (set READWISE_TOKEN, pass --token, or use --input FILE)"
        )
    results = fetch_export(token, fetch_fn=fetch_fn)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps({"results": results}, indent=1, ensure_ascii=False), encoding="utf-8")
    return results, "api"
