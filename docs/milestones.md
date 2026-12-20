# Delivery checklist

Work in order. Each numbered or lettered section is a separate delivery boundary. CME licensing research can proceed in parallel from 2.5. Check items only when verified. Record evidence in the milestone PR and link any follow-up. Mark missing live checks as pending. See the [specification](spec.md) for contracts.

<a id="milestone-1"></a>
## 1. Local historical archive

Requires a FRED key for live checks. Start with PAYEMS, UNRATE and CPILFESL before expanding to the registry.

- [x] Initialize uv, Python package, CLI, lockfile, pytest, linting and offline CI. Document setup and load the ignored root .env without overriding environment variables.
- [x] Implement the series registry, API pagination, throttling, retries, raw capture, normalization and DuckDB replay.
- [x] Test multiple pages, missing values, unavailable vintages, open ends, inclusive revision boundaries, partial failures, reruns and secret redaction with synthetic fixtures.
- [x] Run the full registry backfill. Report observation and vintage ranges, gaps, row counts, conflicts and unavailable series. Rebuild offline from raw files and compare results.
- [x] Replay June 11, 2024 end of day. Compare payrolls, unemployment and core CPI against independent single-date FRED queries and archived releases. Test a known revision on both sides of its boundary. Record any timing limitations.

[Validation evidence and coverage](m1-validation.md)

**Exit** — A fresh checkout can reproduce the local archive and replay with documented commands. No duplicate keys, overlapping intervals or unexplained mismatches remain.

## 2. Automated collection

Requires milestone 1, an AWS account, a GitHub repository and a FRED Actions secret.

- [x] Provision private, encrypted, versioned S3 with Terraform. Configure lifecycle rules for superseded objects without expiring referenced history. Scope GitHub OIDC trust to this repository and trusted ref or environment. Grant only required bucket permissions.
- [x] Add storage abstraction, validated publication, incremental updates, checkpoints and full reconciliation.
- [x] Add manual backfill, scheduled and manual ingestion, post-run validation, failure notifications and workflow concurrency controls. Keep PR tests offline and unprivileged.
- [x] Test a missed run, an old observation revision, a partial write and a repeated run. Compare incremental state to a fresh backfill. Verify recovery from a previous manifest.
- [x] Validate Terraform and review its plan. With deployment authorized, upload the archive and verify a manual run and a scheduled run against S3. Document recovery and expected costs.

[Live verification](m2-validation.md)

**Exit** — A failed run preserves the last good dataset. A subsequent run catches up without duplicates. Record run links and validation totals.

## 2.5. Private macroeconomic research application

Requires milestone 2. Time-box the first version to a few focused days using the existing archive. No CME access or new infrastructure is needed.

- [x] Document local startup. Build read-only Streamlit and Plotly views on shared replay logic. Test offline with synthetic data.
- [x] Compare indicators with rate overlays, units, transformations, normalization and source details.
- [x] Select a date and compare first prints, then-known values and latest revisions. Label unverified first prints and unavailable history.
- [x] Show publication status, last good manifest, failures, freshness, gaps and vintage coverage. Test a failed update with a readable prior publication.
- [x] Compare the UI with CLI replay for the [milestone 1 checks](m1-validation.md), including June 6–7 payroll revisions and the June 11–12, 2024 core CPI boundary.

**Exit** — Reconstruct June 11, advance one day, identify what changed and trace the values to the pinned archive. Future revisions cannot affect the earlier view.

[Local explorer verification](m2-5-validation.md)

## 2.6. S3 research data and pipeline monitoring

