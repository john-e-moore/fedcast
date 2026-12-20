# Monitoring the Fedcast archive

Start the [local explorer](../README.md#private-explorer) from the repository root. Local data and previously downloaded snapshots work offline. Source checks run on demand. Refreshing a page alone does not check AWS or GitHub.

## Connect

Use a short-lived AWS session in the standard SDK credential chain, for example an authenticated profile selected with `AWS_PROFILE` before launch. In us-east-2 the explorer needs `s3:GetObject` on `metadata/current.json` and `metadata/runs/*` in the [archive bucket](collection.md), plus `s3:GetObjectVersion` on `raw/fred/*` and `normalized/fred/*`. Use a reader profile without write or administration privileges. No role or policy is provisioned by this change.

Install the GitHub CLI and authenticate it locally for read access to Actions in john-e-moore/fedcast. Check with `gh run list --repo john-e-moore/fedcast --workflow collect.yml --limit 1`. Keep credentials outside the application. The explorer stores selected step results and identifiers. It parses legacy run logs in memory to recover publication IDs when possible.

1. In **Overview**, refresh S3 history, then GitHub runs. Check the age and failure notice for each source independently. The latest attempt, S3 pointer time, last passing audit and selected research snapshot may differ. A failed audit can follow a successful publication.
2. In **Pipelines**, filter the default 14-day window and select a run number and attempt. Columns advance left to right. The series grid shows the latest 14 comparable publications independently of workflow filters. The app reads up to 100 main-branch runs with retries and follows up to 40 publications from the pointer. Unmatched evidence stays unknown. The daily trigger is 23:17 UTC. After three hours without a corresponding scheduled attempt, check Actions for delays. A check older than 30 minutes yields unknown schedule status.
3. Select **Verify and use this publication** to stage the exact S3 versions and rebuild every series from raw evidence before switching. **Cache previous for comparison** keeps the selection intact. New, revised and removed periods compare current values in the two publications. An unchanged refetch can still include historical vintage edits. Inspect an indicator or open its revision history for the pinned publication.
4. Select **S3 cache** for offline research or **Local** for the original archive. Reload to pick up an externally updated selection. The S3 checkpoint is the conservative end-of-day replay limit. The publication comparison can contain later evidence.

## Recovery and cost

Failed checks keep prior evidence. Renew access and retry the affected source. A failed download keeps the previous selection. Cache files in ignored `data/monitor/` are immutable and may share hard links. Never edit them in place. For suspected corruption stop the app, preserve the directory and restart with `FEDCAST_CACHE_DIR=data/monitor-recovery`. Recheck both sources and verify the desired publication. Keep alternate caches under ignored storage. No cloud files need repair for a local cache problem.

History checks cost S3 metadata requests. A first download reads every pinned object, subsequent snapshots reuse matching local versions from the active copy. Repeated offline views issue no AWS requests. Budget for S3 requests, outbound transfer and local disk usage. No always-on AWS compute is added.

## Milestone 2.6 evidence

On December 20, 2026, read-only checks found six linked S3 publications and five GitHub attempts. Four published and one was an audit only. The [manual run](https://github.com/john-e-moore/fedcast/actions/runs/50412972625) matched `7aa0448016f143fcbe296bab4375dc78`. The [scheduled run](https://github.com/john-e-moore/fedcast/actions/runs/50567332347) matched `8b535066e48b4ec2a5b664eedc613615`. Both passed their audits. These links used explicit log output. New manifest attempt fields were tested synthetically and await a future production collection.

The S3 pointer was last modified at 01:55:22 UTC. The latest and previous (`e214a1eecb00407ea72b9a9bf4492c95`) snapshots verified locally. Of 29 series, 22 were reused, five refetched without current-value changes and two gained December 19 observations (DFEDTARL and DFEDTARU). Chromium checks at 1280 and 1800 pixels covered the overview, text-labeled grids, Tab navigation and opening DFEDTARL in Indicators.

Run these from the repository root after verifying the snapshot. The last command needs the cache and compares Streamlit with CLI replay without network calls.

```bash
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest
uv run --locked python scripts/check_explorer.py --cached
```

Lint and formatting passed, 24 tests passed and all 4,951 replay rows matched across the four [June cutoffs](m2-5-validation.md). Denied access, interrupted transfer, retries, old-period revisions, a missing schedule and a failed post-publication audit used synthetic evidence. No production failure was induced and no collection was dispatched.
