"""Local capture, validation and replay of FRED observation intervals."""

import fcntl
import gzip
import hashlib
import json
import math
import re
from datetime import date, datetime, timezone
from uuid import uuid4

import duckdb
import polars as pl
import yaml

from .fred import HISTORY, FredError, check_page

MAX_AGE = {"D": 10, "W": 35, "M": 120, "Q": 240}
SCHEMA = {
    "series_id": pl.String,
    "observation_date": pl.Date,
    "realtime_start": pl.Date,
    "realtime_end": pl.Date,
    "value": pl.Float64,
    "source": pl.String,
    "run_id": pl.String,
    "ingested_at": pl.Datetime("us", "UTC"),
    "released_at": pl.Datetime("us", "UTC"),
}
KEY = ["series_id", "observation_date", "realtime_start"]


def registry(path):
    fields = (
        "id",
        "name",
        "category",
        "frequency_short",
        "units",
        "seasonal_adjustment_short",
        "feature_eligible",
    )
    result = {}
    for row in yaml.safe_load(path.read_text())["series"]:
        entry = dict(zip(fields, row, strict=True))
        series_id = entry["id"]
        if not re.fullmatch(r"[A-Z0-9_]+", series_id) or series_id in result:
            raise FredError("Invalid or duplicate registry ID")
        result[series_id] = entry
    return result


def manifest(root):
    current = root / "metadata/current.json"
    return json.loads(current.read_text()) if current.exists() else {"series": {}}


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid4().hex}")
    temp.write_text(json.dumps(payload, indent=2) + "\n")
    temp.replace(path)


