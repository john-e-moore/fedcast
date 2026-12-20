import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_archive import PAYROLLS, FixtureFred, observation
from test_cloud import ENTRIES, NOW, MemoryS3

from fedcast import monitor as m
from fedcast.archive import capture, manifest, replay
from fedcast.cloud import ArchiveStore, collect


def test_atomic_cache_retry_and_diffs(tmp_path, monkeypatch):
    store = ArchiveStore("test", MemoryS3())
    folder = tmp_path / "cache"

    def publish(name, rows):
        return collect(store, FixtureFred(rows), ENTRIES, "full", tmp_path / name, NOW)

    initial = [observation("2024-02-01", "9999-12-31", "101")]
    capture(tmp_path / "initial", FixtureFred(initial), [PAYROLLS])
    old = collect(store, None, ENTRIES, "seed", tmp_path / "initial", NOW)
    m.activate(folder, old, store)
    same = publish("same", initial)
    m.activate(folder, same, store, select=False)
    assert not m.changes(folder, same, old, "PAYEMS")
    monkeypatch.setenv("GITHUB_RUN_ID", "99")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    new = publish(
        "revision",
        [
            observation("2024-02-01", "2024-02-28", "101"),
            observation("2024-02-29", "9999-12-31", "103"),
            observation("2024-03-01", "9999-12-31", "104", "2024-02-01"),
        ],
    )
    assert new["workflow_attempt"] == "2" and new["workflow_run_id"] == "99"
    assert list(m.publications(store)) == [x["run_id"] for x in (new, same, old)]
    original = store.read

    def partial(name, version):
        if name.startswith("normalized"):
            raise PermissionError("denied")
        return original(name, version)

    monkeypatch.setattr(store, "read", partial)
    with pytest.raises(PermissionError):
        m.activate(folder, new, store)
    assert not m.cached(folder, new["run_id"]).exists()
    assert m.read(folder, "active")["id"] == old["run_id"]
    root = m.cached(folder, old["run_id"])
    assert replay(root, manifest(root)["series"]["PAYEMS"], NOW.date())[0][1] == 101
    monkeypatch.setattr(store, "read", original)
    m.activate(folder, new, store)
    m.activate(folder, new, None)
    assert [r["Change"] for r in m.changes(folder, new, old, "PAYEMS")] == [
        "New",
        "Revised",
    ]
    m.refresh(folder, "s3", lambda: {"verified": True})

    def denied():
        raise PermissionError("sensitive")

    record = m.refresh(folder, "s3", denied)
    assert "failed" in record and record["data"]["verified"]
    assert "sensitive" not in json.dumps(record)


def test_schedule_grace_across_midnight():
    due = datetime(2026, 12, 20, 2, 17, tzinfo=timezone.utc)
    runs = [{"event": "schedule", "createdAt": "2026-12-19T01:00:00Z"}]
    assert not m.overdue(runs, due - timedelta(seconds=1))
    assert m.overdue(runs, due)
    runs.append({"event": "workflow_dispatch", "createdAt": "2026-12-20T01:00:00Z"})
    assert m.overdue(runs, due)
    runs[-1]["event"] = "schedule"
    assert not m.overdue(runs, due)


def test_attempts_are_distinct_and_audit_failure_survives(tmp_path, monkeypatch):
    key = "a" * 32
    history = {key: {"workflow_run_id": "9", "workflow_attempt": "2", "mode": "daily"}}

    def fake(*args):
        if args[1] == "list":
            return json.dumps(
                [
                    dict(
                        databaseId=9,
                        attempt=2,
                        number=3,
                        event="schedule",
                        createdAt="2024-03-01T00:00:00Z",
                        headSha="123",
                        url="https://github.com",
                    )
                ]
            )
        n = args[4]
        steps = (
            [
                dict(name=m.COLLECT, conclusion="success"),
                dict(name=m.AUDIT, conclusion="failure"),
            ]
            if n == "2"
            else []
        )
        return json.dumps(
            dict(
                jobs=[dict(name="collect", steps=steps)],
                status="completed",
                conclusion="failure" if steps else "cancelled",
                startedAt=f"2024-03-01T00:0{n}:00Z",
                updatedAt="2024-03-01T00:06:00Z",
            )
        )

    monkeypatch.setattr(m, "gh", fake)
    runs = m.attempts(history)
    assert runs[0]["publication"] == key and runs[0]["audit"] == "failure"
    assert runs[1]["publication"] is None and runs[1]["outcome"] == "cancelled"
    assert m.legacy_id(f"collect\tUNKNOWN STEP\ttime {key} 1 series 2 versions") is None
    monkeypatch.setattr(m, "CACHE", tmp_path)
    from fedcast import pipeline

    monkeypatch.setattr(pipeline, "CACHE", tmp_path)
    monkeypatch.setenv("FEDCAST_DATA_DIR", str(tmp_path))
    capture(tmp_path, FixtureFred(), [PAYROLLS])
    snapshot = manifest(tmp_path)
    snapshot.update(
        run_id=key,
        checkpoint="2024-03-01",
        checked_at=snapshot["finished_at"],
        mode="daily",
    )
    m.refresh(tmp_path, "actions", lambda: runs)
    m.refresh(tmp_path, "s3", lambda: {"history": {key: snapshot}})
    app = AppTest.from_file(
        str(Path("src/fedcast/explorer.py").resolve()), default_timeout=30
    ).run()
    app.sidebar.radio[0].set_value("Overview").run()
    assert not app.exception
    assert any("audit · failure" in w.value for w in app.warning)
