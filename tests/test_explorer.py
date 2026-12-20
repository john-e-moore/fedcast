from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_archive import PAYROLLS, ROWS, FixtureFred, observation

from fedcast.archive import capture
from fedcast.fred import FredError
from fedcast.research import failures, health, revisions, series_view

FEB = date(2024, 2, 29)
MAR = date(2024, 3, 1)


def test_future_revision_does_not_change_history(tmp_path):
    before = capture(
        tmp_path,
        FixtureFred([observation("2024-02-01", "9999-12-31", "100")]),
        [PAYROLLS],
    )
    after = capture(tmp_path, FixtureFred(), [PAYROLLS])

    def view(snapshot):
        return series_view(
            tmp_path, snapshot["series"]["PAYEMS"], FEB, date.min, "Level"
        )

    assert view(before) == view(after)
    state = after["series"]["PAYEMS"]
    assert not series_view(tmp_path, state, date(2024, 1, 31), date.min, "Level")
    missing, jan = revisions(tmp_path, state, FEB, date.min)
    assert missing["Then"] is None
    assert (jan["Earliest"], jan["Then"], jan["Latest"], jan["Revision"]) == (
        100,
        100,
        102,
        2,
    )


def test_transforms_respect_missing_periods_and_base(tmp_path):
    rows = ROWS + [
        observation("2024-04-01", "9999-12-31", "0", "2024-03-01"),
        observation("2024-05-01", "9999-12-31", "12", "2024-04-01"),
        observation("2024-06-01", "9999-12-31", "18", "2024-05-01"),
        observation("2024-08-01", "9999-12-31", "24", "2024-07-01"),
    ]
    state = capture(tmp_path, FixtureFred(rows), [PAYROLLS])["series"]["PAYEMS"]

    def values(mode, start=MAR):
        return [r["Chart"] for r in series_view(tmp_path, state, date.max, start, mode)]

    assert values("Change") == [None, 12, 6, None]
    assert values("Growth (%)") == [None, None, 50, None]
    assert values("Index (100)") == [None] * 4
    assert values("Index (100)", date(2024, 4, 1)) == [100, 150, 200]


def test_read_only_session_after_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("FEDCAST_DATA_DIR", str(tmp_path))
    snapshot = capture(tmp_path, FixtureFred(), [PAYROLLS])
    with pytest.raises(FredError):
        capture(tmp_path, FixtureFred(partial=True), [PAYROLLS])
    assert set(failures(tmp_path)[0]) == {"failed_at", "run_id"}
    assert health(tmp_path, snapshot, date(2025, 1, 1))[0]["Status"] == "Stale"
    app = AppTest.from_file(
        str(Path("src/fedcast/explorer.py").resolve()), default_timeout=30
    ).run()
    app.date_input[1].set_value(date(2024, 1, 1))
    app.date_input[0].set_value(FEB).run()
    assert not app.exception and not app.error
    assert app.dataframe[0].value.Value.tolist() == [100]
    assert app.metric[0].label == "Nonfarm payrolls (PAYEMS)"
    assert app.multiselect[0].value == ["PAYEMS"]
    capture(tmp_path, FixtureFred(), [PAYROLLS])
    next(b for b in app.button if b.label == "Next").click().run()
    assert app.date_input[0].value == MAR
    assert app.dataframe[0].value.Value.iloc[-1] == 102
    app.sidebar.radio[0].set_value("Data health").run()
    assert app.code[0].value == snapshot["run_id"]
    assert app.dataframe[0].value.Series.tolist() == ["Nonfarm payrolls (PAYEMS)"]
    assert failures(tmp_path)[0]["run_id"] in app.warning[0].value
    app.button[0].click().run()
    assert app.code[0].value != snapshot["run_id"]


def test_missing_publication_and_corrupted_input(tmp_path, monkeypatch):
    monkeypatch.setenv("FEDCAST_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(
        str(Path("src/fedcast/explorer.py").resolve()), default_timeout=30
    ).run()
    assert "No local publication" in app.info[0].value
    snapshot = capture(tmp_path, FixtureFred(), [PAYROLLS])
    app.button[0].click().run()
    assert not app.error
    (tmp_path / snapshot["series"]["PAYEMS"]["parquet"]).write_bytes(b"invalid")
    app.run()
    assert app.error and not app.dataframe
