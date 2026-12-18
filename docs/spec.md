# Fedcast technical specification

## Forecast contract

For each US trading day, estimate the distribution of target ranges at the next scheduled FOMC decision. Publish cut, hold and hike probabilities by comparing each range midpoint with the current midpoint. Keep the full distribution for later analysis. Flag changes in range width or policy regime for review.

Model A learns end-of-day FedWatch probabilities from macroeconomic and policy information. Keep futures, FedWatch, market proxies and their derivatives out of the initial feature set. Evaluate actual decisions separately. Model B will estimate changes in that distribution under hypothetical releases. Defer the year-ahead path, live serving and intraday execution.

## Architecture

Run the same Python CLI locally and in GitHub Actions. Manage dependencies with uv and commit the lockfile. Use Polars for transformations, Parquet for typed tables and DuckDB for SQL over local files or S3. Use scikit-learn for the baseline. Keep notebooks exploratory and reusable transformations in Python.

Start under ignored `data/`. Mirror these paths under a private S3 bucket in milestone 2.

| Path | Contents |
| --- | --- |
| `raw/{source}/{dataset}/{date}/{run_id}/{page}.json.gz` | Immutable JSON responses, with native formats preserved for documents |
| `normalized/fred/{run_id}/{series_id}.parquet` | All known versions for one series |
| `normalized/fedwatch/{year}.parquet` | Meeting distributions by snapshot |
| `normalized/fomc/meetings.parquet` | Meeting calendar and decisions |
| `normalized/releases/` | Timed releases, actuals, revisions and pre-release estimates |
| `features/{dataset}/{build_id}/` | Daily nowcast or scenario inputs |
| `models/{model_id}/`, `predictions/daily/` | Fitted models and dated forecasts |
| `metadata/runs/`, `metadata/checkpoints/` | Run manifests and last successful source boundaries |

No always-on warehouse or database. Revisit storage if concurrent writers or serving latency become a problem. Keep ingestion independent of the scheduler so a future EventBridge and Lambda job can handle time-sensitive releases.

Proposed code layout uses `src/fedcast/{ingestion,storage,features,models,validation}/`, `src/fedcast/cli.py`, `config/series.yaml`, `tests/`, `infra/` and `.github/workflows/`. Planned CLI commands include `backfill --source fred`, `backfill --series PAYEMS`, `ingest --source all`, `validate`, `features --as-of YYYY-MM-DD` and `features --rebuild`.

## Point-in-time rules

Use DATE for observation periods and vintage boundaries. Store instants in UTC and retain source time zones, including America/New_York for US release schedules. Never infer publication from the observation date or silently assign midnight to an unknown release time.

- **FRED observations** use the key `(series_id, observation_date, realtime_start)`. Retain inclusive `realtime_end`, nullable numeric value, source, run ID, ingestion time and release timestamp when known. Preserve missing markers in raw data. Handle the open end 9999-12-31 without nanosecond conversion.
- **Replay** selects versions where `realtime_start <= as_of_date <= realtime_end`. Require at most one version per series and observation. For an intraday cutoff require evidence of publication by that instant. With date-only evidence, use the previous day's vintage conservatively and flag the limitation. Ingestion today does not date a historical release.
- **FOMC** stores stable meeting ID, schedule as known, announcement and effective times, scheduled or emergency status, old and new bounds, decision and source links. Preserve schedule changes. Never use a surprise meeting as a known future date. Roll to the next meeting after the announcement. Flag missing historical schedule evidence.
- **FedWatch** uses snapshot timestamp, meeting ID and both target bounds as the key. Store probabilities as fractions and rates in percentage points. Preserve all meetings. Align features with the market snapshot cutoff, independent of when the collector runs. Exclude uncertain alignments from evaluation.
- **Releases** retain event ID, reference period, release instant, first print, revisions and consensus with its own capture time. Use only estimates captured before publication. Compare the same meeting before and after a release. Daily moves may include unrelated news.

## Initial series registry

Each series needs an ID, name, category, frequency, units, seasonal adjustment, vintage coverage and feature eligibility. Validate metadata against the provider. Preserve native levels and frequency. Calculate growth rates after selecting vintages.

| Group | IDs |
| --- | --- |
| Inflation | CPIAUCSL, CPILFESL, PCEPI, PCEPILFE, PPIFIS |
| Labor | PAYEMS, UNRATE, CES0500000003, ICSA, CCSA, CIVPART, JTSJOL, JTSQUR, U6RATE |
| Activity | GDPC1, RSAFS, INDPRO, HOUST, PCEC96 |
| Survey expectations | MICH |
| Policy | DFF, DFEDTARU, DFEDTARL |
| Market and financial research only | T5YIE, T10YIE, DGS2, DGS10, NFCI, VIXCLS |

## Collection and recovery

Backfill [FRED observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) from 1990-01-01 or inception. Use native units, output type 1, real-time bounds 1776-07-04 through 9999-12-31 and pagination. Record earliest reliable vintage separately from earliest observation. A late archive start cannot establish earlier public knowledge.

For daily updates check [vintage dates](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html) since the last successful boundary with overlap. Initially refetch complete history for changed series to capture revisions to old periods and closed intervals. Periodically reconcile against full history. Never advance past missing pages. Bound retries with backoff for transient failures, respect provider limits and redact credentials from requests, exceptions and manifests.

Record source, sanitized parameters, timestamps, counts, checksums, coverage and input versions in the local run manifest. Record the code revision in validation evidence and attach it to each run when deploying scheduled collection. Serialize writers. Validate staged outputs before publishing a manifest and advancing checkpoints. Readers use the last successful manifest and pinned object versions. Replaying the same input must yield identical logical rows.

Schedule daily collection at 23:17 UTC with manual catch-up. Verify source availability separately from job success. Retry missing expected snapshots and distinguish holidays from outages. Keep provider data private and review retention, commercial use and redistribution terms before publication.
