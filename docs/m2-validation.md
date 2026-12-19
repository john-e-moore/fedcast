# Automated collection verification

## AWS deployment

Terraform 1.14.3 and the locked AWS provider validated the configuration. The approved plan added ten resources in the personal account on December 18, 2026. A second plan found zero changes. AWS returned versioning enabled, AES256 default encryption and all four public access blocks enabled. The lifecycle rule expires noncurrent pointer versions after 90 days. Run manifests and the pinned raw and Parquet objects retain their history.

The first deployment used the personal root profile. Future non-root sessions require permission to assume FedcastDeployment. The GitHub trust policy uses the repository's immutable owner and repository IDs and the main branch. [PR 4](https://github.com/john-e-moore/fedcast/pull/4) passed [main CI](https://github.com/john-e-moore/fedcast/actions/runs/50410973317).

## Live checks

- The initial upload published `369673307d1445a7ad8820b998f28b95` with 29 series and 729,985 observation versions. Recovery into an empty directory and offline validation matched the original 29 profiles.
- The first daily attempt encountered FRED HTTP 500 on an empty vintage window and left the seed pointer intact. Requesting the latest vintage instead of filtering to a short date range fixed the issue.
- The local retry refreshed 11 series and published `e01538c3007a422889854322d8dcd13a` with the same totals. The previous run ID matched the seed and the inclusive checkpoint was December 17. After removing run IDs and ingestion timestamps, every observation and vintage interval in both S3 snapshots matched the full local archive. Both snapshots occupied 11,453,530 bytes across 169 S3 versions at verification time.
- A [manual GitHub audit](https://github.com/john-e-moore/fedcast/actions/runs/50410974199) assumed FedcastCollector via OIDC and rebuilt the archive from version-pinned S3 reads.

## GitHub ingestion verification

| Trigger | Created at (UTC) | Refreshed series | S3 run ID | GitHub run |
| --- | --- | ---: | --- | --- |
| Manual | December 18, 23:46:50 | 11 | `7aa0448016f143fcbe296bab4375dc78` | [50412972625](https://github.com/john-e-moore/fedcast/actions/runs/50412972625) |
| Scheduled | December 19, 06:45:57 | 11 | `f8cb14b9109d4bc3a9949a158d6516ec` | [50456105959](https://github.com/john-e-moore/fedcast/actions/runs/50456105959) |
| Scheduled | December 19, 12:49:56 | 7 | `e214a1eecb00407ea72b9a9bf4492c95` | [50489436501](https://github.com/john-e-moore/fedcast/actions/runs/50489436501) |

All three runs published a snapshot with 29 series and 729,985 observation versions and passed the post-publication rebuild from pinned S3 versions. GitHub recorded both automatic runs as `schedule` events. The temporary five-minute schedule produced only two observed runs over several hours. GitHub does not report a reason for the gaps in this repository. The workflow is configured for the single daily 23:17 UTC trigger after validation.

## Offline checks

Run `uv run --locked pytest`, `uv run --locked ruff check` and `uv run --locked ruff format --check`. Tests cover an interrupted write, a stale concurrent writer, a delayed revision, repeated collection, freshness rejection, recovery and logical equality to a full rebuild. The runbook documents [manual collection and recovery](collection.md).
