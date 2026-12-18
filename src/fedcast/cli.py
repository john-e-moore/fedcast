"""Fedcast's local archive commands."""

import argparse
import json
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from .archive import capture, manifest, registry, replay, verify
from .fred import HISTORY, Fred, FredError


def get_client():
    load_dotenv(Path(".env"), override=False)
    key = os.environ.get("FRED_API_KEY")
    if not key:
        raise FredError("Set FRED_API_KEY in the root .env or environment")
    return Fred(key)


def compare(client, root, state, day):
    series_id = state["registry"]["id"]
    params = dict(HISTORY, realtime_start=day, realtime_end=day, observation_end=day)
    remote = {}
    for page, _ in client.observations(series_id, params):
        for row in page["observations"]:
            observed = date.fromisoformat(row["date"])
            if observed in remote:
                raise FredError(f"{series_id}: duplicate single-date observation")
            remote[observed] = None if row["value"] == "." else float(row["value"])
    local = dict(replay(root, state, day))
    # FRED may return placeholder dots for periods outside inferred coverage.
    # Numeric values must agree exactly. Explicit nulls remain in the archive.
    numeric_local = {day: value for day, value in local.items() if value is not None}
    numeric_remote = {day: value for day, value in remote.items() if value is not None}
    if not numeric_remote or numeric_local != numeric_remote:
        differing = sum(
            numeric_local.get(d) != numeric_remote.get(d)
            for d in numeric_local.keys() | numeric_remote.keys()
        )
        raise FredError(
            f"{series_id} {day}: {differing} numeric differences "
            f"({len(numeric_local)} local, {len(numeric_remote)} remote)"
        )
    return {
        "as_of": str(day),
        "matched_numeric": len(numeric_local),
        "local_nulls": len(local) - len(numeric_local),
        "remote_nulls": len(remote) - len(numeric_remote),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--registry", type=Path, default=Path("config/series.yaml"))
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("backfill", "validate", "replay"):
        sub = commands.add_parser(command)
        sub.add_argument("--series", action="append", help="Repeat for each series")
        if command == "backfill":
            sub.add_argument("--source", choices=["fred"], default="fred")
        if command != "backfill":
            sub.add_argument(
                "--as-of", type=date.fromisoformat, required=command == "replay"
            )
    args = parser.parse_args()
    try:
        result = run(args)
    except (FredError, OSError) as exc:
        parser.exit(1, f"fedcast: {exc}\n")
    print(json.dumps(result, indent=2, default=str))


def run(args):
    root = args.data_dir
    if args.command == "backfill":
        entries = registry(args.registry)
        selected = select(entries, args.series)
        result = capture(root, get_client(), selected)
        return {
            key: result["series"][key]["profile"] for key in (args.series or entries)
        }
    states = manifest(root)["series"]
    selected = select(states, args.series)
    if args.command == "replay":
        return {
            state["registry"]["id"]: replay(root, state, args.as_of)
            for state in selected
        }
    client = get_client() if args.as_of else None
    result = {}
    for state in selected:
        report = verify(root, state)
        if client:
            report["independent_replay"] = compare(client, root, state, args.as_of)
        result[state["registry"]["id"]] = report
    return result


def select(entries, ids):
    if not entries:
        raise FredError("No series available")
    unknown = set(ids or ()) - entries.keys()
    if unknown:
        raise FredError(f"Unknown series: {', '.join(sorted(unknown))}")
    return [entries[key] for key in (ids or entries)]
