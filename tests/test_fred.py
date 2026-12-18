import json
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest

from fedcast.fred import Fred, FredError

KEY = "example-key"


def test_pages(monkeypatch):
    client = Fred(KEY)
    offsets = []

    def get(endpoint, params):
        offset = params["offset"]
        offsets.append(offset)
        return {
            "count": 3,
            "offset": offset,
            "observations": [None] * min(2, 3 - offset),
        }, b""

    monkeypatch.setattr(client, "get", get)
    assert len(list(client.observations("PAYEMS", {}, limit=2))) == 2
    assert offsets == [0, 2]


def test_short_page_rejected(monkeypatch):
    client = Fred(KEY)
    monkeypatch.setattr(
        client,
        "get",
        lambda *_: ({"count": 3, "offset": 0, "observations": [None]}, b""),
    )
    with pytest.raises(FredError, match="offset 0"):
        list(client.observations("PAYEMS", {}, limit=2))


def test_retries_and_status_redaction(monkeypatch):
    client = Fred(KEY)
    calls = []
    waits = []

    def open_url(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise HTTPError(url, 429, KEY, {"Retry-After": "3"}, None)
        if len(calls) == 2:
            raise URLError(url)
        return BytesIO(b'{"ok":true}')

    monkeypatch.setattr(client._opener, "open", open_url)
    monkeypatch.setattr("fedcast.fred.time.sleep", waits.append)
    payload, body = client.get("series", {})
    assert payload == json.loads(body)
    assert len(calls) == 3
    assert 3 in waits
    assert parse_qs(urlsplit(calls[0]).query)["api_key"] == [KEY]

    def unauthorized(url, timeout):
        raise HTTPError(url, 401, KEY, {}, None)

    monkeypatch.setattr(client._opener, "open", unauthorized)
    with pytest.raises(FredError, match="HTTP 401") as err:
        client.get("series", {})
    assert KEY not in str(err.value)
    assert err.value.__context__ is None


def test_history_splits_only_vintage_limit(monkeypatch):
    from fedcast.fred import HISTORY, VintageLimit

    client = Fred(KEY)

    def observations(series_id, params):
        if params == HISTORY:
            raise VintageLimit("too many vintages")
        yield {"params": params}, b""

    monkeypatch.setattr(client, "observations", observations)
    from datetime import date, timedelta

    dates = [(date(2010, 1, 1) + timedelta(days=i)).isoformat() for i in range(1501)]
    monkeypatch.setattr(client, "vintage_dates", lambda *_: dates)
    left, right = (params for params, _, _ in client.history("DFF"))
    assert left["realtime_start"] == HISTORY["realtime_start"]
    assert right["realtime_end"] == HISTORY["realtime_end"]
    assert left["realtime_end"] == right["realtime_start"]


def test_latest_vintage_uses_descending_order_without_empty_range(monkeypatch):
    client = Fred(KEY)

    def get(endpoint, params):
        assert endpoint == "series/vintagedates"
        assert params == {"series_id": "PAYEMS", "sort_order": "desc", "limit": 1}
        return {"count": 2, "offset": 0, "vintage_dates": ["2024-03-02"]}, b""

    monkeypatch.setattr(client, "get", get)
    assert client.latest_vintage("PAYEMS") == "2024-03-02"
