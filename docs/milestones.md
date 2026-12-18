# Delivery checklist

Work in order. Check items only when verified. Record evidence in the milestone PR and link any follow-up. Mark missing live checks as pending. See the [specification](spec.md) for contracts.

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
- [ ] Validate Terraform and review its plan. With deployment authorized, upload the archive and verify a manual run and a scheduled run against S3. Document recovery and expected costs.

[Live verification](m2-validation.md)

**Exit** — A failed run preserves the last good dataset. A subsequent run catches up without duplicates. Record run links and validation totals.

## 3. Market targets and meeting history

Requires milestone 2 and licensed [CME FedWatch](https://www.cmegroup.com/market-data/market-data-api/fedwatch-api.html) access. The meeting archive can proceed independently.

- [ ] Confirm historical coverage, cutoff definitions and usage rights. Backfill all available end-of-day distributions from 2015 where entitled. Add daily collection.
- [ ] Build [FOMC history](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) from 1990 where available, including emergency actions, announcements, effective dates, statements, minutes and projection release dates.
- [ ] Derive next-meeting labels. Test announcement-day rollover, holidays, schedule changes, emergency decisions and missing snapshots.
- [ ] Validate unique buckets, probabilities in [0, 1] and totals near one using a documented source rounding tolerance. Investigate gaps and sample-check against source records.
- [ ] Document options for timestamped consensus and intraday data, including coverage and licensing gaps. Defer purchasing and scenario modeling.

**Exit** — Every eligible snapshot maps to one upcoming meeting with a validated distribution. Report excluded dates and reasons. Actual outcomes remain separate.

## 4. Training data and baseline

Requires validated macro history and meeting targets.

- [ ] Build reproducible daily features for inflation, labor, activity and policy, including changes, rolling averages, data age and days to the next scheduled meeting. Provide single-date and full rebuild commands.
- [ ] Audit CPI and jobs release days, revisions and meeting transitions. Prove that changing future observations or labels cannot change earlier features. Reject prohibited market inputs.
- [ ] Train a simple baseline against soft probability targets, such as multi-output ridge regression with projection onto the probability simplex. Compare with a training-only mean distribution.
- [ ] Use expanding chronological folds with disjoint meetings. Fit preprocessing on training data only. Report distribution error against FedWatch and separately score actual outcomes using multiclass Brier scores and calibration by horizon.
- [ ] Save data manifest, feature schema, code version, parameters, fold boundaries, forecasts and reproducible evaluation results. Document limitations and sample size by meeting.

**Exit** — Rebuilding from pinned inputs reproduces forecasts within documented tolerance. Report weaknesses even if the baseline loses to the benchmark. No performance threshold is assumed.

## Later work

For conditional scenarios, collect pre-release consensus, first prints and revisions, then align intraday probability snapshots around CPI and jobs releases. Evaluate changes separately from levels. Defer live release scheduling, API serving, communications features and the one-year path until justified.
