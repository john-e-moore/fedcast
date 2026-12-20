# Fedcast technical specification

## Research objective

Fedcast helps researchers reconstruct what was known before an FOMC decision, compare market expectations with policy outcomes and investigate how the relevance of economic indicators changes over time. Start with a private research application. The [delivery checklist](milestones.md) defines when each capability becomes available.

Keep three kinds of evidence distinct in every view and report. Fed statements and minutes document the Committee’s stated reasoning. Futures prices imply market expectations. Model explanations describe relationships learned from data. A predictive association alone cannot establish why the Committee acted or identify the causal effect of a release.

## Forecast and research contracts

For each US trading day, estimate the distribution of target ranges at the next scheduled FOMC decision. Publish cut, hold and hike probabilities by comparing each range midpoint with the current midpoint. Keep the full distribution for later analysis. Flag changes in range width or policy regime for review.

| Model | Question | Target and unit of analysis |
| --- | --- | --- |
| A · Market expectations | How closely can macro and policy data reproduce market pricing? | Next-meeting FedWatch distribution at each trading day's verified cutoff |
| C · Policy decisions | Which conditions were associated with actual Fed actions, and how stable were those relationships? | Observed cut, hold or hike, once per eligible scheduled meeting |
| B · Release scenarios | How might expectations move following a release surprise? | Change in the same meeting's distribution across a defined intraday event window |

Build A first, then C, then B. Keep futures, FedWatch, market proxies and their derivatives out of A's initial features. Score A against actual decisions separately from its fit to market prices. For C, start with a simple regularized or ordered model using pre-decision macro and policy data. Compare with a simple policy rule or historical benchmark. Report emergency actions separately. For B, distinguish the first print relative to pre-release consensus from revisions to previous periods. Flag overlapping news and state the assumptions behind hypothetical inputs.

## Private research application

Start with a small local Streamlit application using Plotly and the existing DuckDB and Parquet data. Read pinned, validated inputs without triggering ingestion. Share replay, feature and evaluation logic with the CLI. Keep calculations out of UI callbacks where they would duplicate research logic.

- **Economic indicators** — Compare series, normalize to a selected base period and switch between levels, changes and growth rates where meaningful. Label units, frequency, transformations, seasonal adjustment and coverage. Overlay policy rates and, once available, meeting decisions.
- **Historical replay and revisions** — Select a cutoff, step through releases and compare the first reported, then-known and latest values. Label an earliest available vintage when the first print is unverified. Keep later evidence visibly separate from the historical view.
- **Data health** — Show the last successful publication, run failures, stale or missing observations, known release delays, quality warnings and vintage coverage. Expose the source and input version behind each observation.
- **Meetings and markets** — Connect each decision to the pre-meeting economy, policy history, changes in statement language, minutes and projections. Plot market expectations for a fixed meeting over time. Mark releases, missing snapshots and meeting transitions.
- **Features and models** — Trace a feature back to its transformation, source vintages and age. Select a historical forecast to compare it with market pricing, inspect its explanation and investigate errors against pricing and realized decisions separately.

## Pipeline monitoring

Milestone 2.6 keeps Streamlit on the researcher's machine. GitHub Actions continues to schedule and execute collection. The explorer reads workflow history and S3 publications. Keep scheduling, retries, writes and infrastructure administration outside the UI.

**Overview.** In connected mode, lead with the latest attempt, last confirmed publication, last successful audit and active research snapshot. Show timestamps with time zones and the age of each source check. A failed audit after publication must remain visible even if the pointer advanced. Distinguish an overdue schedule from unavailable workflow history. Keep offline Indicators, Revisions and Data health accessible without credentials.

**Run history.** Start with the last 14 days, newest on the right. Show scheduled and manual attempts separately, with filters for date, mode and status. Give each stage a text or symbol in addition to color. Use actual workflow step boundaries. Show combined collection and publication as one step where finer timing is unavailable. Selecting an attempt reveals its trigger, duration, code revision, failure location, audit result and link to GitHub. Keep selection and date context when navigating back.

**Evidence.** GitHub Actions supplies attempts and step outcomes. S3 supplies published data. Follow the current pointer and its previous-run chain. An uploaded run manifest alone does not prove publication. Record workflow run ID and attempt number in future publications, separate from archive and per-series run IDs. Leave unmatched history explicit. Never infer a match from time alone. Treat an audit-only run as a check of an existing publication.

**Series history.** Compare adjacent publications. Use per-series references to distinguish a refetch from a carried-forward file. Compare actual observations to distinguish new periods, revisions, removals and unchanged refetches. Show “comparison pending” when only metadata is available. Keep capture time, latest observation period, vintage date and publication time separate. Show before/after values and link to the selected series in the pinned research views. Preserve these identifiers for future forecast explanations.

**Access and recovery.** Use short-lived AWS credentials with read access limited to required archive objects and versions, plus read-only GitHub Actions access. Keep credentials server-side and out of logs. Refresh metadata independently from data downloads. Reuse unchanged versions in an ignored local cache, validate staged inputs against raw evidence and switch atomically. Keep the previous verified snapshot on failure. Label cached data and unknown audit status explicitly. Document setup, cache recovery, request and transfer costs, and any separately authorized permission changes.

## Explanation and reporting

For each historical prediction used in evaluation, retain the model version, training window, input snapshot, meeting, cutoff and horizon. Show how contributions from inflation, labor, activity, survey expectations, policy and timing move a documented reference prediction to the displayed probability. Account explicitly for any probability projection or normalization. Distinguish changes in inputs from changes in fitted parameters when comparing forecasts.

Compare standardized coefficients where applicable, local contributions, sensitivity to plausible input changes and the effect of removing feature groups and refitting on identical chronological folds. Show how estimates vary across time windows and policy regimes. Report uncertainty, correlated inputs, sample sizes in distinct meetings and periods with too little evidence for a comparison.

Build a private meeting report progressively. Show what was known, what markets priced, what the model estimated and why, what the Fed decided and communicated, and where the estimates fell short. Separate pre-decision evidence from subsequent releases and commentary. Link to original sources and a versioned model card covering target, inputs, training, benchmarks, performance, limitations and intended use. Restrict external reports to content cleared for the audience.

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

Defer hosted dashboards, authentication, live serving, automated client distribution, live release execution and the year-ahead path until justified.

Schedule daily collection at 23:17 UTC with manual catch-up. Verify source availability separately from job success. Retry missing expected snapshots and distinguish holidays from outages. Keep provider data private and review retention, commercial use and redistribution terms before publication.
