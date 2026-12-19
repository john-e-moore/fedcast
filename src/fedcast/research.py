"""Read-only analysis of a single local FRED publication."""

import json
from datetime import date, timedelta

import polars as pl

from fedcast.archive import MAX_AGE, replay_versions


def previous(day, frequency):
    if frequency in ("D", "W"):
        return day - timedelta(days=1 if frequency == "D" else 7)
    year, month = divmod(
        day.year * 12 + day.month - 1 - (3 if frequency == "Q" else 1), 12
    )
    return date(year, month + 1, 1)


def series_view(root, state, cutoff, start, mode):
    """Transform only visible vintages. Never bridge an absent prior period."""
    frequency = state["registry"]["frequency_short"]
    history = replay_versions(root, state, cutoff)
    values = {day: value for day, value, _ in history}
    base = next(
        (row for row in history if row[0] >= start and row[1] is not None), None
    )
    result = []
    for day, value, vintage in history:
        if day < start:
            continue
        prior = values.get(previous(day, frequency))
        plotted = value
        if mode == "Change":
            plotted = None if value is None or prior is None else value - prior
        elif mode == "Growth (%)":
            plotted = None if value is None or not prior else 100 * (value / prior - 1)
        elif mode == "Index (100)":
            plotted = (
                None
                if value is None or not base or not base[1]
                else 100 * value / base[1]
            )
        result.append(
            {"Period": day, "Value": value, "Vintage": vintage, "Chart": plotted}
        )
    return result


def revisions(root, state, cutoff, start):
    frame = (
        pl.read_parquet(root / state["parquet"])
        .filter(pl.col("observation_date").is_between(start, cutoff))
        .sort("observation_date", "realtime_start")
    )
    first = {}
    for day, value, vintage in frame.select(
        "observation_date", "value", "realtime_start"
    ).iter_rows():
        if value is not None:
            first.setdefault(day, (value, vintage))

    def snapshot(day):
        return {
            d: (v, t)
            for d, v, t in replay_versions(root, state, day)
            if start <= d <= cutoff
        }

    then = snapshot(cutoff)
    latest = snapshot(date.max)
    rows = []
    for day in sorted(first.keys() | then.keys() | latest.keys(), reverse=True):
        initial, initial_date = first.get(day, (None, None))
        known, known_date = then.get(day, (None, None))
        current, current_date = latest.get(day, (None, None))
        rows.append(
            {
                "Period": day,
                "Then": known,
                "Then vintage": known_date,
                "Earliest": initial,
                "Earliest vintage": initial_date,
                "Latest": current,
                "Latest vintage": current_date,
                "Revision": current - known
                if current is not None and known is not None
                else None,
            }
        )
    return rows


def health(root, snapshot, today):
    rows = []
    for key, state in snapshot["series"].items():
        p = state["profile"]
        age = (today - date.fromisoformat(p["last_observation"])).days
        status = (
            "Stale"
            if age > MAX_AGE[state["registry"]["frequency_short"]]
            else "Current"
        )
        if not (root / state["parquet"]).is_file():
            status = "Missing file"
        rows.append(
            {
                "Series": key,
                "Status": status,
                "Age (days)": age,
                "Last period": p["last_observation"],
                "First period": p["first_observation"],
                "First vintage": p["first_vintage"],
                "Newest vintage": p["last_vintage_start"],
                "Null rows": p["null_rows"],
                "Period gaps": p["observation_gaps"],
                "Vintage gaps": p["vintage_interval_gaps"],
                "Series run": state["run_id"],
            }
        )
    return rows


def failures(root):
    return sorted(
        (
            json.loads(path.read_text())
            for path in (root / "metadata/failures").glob("*.json")
        ),
        key=lambda item: item["failed_at"],
        reverse=True,
    )
