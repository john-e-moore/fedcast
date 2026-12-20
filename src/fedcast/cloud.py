"""Publish verified, immutable snapshots behind one conditional S3 pointer."""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import boto3

from .archive import MAX_AGE, atomic_json, capture, manifest, registry, verify
from .cli import get_client
from .fred import FredError

CURRENT = "metadata/current.json"


class ArchiveStore:
    def __init__(self, bucket, client):
        self.bucket = bucket
        self.client = client

    def read(self, key, version=None):
        params = {"VersionId": version} if version else {}
        response = self.client.get_object(Bucket=self.bucket, Key=key, **params)
        return response["Body"].read(), response["ETag"]

    def write(self, key, body, etag=None):
        condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        response = self.client.put_object(
            Bucket=self.bucket, Key=key, Body=body, **condition
        )
        version = response["VersionId"]
        if version == "null" or self.read(key, version)[0] != body:
            raise FredError(f"Failed S3 verification for {key}")
        return version

    def restore(self, snapshot, root):
        for state in snapshot["series"].values():
            for key in files(state):
                path = root / key
                if not path.resolve().is_relative_to(root.resolve()):
                    raise FredError("Invalid archive path")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(self.read(key, state["versions"][key])[0])
            check(root, state)


def files(state):
    return [
        state["metadata_path"],
        state["parquet"],
        *[p["path"] for p in state["pages"]],
    ]


def check(root, state):
    if verify(root, state) != state["profile"]:
        raise FredError("Coverage differs from the manifest")


def recover(store, run_id, destination):
    if not re.fullmatch(r"[a-f0-9]{32}", run_id):
        raise FredError("Expected a 32-character run ID")
    destination.mkdir(parents=True, exist_ok=False)
    snapshot = json.loads(store.read(f"metadata/runs/{run_id}.json")[0])
    if snapshot["run_id"] != run_id:
        raise FredError("Unexpected recovery manifest")
    store.restore(snapshot, destination)
    atomic_json(destination / CURRENT, snapshot)
    return snapshot


def publish(store, root, snapshot, etag):
    for state in snapshot["series"].values():
        if "versions" in state:
            continue
        check(root, state)
        state["versions"] = {
            key: store.write(key, (root / key).read_bytes()) for key in files(state)
        }
    body = json.dumps(snapshot, sort_keys=True).encode()
    store.write(f"metadata/runs/{snapshot['run_id']}.json", body)
    store.write(CURRENT, body, etag)


def selected_entries(client, entries, previous, today, full):
    if full:
        return list(entries.values())
    start = previous["checkpoint"]
    if start > today.isoformat():
        raise FredError("Checkpoint is in the future")
    selected = []
    for key, entry in entries.items():
        old = previous["series"].get(key)
        if not old or old["registry"] != entry:
            selected.append(entry)
            continue
        if client.latest_vintage(key) >= start:
            selected.append(entry)
    return selected


def collect(store, client, entries, mode, root, now):
    previous, etag = {}, None
    if mode == "seed":
        snapshot = manifest(root)
        if set(snapshot["series"]) != set(entries):
            raise FredError("Seed must contain the full registry")
        for key, entry in entries.items():
            if snapshot["series"][key]["registry"] != entry:
                raise FredError("Seed registry mismatch")
        boundary = min(
            datetime.fromisoformat(s["ingested_at"])
            for s in snapshot["series"].values()
        )
        snapshot["last_full"] = boundary.date().isoformat()
    else:
        body, etag = store.read(CURRENT)
        previous = json.loads(body)
        if mode == "audit":
            store.restore(previous, root)
            return previous
        full = (
            mode == "full"
            or (now.date() - datetime.fromisoformat(previous["last_full"]).date()).days
            >= 30
        )
        selected = selected_entries(client, entries, previous, now.date(), full)
        print(f"Refreshing {len(selected)} of {len(entries)} series", flush=True)
        snapshot = capture(root, client, selected)
        for key in entries:
            if key not in snapshot["series"]:
                snapshot["series"][key] = previous["series"][key]
        boundary = now
        snapshot["last_full"] = (
            now.date().isoformat() if full else previous["last_full"]
        )
    for key, state in snapshot["series"].items():
        old = previous.get("series", {}).get(key)
        if (
            old
            and state["profile"]["last_observation"]
            < old["profile"]["last_observation"]
        ):
            raise FredError(f"{key}: latest observation regressed")
        age = (
            now.date()
            - datetime.fromisoformat(state["profile"]["last_observation"]).date()
        ).days
        maximum = MAX_AGE[state["registry"]["frequency_short"]]
        if age > maximum:
            raise FredError(f"{key}: latest observation is {age} days old")
    snapshot.update(
        run_id=uuid4().hex,
        previous_run=previous.get("run_id"),
        checkpoint=(boundary.date() - timedelta(days=1)).isoformat(),
        code_revision=os.getenv("GITHUB_SHA", "local"),
        workflow_run_id=os.getenv("GITHUB_RUN_ID"),
        workflow_attempt=os.getenv("GITHUB_RUN_ATTEMPT"),
        mode=mode,
        checked_at=now.isoformat(),
    )
    publish(store, root, snapshot, etag)
    return snapshot


def main():

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["seed", "daily", "full", "audit", "recover"])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--run-id")
    parser.add_argument("--destination", type=Path)
    args = parser.parse_args()
    store = ArchiveStore(args.bucket, boto3.client("s3", region_name="us-east-2"))
    if args.mode == "recover":
        if not args.run_id or not args.destination:
            parser.error("recover requires --run-id and --destination")
        recover(store, args.run_id, args.destination)
        return
    client = get_client() if args.mode in ("daily", "full") else None
    with TemporaryDirectory() as temp:
        root = Path("data") if args.mode == "seed" else Path(temp)
        snapshot = collect(
            store,
            client,
            registry(Path("config/series.yaml")),
            args.mode,
            root,
            datetime.now(timezone.utc),
        )
    print(
        snapshot["run_id"],
        len(snapshot["series"]),
        "series",
        sum(s["profile"]["rows"] for s in snapshot["series"].values()),
        "versions",
    )


if __name__ == "__main__":
    main()
