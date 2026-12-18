# Operating the FRED archive

Run **FRED collection** from the Actions tab on `main`. Select `daily` for catch-up, `full` to backfill all series, or `audit` to verify the current archive without publishing. The daily schedule runs at 23:17 UTC. The workflow serializes runs, and failures open a GitHub issue with the run link. Monitor missed schedules separately via the current manifest timestamp. GitHub may delay scheduled starts or disable schedules in inactive public repos.

The collector queries each series' newest vintage and compares it with the last successful checkpoint, including one day of overlap. Empty FRED date ranges can return HTTP 500. Requesting the latest vintage avoids that failure. Changed series are fetched from 1990 or inception, preserving old-period revisions. The first run after 30 days performs a full refresh. A failed refresh leaves the old checkpoint available. Daily, weekly, monthly and quarterly observations trigger a stale-data failure after 10, 35, 120 and 240 days respectively. These broad thresholds allow normal reporting lags and holidays.

## Storage and recovery

Only the trusted GitHub main ref can obtain the collector role via OIDC. The repository secret `FRED_API_KEY` is used in the collection step. The role can read and write the archive prefixes, with no delete or bucket administration permissions. PR tests use synthetic data.

The private bucket uses S3-managed encryption and versioning. Each run pins exact S3 versions for its raw and normalized files. New objects are written once and read back. The final conditional write to `metadata/current.json` publishes the checkpoint and manifest together. A competing publication causes a precondition failure. A subsequent run can safely retry. Old pointer versions expire after 90 days. Immutable run manifests and their referenced files are retained. Interrupted uploads may leave unreferenced objects.

If a run fails, inspect the failed step, audit the current snapshot and rerun daily after correcting the fault. A failure during the post-publication audit requires inspecting the current run ID first. To replay a previous successful snapshot locally, use its run ID from the workflow log or the current manifest's `previous_run` field. Run with a credential that can read the bucket and pinned object versions. Choose a new destination under ignored data storage.

```bash
uv run --locked python -m fedcast.cloud recover --bucket fedcast-archive-780047372408-us-east-2 --run-id "$RUN_ID" --destination data/recovered
uv run --locked fedcast --data-dir data/recovered validate
```

Recovery checks every Parquet row against raw data and writes the local pointer last. For production repair, run a full backfill. Seed is a one-time operation on an empty bucket and reads the local archive.

## Infrastructure

Terraform configuration and provider lockfile live in `infra/`. The initial deployment used the personal profile in us-east-2. State is local in `infra/terraform.tfstate`. Keep a private backup and use this state for future plans. The deployment role delegates to account principals with explicit AssumeRole access. It can manage bucket settings and the collector trust. Changes to the deployment role itself and IAM permissions require the bootstrap administrator. The collector cannot deploy infrastructure.

```bash
cd infra
terraform init
terraform fmt -check
terraform validate
terraform plan -out=deploy.tfplan
terraform apply deploy.tfplan
```

Review the saved plan before applying. Keep credentials, state and plans out of Git. Expect storage to grow with refreshes, especially for the weekly NFCI series. At this scale, a few GB and several thousand requests a month should cost under a dollar in S3 Standard, excluding transfer, taxes and changes in pricing. Check the [S3 pricing page](https://aws.amazon.com/s3/pricing/) for current charges. GitHub-hosted runner usage follows the repository plan.
