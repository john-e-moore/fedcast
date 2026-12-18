"""FRED API transport and observation pagination."""

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, build_opener

BASE = "https://api.stlouisfed.org/fred/"
HISTORY = {
    "observation_start": "1990-01-01",
    "realtime_start": "1776-07-04",
    "realtime_end": "9999-12-31",
    "output_type": 1,
    "units": "lin",
}


class FredError(ValueError):
    """A sanitized provider or archive validation error."""


class VintageLimit(FredError):
    """The request covers too many FRED vintage dates."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Fred:
    def __init__(self, api_key):
        self._key = api_key
        self._opener = build_opener(NoRedirect())
        self._next_request = 0.0

    def get(self, endpoint, params):
        query = urlencode(dict(params, api_key=self._key, file_type="json"))
        failure = ""
        vintage_limit = False
        for attempt in range(5):
            time.sleep(max(0, self._next_request - time.monotonic()))
            self._next_request = time.monotonic() + 0.65
            retry_after = ""
            try:
                with self._opener.open(
                    BASE + endpoint + "?" + query, timeout=60
                ) as response:
                    body = response.read()
                payload = json.loads(body)
                if not isinstance(payload, dict) or "error_code" in payload:
                    raise FredError(f"FRED {endpoint} returned an error payload")
                return payload, body
            except HTTPError as exc:
                failure = f"HTTP {exc.code}"
                retry_after = exc.headers.get("Retry-After", "")
                vintage_limit = exc.code == 400 and (
                    b"maximum number of vintage dates" in exc.read(4096)
                )
                exc.close()
                if vintage_limit:
                    break
                if exc.code not in (429, 500, 502, 503, 504):
                    break
            except (URLError, OSError):
                failure = "network or timeout error"
            except ValueError as exc:
                if isinstance(exc, FredError):
                    raise
                failure = "invalid JSON response"
                break
            if attempt < 4:
                delay = (
                    int(retry_after)
                    if retry_after.isascii() and retry_after.isdigit()
                    else 0
                )
                time.sleep(min(60, max(delay, 2**attempt)))
        if vintage_limit:
            raise VintageLimit("FRED vintage date limit exceeded")
        raise FredError(f"FRED {endpoint} failed ({failure})")

    def observations(self, series_id, params, limit=100000):
        offset = 0
        expected_count = None
        while True:
            page, body = self.get(
                "series/observations",
                dict(
                    params,
                    series_id=series_id,
                    limit=limit,
                    offset=offset,
                    sort_order="asc",
                ),
            )
            expected_count, offset = check_page(page, expected_count, offset, limit)
            yield page, body
            if offset == expected_count:
                break

    def history(self, series_id, params=HISTORY):
        pages = self.observations(series_id, params)
        try:
            first, body = next(pages)
        except VintageLimit:
            dates = self.vintage_dates(series_id, params)
            if len(dates) <= 1500:
                raise
            boundaries = [
                params["realtime_start"],
                *dates[1499::1499],
                params["realtime_end"],
            ]
            # Share a vintage at each boundary so clipped fragments can be
            # joined by overlap without merging adjacent same-valued revisions.
            for start, end in zip(boundaries, boundaries[1:]):
                window = dict(params, realtime_start=start, realtime_end=end)
                for page, body in self.observations(series_id, window):
                    yield window, page, body
        else:
            yield params, first, body
            for page, body in pages:
                yield params, page, body

    def latest_vintage(self, series_id):
        # FRED can return HTTP 500 for a range containing no releases.
        page, _ = self.get(
            "series/vintagedates",
            {
                "series_id": series_id,
                "limit": 1,
                "sort_order": "desc",
            },
        )
        check_page(page, None, 0, 1, field="vintage_dates")
        if not page["vintage_dates"]:
            raise FredError(f"{series_id}: no vintage history")
        return page["vintage_dates"][0]

    def vintage_dates(self, series_id, params):
        dates = []
        count = None
        limit = 1000
        while count is None or len(dates) < count:
            page, _ = self.get(
                "series/vintagedates",
                {
                    "series_id": series_id,
                    "realtime_start": params["realtime_start"],
                    "realtime_end": params["realtime_end"],
                    "limit": limit,
                    "offset": len(dates),
                },
            )
            count, _ = check_page(page, count, len(dates), limit, field="vintage_dates")
            dates.extend(page["vintage_dates"])
        if sorted(set(dates)) != dates:
            raise FredError("FRED returned unordered or duplicate vintage dates")
        return dates


def check_page(page, expected_count, offset, limit, field="observations"):
    count, rows = page.get("count"), page.get(field)
    if (
        type(count) is not int
        or count < 0
        or (expected_count is not None and count != expected_count)
        or page.get("offset") != offset
        or not isinstance(rows, list)
        or len(rows) != min(limit, count - offset)
    ):
        raise FredError(f"Incomplete or inconsistent {field} at offset {offset}")
    return count, offset + len(rows)
