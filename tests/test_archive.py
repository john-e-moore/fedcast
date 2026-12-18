import json
from datetime import date
from pathlib import Path

import pytest

from fedcast.archive import capture, manifest, registry, replay, verify
from fedcast.cli import get_client
from fedcast.fred import HISTORY, FredError

PAYROLLS = registry(Path("config/series.yaml"))["PAYEMS"]


def observation(start, end, value, day="2024-01-01"):
    return dict(date=day, realtime_start=start, realtime_end=end, value=value)


ROWS = [
    observation("2024-02-01", "2024-02-29", "100"),
    observation("2024-03-01", "9999-12-31", "102"),
    observation("2024-03-01", "9999-12-31", ".", day="2024-02-01"),
]


class FixtureFred:
    def __init__(self, rows=ROWS, partial=False):
        self.rows = rows
        self.partial = partial

    def get(self, endpoint, params):
        payload = {"seriess": [PAYROLLS]}
        return payload, json.dumps(payload).encode()

    def history(self, series_id):
        for page, body in self.observations(series_id, HISTORY):
            yield HISTORY, page, body

    def observations(self, series_id, params):
        for offset in range(0, max(1, len(self.rows)), 2):
            if self.partial and offset > 0:
                raise FredError("Interrupted page")
            page = {
                "offset": offset,
                "limit": 2,
                "count": len(self.rows),
                "observations": self.rows[offset : offset + 2],
            }
            yield page, json.dumps(page).encode()


def test_rebuild_and_replay_inclusive_boundaries(tmp_path):
    first = capture(tmp_path, FixtureFred(), [PAYROLLS])["series"]["PAYEMS"]
    assert len(first["pages"]) == 2
    assert verify(tmp_path, first)["null_rows"] == 1
    assert replay(tmp_path, first, date(2024, 1, 31)) == []
    assert replay(tmp_path, first, date(2024, 2, 29)) == [(date(2024, 1, 1), 100)]
    expected = [(date(2024, 1, 1), 102), (date(2024, 2, 1), None)]
    assert replay(tmp_path, first, date(2024, 3, 1)) == expected
    assert replay(tmp_path, first, date.max) == expected
    second = capture(tmp_path, FixtureFred(), [PAYROLLS])["series"]["PAYEMS"]
    assert first["run_id"] != second["run_id"]
    assert replay(tmp_path, second, date.max) == expected
    assert verify(tmp_path, first) == verify(tmp_path, second)


def test_failed_rerun_does_not_publish(tmp_path):
    successful = capture(tmp_path, FixtureFred(), [PAYROLLS])
    with pytest.raises(FredError, match="Interrupted page"):
        capture(tmp_path, FixtureFred(partial=True), [PAYROLLS])
    assert manifest(tmp_path) == successful
    assert (
        len(list(tmp_path.glob("raw/fred/PAYEMS/*/*/observations-00000.json.gz"))) == 2
    )


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "empty vintage history"),
        ([ROWS[0], ROWS[0]], "Duplicate"),
        ([ROWS[0], observation("2024-02-29", "9999-12-31", "102")], "Overlapping"),
        ([observation("2024-03-01", "2024-02-01", "1")], "invalid observation"),
        ([observation("2024-03-01", "9999-12-31", "NaN")], "invalid observation"),
    ],
)
def test_invalid_archive_remains_unpublished(tmp_path, rows, message):
    with pytest.raises(FredError, match=message):
        capture(tmp_path, FixtureFred(rows), [PAYROLLS])
    assert manifest(tmp_path)["series"] == {}


def test_tampered_page(tmp_path):
    import gzip

    state = capture(tmp_path, FixtureFred(), [PAYROLLS])["series"]["PAYEMS"]
    (tmp_path / state["pages"][0]["path"]).write_bytes(gzip.compress(b"{}"))
    with pytest.raises(FredError, match="checksum"):
        verify(tmp_path, state)


def test_environment_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("FRED_API_KEY=fixture-file\n")
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    assert get_client()._key == "fixture-file"
    monkeypatch.setenv("FRED_API_KEY", "fixture-environment")
    assert get_client()._key == "fixture-environment"


def test_split_windows_preserve_boundaries(tmp_path):
    seam = "2024-02-29"

    class SplitFred(FixtureFred):
        def history(self, series_id):
            left = [ROWS[0]]
            right = [
                observation(seam, seam, "100"),
                observation("2024-03-01", "9999-12-31", "100"),
            ]
            for params, rows in (
                (dict(HISTORY, realtime_end=seam), left),
                (dict(HISTORY, realtime_start=seam), right),
            ):
                for page, body in FixtureFred(rows).observations(series_id, params):
                    yield params, page, body

    state = capture(tmp_path, SplitFred(), [PAYROLLS])["series"]["PAYEMS"]
    # Two distinct versions with the same value survive, while the duplicated
    # boundary day of the first version appears exactly once.
    assert verify(tmp_path, state)["rows"] == 2
    assert replay(tmp_path, state, date(2024, 2, 29)) == [(date(2024, 1, 1), 100)]
    assert replay(tmp_path, state, date(2024, 3, 1)) == [(date(2024, 1, 1), 100)]
