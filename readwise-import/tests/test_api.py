import json
import urllib.error
from email.message import Message

import pytest

from readwise_import import api


def test_fetch_export_paginates():
    calls = []

    def fake_fetch(url, token):
        calls.append((url, token))
        if "pageCursor=abc" in url:
            return {"count": 1, "nextPageCursor": None, "results": [{"id": 2}]}
        return {"count": 1, "nextPageCursor": "abc", "results": [{"id": 1}]}

    results = api.fetch_export("secret", fetch_fn=fake_fetch)
    assert results == [{"id": 1}, {"id": 2}]
    assert calls == [
        ("https://readwise.io/api/v2/export/", "secret"),
        ("https://readwise.io/api/v2/export/?pageCursor=abc", "secret"),
    ]


def test_load_export_caches_and_reuses(tmp_path):
    cache = tmp_path / "export.json"
    calls = []

    def fake_fetch(url, token):
        calls.append(url)
        return {"nextPageCursor": None, "results": [{"id": 10}]}

    res1, origin1 = api.load_export(cache_path=cache, token="tok", fetch_fn=fake_fetch)
    assert res1 == [{"id": 10}]
    assert origin1 == "api"
    assert len(calls) == 1

    # Second call uses cache without needing a token or making network calls.
    res2, origin2 = api.load_export(cache_path=cache, token=None, fetch_fn=fake_fetch)
    assert res2 == [{"id": 10}]
    assert origin2 == "cache"
    assert len(calls) == 1

    # --refresh fetches again.
    res3, origin3 = api.load_export(cache_path=cache, token="tok", refresh=True, fetch_fn=fake_fetch)
    assert res3 == [{"id": 10}]
    assert origin3 == "api"
    assert len(calls) == 2


def test_load_export_from_input_accepts_list_or_dict(tmp_path):
    p1 = tmp_path / "list.json"
    p1.write_text(json.dumps([{"id": 1}]), encoding="utf-8")
    assert api.load_export(input_path=p1) == ([{"id": 1}], "input")

    p2 = tmp_path / "dict.json"
    p2.write_text(json.dumps({"results": [{"id": 2}]}), encoding="utf-8")
    assert api.load_export(input_path=p2) == ([{"id": 2}], "input")


def test_load_export_missing_token_raises(tmp_path):
    with pytest.raises(RuntimeError, match="READWISE_TOKEN"):
        api.load_export(cache_path=tmp_path / "missing.json", token=None)


def test_http_get_retries_on_429(monkeypatch):
    sleeps = []
    attempts = {"n": 0}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"results": []}'

    def fake_urlopen(req, timeout=30):
        attempts["n"] += 1
        if attempts["n"] == 1:
            hdrs = Message()
            hdrs["Retry-After"] = "7"
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", hdrs, None)
        return FakeResp()

    monkeypatch.setattr(api.urllib.request, "urlopen", fake_urlopen)
    data = api._http_get("https://readwise.io/api/v2/export/", "tok", sleep_fn=sleeps.append)
    assert data == {"results": []}
    assert sleeps == [7]
