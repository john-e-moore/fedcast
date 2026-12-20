"""Read-only source checks and atomic local research snapshots."""

import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import boto3
from botocore.config import Config

from fedcast.archive import atomic_json, manifest, replay
from fedcast.cloud import CURRENT, ArchiveStore, check, files

BUCKET = "fedcast-archive-780047372408-us-east-2"
REPO = "john-e-moore/fedcast"
CACHE = Path(os.getenv("FEDCAST_CACHE_DIR", "data/monitor"))
COLLECT = "Collect and publish"
AUDIT = "Rebuild every series from pinned S3 versions"


def now():
    return datetime.now(timezone.utc)


def store():
    return ArchiveStore(
        BUCKET,
        boto3.client(
            "s3",
            region_name="us-east-2",
            config=Config(
                connect_timeout=5, read_timeout=30, retries={"max_attempts": 2}
            ),
        ),
    )


def identifier(value):
    if not re.fullmatch("[0-9a-f]{32}", value):
        raise ValueError("Invalid publication identifier")
    return value


def current_history():
    source = store()
    history = publications(source)
    pointer = source.client.head_object(Bucket=BUCKET, Key=CURRENT)
    # Recheck identity if publication raced the history read.
    if json.loads(source.read(CURRENT)[0])["run_id"] != next(iter(history)):
        raise ValueError("Publication changed during refresh")
    return {"history": history, "published": pointer["LastModified"].isoformat()}


def publications(source, limit=40):
    """Only follow publications reachable from the conditional pointer."""
    item = json.loads(source.read(CURRENT)[0])
    history = {}
    while True:
        key = identifier(item["run_id"])
        if key in history or not item["series"]:
            raise ValueError("Invalid chain")
        history[key] = item
        previous = item.get("previous_run")
        if not previous or len(history) >= limit:
            return history
        item = json.loads(source.read(f"metadata/runs/{identifier(previous)}.json")[0])
        if item["run_id"] != previous:
            raise ValueError("Broken chain")


def cached(folder, key):
    return folder / "snapshots" / identifier(key)


def activate(folder, item, source, select=True):
    """Verify in isolation before replacing the active snapshot reference."""
    dest = cached(folder, item["run_id"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    old = read(folder, "active").get("id")
    base = cached(folder, old) if old else None
    previous = manifest(base)["series"] if base else {}
    if dest.exists():
        if manifest(dest) != item:
            raise ValueError("Snapshot conflict")
        for state in item["series"].values():
            check(dest, state)
    else:
        with TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp)

            def fetch(pair):
                series, state = pair
                if state["registry"]["id"] != series:
                    raise ValueError("Unexpected series")
                for name in files(state):
                    path = stage / name
                    if (
                        not name.startswith(("raw/fred/", "normalized/fred/"))
                        or ".." in path.parts
                    ):
                        raise ValueError("Unexpected path")
                    version = state["versions"][name]
                    if not version or version == "null":
                        raise ValueError("Unpinned object")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if (
                        previous.get(series, {}).get("versions", {}).get(name)
                        == version
                        and (base / name).is_file()
                    ):
                        os.link(base / name, path)
                    else:
                        with path.open("xb") as out:
                            out.write(source.read(name, version)[0])
                check(stage, state)

            with ThreadPoolExecutor(max_workers=5) as pool:
                list(pool.map(fetch, item["series"].items()))
            atomic_json(stage / CURRENT, item)
            stage.rename(dest)
    if select:
        atomic_json(
            folder / "active.json", {"id": item["run_id"], "synced": now().isoformat()}
        )


def read(folder, name):
    path = folder / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else {}


def refresh(folder, name, load):
    record = read(folder, name)
    try:
        data = load()
        record = {"data": data, "success": now().isoformat()}
    except Exception:
        # Neither raw provider errors nor workflow logs belong in the UI/cache.
        record["failed"] = now().isoformat()
    atomic_json(folder / f"{name}.json", record)
    return record


def gh(*args):
    return subprocess.run(
        ["gh", *args, "--repo", REPO],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    ).stdout


def legacy_id(log):
    # Older runners label all steps UNKNOWN STEP. Require matching publish and audit output.
    rows = re.findall(
        r"(?m)^collect\t([^\t]+)\t\S+ ([a-f0-9]{32}) \d+ series \d+ versions$", log
    )
    for step, key in rows:
        if step == COLLECT:
            return key
    if len(rows) == 2 and rows[0] == rows[1] and rows[0][0] == "UNKNOWN STEP":
        return rows[0][1]


def attempts(history, known=()):
    fields = "databaseId,number,attempt,event,createdAt,headSha,url"
    runs = json.loads(
        gh(
            "run",
            "list",
            "--workflow",
            "collect.yml",
            "--branch",
            "main",
            "--limit",
            "100",
            "--json",
            fields,
        )
    )
    links = {
        (p.get("workflow_run_id"), p.get("workflow_attempt")): k
        for k, p in history.items()
    }
    completed = {
        (r["databaseId"], r["attempt"]): r for r in known if r["status"] == "completed"
    }
    result = []
    for run in runs:
        for n in range(run["attempt"], 0, -1):
            rid = str(run["databaseId"])
            existing = completed.get((run["databaseId"], n))
            if existing:
                key = links.get((rid, str(n)), existing["publication"])
                result.append(
                    dict(
                        existing,
                        publication=key,
                        mode=history.get(key, {}).get("mode", existing["mode"]),
                    )
                )
                continue
            args = ("run", "view", rid, "--attempt", str(n))
            info = json.loads(
                gh(*args, "--json", "jobs,status,conclusion,startedAt,updatedAt")
            )
            job = next((j for j in info.pop("jobs") if j["name"] == "collect"), {})
            steps = {
                s["name"]: s["conclusion"] or s["status"] for s in job.get("steps", [])
            }
            key = links.get((rid, str(n)))
            if (
                not key
                and steps.get(COLLECT) == "success"
                and info["status"] == "completed"
            ):
                try:
                    key = legacy_id(gh(*args, "--log"))
                except subprocess.SubprocessError:
                    pass
            pub = history.get(key, {})
            mode = pub.get(
                "mode",
                "audit"
                if steps.get(COLLECT) == "skipped" and AUDIT in steps
                else "unknown",
            )
            result.append(
                dict(
                    run,
                    **info,
                    attempt=n,
                    steps=steps,
                    publication=key,
                    mode=mode,
                    outcome=info["conclusion"] or info["status"],
                    audit=steps.get(AUDIT, "unknown"),
                )
            )
    return sorted(result, key=lambda r: r["startedAt"], reverse=True)


def overdue(runs, at):
    due = (at - timedelta(hours=3)).replace(hour=23, minute=17, second=0, microsecond=0)
    if at - timedelta(hours=3) < due:
        due -= timedelta(days=1)
    return not any(
        r["event"] == "schedule"
        and datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) >= due
        for r in runs
    )


def changes(folder, item, prior, series):
    def values(snapshot):
        root = cached(folder, snapshot["run_id"])
        return dict(replay(root, snapshot["series"][series], datetime.max.date()))

    before, after = values(prior), values(item)
    rows = []
    for day in sorted(before.keys() | after.keys(), reverse=True):
        if day in before and day in after and before[day] == after[day]:
            continue
        kind = (
            "New" if day not in before else "Removed" if day not in after else "Revised"
        )
        rows.append(
            {
                "Period": day,
                "Change": kind,
                "Before": before.get(day),
                "After": after.get(day),
            }
        )
    return rows