Requires 2.5. Keep the app local. Use the existing collector and GitHub Actions schedule. No CME access is needed. See the [monitoring design](spec.md#pipeline-monitoring).

- [x] Add a read-only S3 source alongside local mode. Display the active manifest, checkpoint and last sync. Verify pinned versions before switching research views. Keep the last verified copy usable offline.
- [x] Show recent GitHub Actions attempts, including retries, cancellations, audit-only runs and failures before publication. Connect attempts to confirmed S3 publications with explicit identifiers. Label missing evidence.
- [x] Build an Airflow-style grid with time across columns and workflow stages down rows. Select a run to inspect timing, audit results, source links and a second grid of series refreshes. Flag a missing scheduled run after a documented grace period.
- [x] Show which series were fetched, carried forward, revised or extended and when. Link each series to Indicators and Revisions for that publication. Keep pipeline status distinct from observation age and vintage gaps.
- [x] Polish navigation, typography, spacing, chart labels and status indicators across the explorer. Check browser layouts at laptop and wide desktop sizes, keyboard navigation and status labels without color.
- [x] Test synthetic histories offline, including a partial download, denied access, unchanged refetch, revision of an old period, failed audit after publication and a missing schedule. With authorized read access, reconcile a scheduled run and a manual run against Actions and S3, then compare a cached replay with the CLI. Record any unverified live cases.

**Exit** — From the overview, identify the latest attempt, the last verified data available for research and any failure or delay. Trace a refreshed series to the run and values that changed. Disconnect and reproduce the same historical view from the verified cache.

[Setup and live verification](monitoring.md)

## 3A. FOMC history and decision explorer

Planned after 2.6. Meeting collection itself can proceed independently of AWS monitoring and CME access.

- [x] Build [FOMC history](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) from 1990 where available, including emergency actions, announcements, effective dates, statements, minutes and projection release dates.
- [x] Preserve original documents and schedule changes. Add meeting selection, decision overlays, a previous-statement comparison and source links. Start the private meeting report with separate pre-decision and retrospective views.
- [x] Test rescheduling, surprise actions, unknown release times and delayed minutes. Check representative meetings against official records and report gaps.

**Exit** — Reconstruct a scheduled decision and an emergency action. Verify that later documents and surprise dates stay out of earlier information sets.

[Meeting archive verification and gaps](meetings.md)

## 3B. Market targets and expectations explorer

Requires 3A and licensed [CME FedWatch](https://www.cmegroup.com/market-data/market-data-api/fedwatch-api.html) access. Confirm terms before any separately authorized purchase.

- [ ] Verify coverage, cutoffs, bulk retrieval, local and S3 retention, model training, internal display, commercial derived outputs and client display rights.
- [ ] Backfill all available end-of-day distributions from 2015 where entitled. Add daily collection.
- [ ] Derive next-meeting labels. Test announcement-day rollover, holidays, schedule changes, emergency decisions and missing snapshots.
- [ ] Validate unique buckets, probabilities in [0, 1] and totals near one using a documented source rounding tolerance. Investigate gaps and sample-check against source records.
- [ ] Document options for timestamped consensus and intraday data, including coverage and licensing gaps. Defer purchasing and scenario modeling.
- [ ] Plot probabilities for a fixed meeting in the report. Mark releases, gaps and rollovers. Check a large repricing against source snapshots and flag other news that day.

**Exit** — Every eligible snapshot maps to one upcoming meeting with a validated distribution. Report excluded dates and reasons. Actual outcomes remain separate.

## 4A. Training data and feature explorer

Requires validated macro history and meeting targets from 3B.

- [ ] Build reproducible daily features for inflation, labor, activity and policy, including changes, rolling averages, data age and days to the next scheduled meeting. Provide single-date and full rebuild commands.
- [ ] Audit CPI and jobs release days, revisions and meeting transitions. Prove that changing future observations or labels cannot change earlier features. Reject prohibited market inputs.
- [ ] Inspect feature histories and missingness by group. Drill from a daily feature to its source values, vintage dates, transformation, age, cutoff and meeting.

**Exit** — Single-date and full builds agree for audited dates. A researcher can reproduce a feature and explain why it was available.

## 4B. Model A baseline and explanations

Requires 4A. Include explanations with the first baseline.

- [ ] Train a simple baseline against soft probability targets, such as multi-output ridge regression with projection onto the probability simplex. Compare with a training-only mean distribution.
- [ ] Use expanding chronological folds with disjoint meetings. Fit preprocessing on training data only. Report distribution error against FedWatch and separately score actual outcomes using multiclass Brier scores and calibration by horizon.
- [ ] Save data manifest, feature schema, code version, parameters, fold boundaries, forecasts and reproducible evaluation results. Document limitations and sample size by meeting.
- [ ] Compare held-out forecasts, market pricing and outcomes. Inspect large errors. Verify that grouped contributions plus the reference reconcile to displayed probabilities within a documented tolerance.
- [ ] Compare coefficients, local contributions, sensitivities and held-out performance after removing and refitting feature groups. Plot changes over time with uncertainty and correlated-input warnings.
- [ ] Complete the private meeting report and versioned model card in the [specification](spec.md#explanation-and-reporting). Walk through one accurate forecast and one large miss.

**Exit** — Rebuilding from pinned inputs reproduces forecasts within documented tolerance. Report weaknesses even if the baseline loses to the benchmark. No performance threshold is assumed.

## 5. Model C and changing policy regimes

Requires 4B. Study actual decisions separately from market expectations.

- [ ] Build one pre-decision row per eligible scheduled meeting. Document exclusions, emergency actions, historical policy frameworks and vintage gaps.
- [ ] Compare an interpretable decision model with a simple benchmark chronologically. Report uncertainty, class counts and distinct meetings by period.
- [ ] Plot factor relationships across documented regimes and windows. Inspect disagreements among Models A and C, market pricing and outcomes alongside the Fed's published reasoning.

**Exit** — Reproduce a cross-period comparison and a disagreement case. Identify conclusions that sparse samples, changing regimes or correlated indicators cannot support.

## 6. Model B and conditional release scenarios

Requires 5 and separately authorized timestamped data access.

- [ ] Align pre-release consensus, first prints, revisions and intraday snapshots around CPI and jobs releases. Exclude ambiguous timing and meeting changes. Flag overlapping events.
- [ ] Explore plausible surprises interactively. Compare predicted and observed probability changes on held-out events against a no-change benchmark, separately from levels.

**Exit** — Replay a release from timestamped evidence, show uncertainty and exclusions, and distinguish a hypothetical scenario from observed repricing.

## 7. Client-facing research and reporting

Requires 6 for the full research suite. Keep private reports available from earlier milestones.

- [ ] Prepare a plain-language meeting report with source dates, model versions, uncertainty, limitations and a clear separation between forecasts and hindsight.
- [ ] Check audience-specific rights for source material, charts and derived outputs. Test that restricted or unverified content is withheld.

**Exit** — A teammate can reproduce the report from pinned inputs and explain each claim. External distribution requires separate authorization.

Defer hosted dashboards, authentication, automated distribution, live release scheduling, API serving and the one-year path until justified.
