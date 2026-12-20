from datetime import date, datetime, timedelta, timezone

import pytest
from bs4 import BeautifulSoup

from fedcast import fomc as f

DAY = date(2024, 6, 12)
UTC = timezone.utc


def test_schedule_revision_cancellation_and_rollover():
    earlier = DAY - timedelta(days=1)
    versions = [
        dict(
            year=2024,
            issued=date(2023, 1, 1),
            dates=[earlier, DAY + timedelta(days=20)],
            source="first",
        ),
        dict(
            year=2024,
            issued=date(2024, 1, 1),
            dates=[DAY, DAY + timedelta(days=20)],
            source="replacement",
        ),
        dict(
            year=2024, issued=earlier, remove=DAY + timedelta(days=20), source="cancel"
        ),
    ]
    assert not f.schedule_at(versions, date(2022, 12, 31))
    assert next(iter(f.schedule_at(versions, date(2023, 12, 31)))) == earlier
    assert f.schedule_at(versions, earlier) == {DAY: "replacement"}
    assert not f.schedule_at(versions, DAY)
    assert f.span(2020, "Apr/May 30-1*") == f.span(2020, "April 30-May 1 Meeting")


def test_surprise_and_delayed_minutes():
    row = dict(
        statement_date=DAY,
        statement_at=f.instant(DAY, "2:00 p.m. EDT"),
        minutes_date=DAY + timedelta(days=21),
        minutes_at=None,
    )
    before = datetime(2024, 6, 12, 17, 59, tzinfo=UTC)
    assert not f.visible(row, "statement", before)
    assert f.visible(row, "statement", before + timedelta(minutes=1))
    assert not f.visible(row, "minutes", DAY)
    assert not f.visible(row, "minutes", datetime(2024, 7, 4, 2, tzinfo=UTC))
    assert f.visible(row, "minutes", datetime(2024, 7, 4, 4, tzinfo=UTC))
    assert not f.visible({}, "minutes", DAY)
    assert f.instant(date(2024, 1, 1), "2:00 pm").hour == 19
    assert f.instant(DAY, "For immediate release") is None


def test_emergency_announcement_and_effective_date():
    prev = DAY - timedelta(days=60)
    future = DAY + timedelta(days=1)
    rates = {prev: (2, 2.25, "old"), future: (1, 1.25, "new")}
    row = dict(
        end=DAY - timedelta(days=1),
        statement_date=DAY,
        effective_date=None,
        status="Unscheduled",
    )
    result = f.decisions([row], rates)
    assert row["decision"] == "Cut" and row["effective_date"] == future
    assert row["old_low"] == 2 and row["new_high"] == 1.25
    assert result[0]["status"] == "Target change only"
    assert not f.schedule_at([], prev)
    cancelled = dict(
        end=DAY, statement_date=None, effective_date=None, status="Cancelled"
    )
    f.decisions([cancelled], rates)
    assert "decision" not in cancelled


def test_documents_and_dates():
    block = BeautifulSoup(
        '<a href="/monetarypolicy/files/fomcminutes20240612.pdf">PDF</a><a href="/monetarypolicy/fomcminutes20240612.htm">HTML</a><a href="/note.htm">Statement</a>',
        "html.parser",
    )
    links = f.documents(block)
    assert links["minutes"].endswith(".htm")
    assert links["statement"] == f.BASE + "/note.htm"
    assert f.release_info(
        "Minutes: PDF | HTML (Released July 03, 2024)", "minutes"
    ) == (date(2024, 7, 3), None)


def test_retry_offline_and_corruption(tmp_path, monkeypatch):
    calls = []

    class Response:
        status_code = 200
        content = b"<html>fixture</html>"

        def raise_for_status(self):
            pass

    def request(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise f.requests.Timeout()
        return Response()

    monkeypatch.setattr(f.requests, "get", request)
    monkeypatch.setattr(f.time, "sleep", lambda _: None)
    s = f.Sources(tmp_path)
    assert s.get(f.CAL) == s.get(f.CAL) == Response.content
    assert len(calls) == 2
    offline = f.Sources(tmp_path, True)
    with pytest.raises(ValueError, match="Missing source"):
        offline.get(f.RATES[0])
    (tmp_path / s.records[f.CAL]["path"]).write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Checksum"):
        offline.get(f.CAL)
    assert len(calls) == 2


def test_partial_publication_preserves_previous(tmp_path):
    pointer = tmp_path / "normalized/fomc/meetings.parquet"
    pointer.parent.mkdir(parents=True)
    pointer.write_bytes(b"previous")
    s = f.Sources(tmp_path / "raw", True)
    s.records[f.CAL] = {"missing": True}
    with pytest.raises(ValueError, match="Incomplete"):
        f.publish(tmp_path, s)
    assert pointer.read_bytes() == b"previous"


def test_target_history_validates_reported_move(monkeypatch):
    class Archive:
        level = "3.50"

        def html(self, url):
            return BeautifulSoup(
                f'<h4>1990</h4><table class="pubtables"><tr><td>July 1</td><td>0</td><td>25</td><td>3.25</td></tr><tr><td>July 2</td><td>25</td><td>0</td><td>{self.level}</td></tr></table>',
                "html.parser",
            )

    monkeypatch.setattr(f, "RATES", ["fixture"])
    archive = Archive()
    changes, initial = f.target_changes(archive)
    assert initial == 3.5
    assert [r["decision"] for r in f.decisions([], changes, initial)] == ["Cut", "Hike"]
    archive.level = "3.75"
    with pytest.raises(ValueError, match="conflicts"):
        f.target_changes(archive)