def capture(root, client, entries):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run_id = uuid4().hex
        started = datetime.now(timezone.utc)
        published = manifest(root)
        try:
            for entry in entries:
                series_id = entry["id"]
                raw = (
                    root / "raw/fred" / series_id / started.date().isoformat() / run_id
                )
                raw.mkdir(parents=True)
                published["series"][series_id] = capture_series(
                    root, raw, client, entry, started, run_id
                )
            published["run_id"] = run_id
            published["started_at"] = started.isoformat()
            published["finished_at"] = datetime.now(timezone.utc).isoformat()
            atomic_json(root / "metadata/runs" / f"{run_id}.json", published)
            atomic_json(root / "metadata/current.json", published)
        except Exception:
            # Record only safe identifiers. Provider exceptions can include credentials.
            try:
                atomic_json(
                    root / "metadata/failures" / f"{run_id}.json",
                    {
                        "run_id": run_id,
                        "failed_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
            except OSError:
                pass  # Preserve the original error if storage itself failed.
            raise
    return published


def capture_series(root, raw, client, entry, started, run_id):
    series_id = entry["id"]
    payload, body = client.get("series", {"series_id": series_id})
    (raw / "series.json.gz").write_bytes(gzip.compress(body, mtime=0))
    records = payload.get("seriess", [])
    if len(records) != 1 or records[0].get("id") != series_id:
        raise FredError(f"Unexpected metadata for {series_id}")
    metadata = records[0]
    for field in ("frequency_short", "units", "seasonal_adjustment_short"):
        if metadata.get(field) != entry[field]:
            raise FredError(
                f"{series_id}: {field} differs from registry ({metadata.get(field)!r})"
            )
    pages = []
    for number, (params, _, body) in enumerate(client.history(series_id)):
        path = raw / f"observations-{number:05}.json.gz"
        path.write_bytes(gzip.compress(body, mtime=0))
        pages.append(
            {
                "path": str(path.relative_to(root)),
                "sha256": checksum(body),
                "realtime_start": params["realtime_start"],
                "realtime_end": params["realtime_end"],
            }
        )
    state = {
        "registry": entry,
        "metadata": metadata,
        "metadata_path": str((raw / "series.json.gz").relative_to(root)),
        "metadata_sha256": checksum(
            gzip.decompress((raw / "series.json.gz").read_bytes())
        ),
        "pages": pages,
        "params": HISTORY,
        "run_id": run_id,
        "ingested_at": started.isoformat(),
    }
    frame = rebuild(root, state)
    path = root / "normalized/fred" / run_id / f"{series_id}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.write_parquet(path)
    state["parquet"] = str(path.relative_to(root))
    state["profile"] = profile(frame, entry["frequency_short"])
    return state


def rebuild(root, state):
    series_id = state["registry"]["id"]
    run_id = state["run_id"]
    ingested = datetime.fromisoformat(state["ingested_at"])
    windows = []
    for page in state["pages"]:
        bounds = (
            page.get("realtime_start", HISTORY["realtime_start"]),
            page.get("realtime_end", HISTORY["realtime_end"]),
        )
        if not windows or windows[-1][0] != bounds:
            windows.append((bounds, []))
        windows[-1][1].append(page)
    rows = []
    previous_end = HISTORY["realtime_start"]
    for (start, end), pages in windows:
        if start != previous_end:
            raise FredError(f"{series_id}: vintage windows are not contiguous")
        frame = rebuild_window(root, series_id, run_id, ingested, pages)
        if frame.select(
            (
                (pl.col("realtime_start") < date.fromisoformat(start))
                | (pl.col("realtime_end") > date.fromisoformat(end))
            ).any()
        ).item():
            raise FredError(
                f"{series_id}: observation interval outside its vintage window"
            )
        rows.extend(frame.iter_rows())
        previous_end = end
    if previous_end != HISTORY["realtime_end"] or not rows:
        raise FredError(f"{series_id}: missing or empty vintage history")
    frame = pl.DataFrame(rows, schema=SCHEMA, orient="row").sort(KEY)
    if len(windows) > 1:
        frame = stitch_windows(frame)
    check_intervals(frame)
    return frame


def rebuild_window(root, series_id, run_id, ingested, pages):
    rows = []
    offset, expected_count = 0, None
    for page in pages:
        body = gzip.decompress((root / page["path"]).read_bytes())
        if checksum(body) != page["sha256"]:
            raise FredError(f"{series_id}: raw page checksum mismatch")
        payload = json.loads(body)
        expected_count, offset = check_page(
            payload, expected_count, offset, payload["limit"]
        )
        for record in payload["observations"]:
            rows.append(normalize(series_id, record, run_id, ingested))
    if offset != expected_count:
        raise FredError(f"{series_id}: incomplete vintage window")
    frame = pl.DataFrame(rows, schema=SCHEMA, orient="row").sort(KEY)
    check_intervals(frame)
    return frame


def stitch_windows(frame):
    result = []
    for series, observed, start, end, value, *provenance in frame.iter_rows():
        if result and result[-1][:2] == (series, observed) and result[-1][3] >= start:
            previous = result[-1]
            if previous[4] != value:
                raise FredError(f"{series}: conflicting values across vintage windows")
            result[-1] = (
                series,
                observed,
                previous[2],
                max(previous[3], end),
                value,
                *provenance,
            )
        else:
            result.append((series, observed, start, end, value, *provenance))
    return pl.DataFrame(result, schema=SCHEMA, orient="row")


def normalize(series_id, record, run_id, ingested):
    try:
        observed, start, end = (
            date.fromisoformat(record[k])
            for k in ("date", "realtime_start", "realtime_end")
        )
        value = None if record["value"] == "." else float(record["value"])
        if end < start or (value is not None and not math.isfinite(value)):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise FredError(f"{series_id}: invalid observation record") from None
    return series_id, observed, start, end, value, "fred", run_id, ingested, None


def check_intervals(frame):
    previous = pl.col("realtime_end").shift(1).over(["series_id", "observation_date"])
    if frame.select(pl.struct(KEY).is_duplicated().any()).item():
        raise FredError("Duplicate observation version")
    if frame.select((pl.col("realtime_start") <= previous).any()).item():
        raise FredError("Overlapping inclusive vintage intervals")


def profile(frame, frequency):
    observations = frame["observation_date"].unique().sort()
    vintage_start = frame["realtime_start"].min()
    if frequency in ("M", "Q"):
        months = observations.dt.year() * 12 + observations.dt.month()
        gap = months.diff() > (3 if frequency == "Q" else 1)
    else:
        # Daily markets regularly close on holidays. Count longer breaks only.
        gap = observations.diff().dt.total_days() > (7 if frequency == "W" else 4)
    previous_end = (
        pl.col("realtime_end").shift(1).over(["series_id", "observation_date"])
    )
    interval_gaps = frame.select(
        ((pl.col("realtime_start") - previous_end).dt.total_days() > 1).sum()
    ).item()
    return {
        "rows": frame.height,
        "distinct_periods": len(observations),
        "first_observation": str(observations.min()),
        "last_observation": str(observations.max()),
        "first_vintage": str(vintage_start),
        "last_vintage_start": str(frame["realtime_start"].max()),
        "null_rows": frame["value"].null_count(),
        "observation_gaps": gap.sum(),
        "vintage_interval_gaps": interval_gaps,
    }


def verify(root, state):
    normalized = pl.read_parquet(root / state["parquet"])
    if not normalized.equals(rebuild(root, state)):
        raise FredError(f"{state['registry']['id']}: Parquet differs from raw rebuild")
    metadata = gzip.decompress((root / state["metadata_path"]).read_bytes())
    if checksum(metadata) != state["metadata_sha256"]:
        raise FredError(f"{state['registry']['id']}: metadata checksum mismatch")
    return profile(normalized, state["registry"]["frequency_short"])


def replay(root, state, as_of):
    return [(day, value) for day, value, _ in replay_versions(root, state, as_of)]


def replay_versions(root, state, as_of):
    with duckdb.connect() as db:
        return db.execute(
            """
            SELECT observation_date, value, realtime_start
            FROM read_parquet(?)
            WHERE realtime_start <= ? AND realtime_end >= ?
              AND observation_date <= ?
            ORDER BY observation_date
            """,
            [str(root / state["parquet"]), as_of, as_of, as_of],
        ).fetchall()
