import json
from datetime import datetime, timedelta, timezone
from io import BytesIO

import polars as pl
import pytest
from test_archive import PAYROLLS, ROWS, FixtureFred, observation

from fedcast.archive import capture, replay
from fedcast.cloud import CURRENT, ArchiveStore, collect

ENTRIES = {"PAYEMS": PAYROLLS}
NOW = datetime(2024, 3, 1, tzinfo=timezone.utc)


class MemoryS3:
    def __init__(self):
        self.objects = {}
        self.fail = False

    def get_object(self, Bucket, Key, VersionId=None):
        versions = self.objects[Key]
        version = int(VersionId) if VersionId else len(versions)
        return {"Body": BytesIO(versions[version - 1]), "ETag": str(version)}

    def put_object(self, Bucket, Key, Body, IfMatch=None, IfNoneMatch=None):
        if self.fail and Key.startswith("normalized/"):
            raise OSError("interrupted")
        versions = self.objects.setdefault(Key, [])
        if (IfNoneMatch == "*" and versions) or (
            IfMatch and IfMatch != str(len(versions))
        ):
            raise ValueError("precondition failed")
        versions.append(Body)
        return {"VersionId": str(len(versions))}


class RevisedFred(FixtureFred):
    def latest_vintage(self, key):
        return "2024-03-02"


def test_missed_revision_partial_retry_and_recovery(tmp_path):
    s3 = MemoryS3()
    store = ArchiveStore("test", s3)
    root = tmp_path / "seed"
    capture(root, FixtureFred(), [PAYROLLS])
    old = collect(store, None, ENTRIES, "seed", root, NOW)
    # Simulate a delayed run following three missed days.
    old["checkpoint"] = "2024-02-29"
    old["last_full"] = "2024-03-01"
    s3.objects[CURRENT][-1] = json.dumps(old).encode()
    revised = RevisedFred(
        [
            ROWS[0],
            observation("2024-03-01", "2024-03-01", "102"),
            observation("2024-03-02", "9999-12-31", "103"),
            ROWS[2],
        ]
    )
    later = NOW + timedelta(days=4)
    s3.fail = True
    with pytest.raises(OSError, match="interrupted"):
        collect(store, revised, ENTRIES, "daily", tmp_path / "failed", later)
    assert json.loads(store.read(CURRENT)[0]) == old
    s3.fail = False
    daily = collect(store, revised, ENTRIES, "daily", tmp_path / "daily", later)
    assert daily["checkpoint"] == "2024-03-04"
    assert daily["previous_run"] == old["run_id"]
    fresh = collect(store, revised, ENTRIES, "full", tmp_path / "full", later)
    assert daily["series"]["PAYEMS"]["profile"] == fresh["series"]["PAYEMS"]["profile"]
    for state, directory in [(daily, "daily"), (fresh, "full")]:
        path = tmp_path / directory / state["series"]["PAYEMS"]["parquet"]
        frame = pl.read_parquet(path).drop("ingested_at", "run_id")
        if directory == "daily":
            expected = frame
        else:
            assert expected.equals(frame)
    with pytest.raises(ValueError, match="precondition"):
        store.write(CURRENT, b"stale", "1")
    store.restore(
        json.loads(store.read(f"metadata/runs/{old['run_id']}.json")[0]),
        tmp_path / "old",
    )
    assert replay(tmp_path / "old", old["series"]["PAYEMS"], later.date())[0][1] == 102
    collect(store, None, ENTRIES, "audit", tmp_path / "restored", later)
    assert (
        replay(tmp_path / "restored", fresh["series"]["PAYEMS"], later.date())[0][1]
        == 103
    )
    revised.latest_vintage = lambda *_: "2024-03-02"
    repeat = collect(store, revised, ENTRIES, "daily", tmp_path / "repeat", later)
    assert repeat["series"] == fresh["series"]


def test_stale_data_blocks_publication(tmp_path):
    from fedcast.fred import FredError

    capture(tmp_path, FixtureFred(), [PAYROLLS])
    s3 = MemoryS3()
    with pytest.raises(FredError, match="days old"):
        collect(
            ArchiveStore("test", s3),
            None,
            ENTRIES,
            "seed",
            tmp_path,
            NOW + timedelta(days=150),
        )
    assert CURRENT not in s3.objects
