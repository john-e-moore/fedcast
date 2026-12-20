# Fedcast

Fedcast will estimate market-implied probabilities for the next FOMC decision from economic data available at the time. The first product is a daily nowcast. Conditional jobs and inflation scenarios follow.

**Status** — Fedcast supports a [private explorer](#private-explorer), local historical replay and [automated S3 collection](docs/collection.md).

## Private explorer

With an existing local archive, run this from the repository root. For a new archive, follow [Start here](#start-here) first.

```bash
uv run --locked streamlit run src/fedcast/explorer.py --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

Open [the local app](http://127.0.0.1:8501) and stop it with Ctrl+C. The app verifies selected series against raw files on first use. Each session reads one local manifest until you select **Reload publication**. To use a [recovered archive](docs/collection.md), set `FEDCAST_DATA_DIR` to its directory before launch. The app never runs ingestion. [Pipeline monitoring](docs/monitoring.md) adds optional read-only S3 and GitHub connections.

Open **Overview** and select **Refresh S3 history**, then **Refresh GitHub runs**. Verify a publication to use its data or select **S3 cache** to reopen the last verified snapshot offline. In **Pipelines**, select a run and expand **Series across publications** to compare refresh activity. See [setup, permissions and recovery](docs/monitoring.md).

Choose up to four indicators. Set **As of** to June 11, 2024 with an earlier start date, then press **Next** to see May core CPI arrive. Use **Change** for differences from the preceding calendar period and **Growth** for relative changes. The optional DFF overlay stays in percent. Expand a table to trace observations to their vintage and series run.

**Revisions** includes hindsight. Earliest available values may already include revisions. **Data health** describes the whole local publication, independent of the historical cutoff. Local capture failures leave a best-effort timestamp and run ID under `metadata/failures/`. Older failures, interrupted processes and remote jobs may be absent. See [verification and limitations](docs/m2-5-validation.md).

## FOMC meetings

From the repository root, run `uv run --locked python -m fedcast.fomc` to collect Board calendars, policy documents and target history. The command prints a capture ID for recovery and offline replay. Allow several minutes for the initial download. The app reads these local files with either macro data source.

In **Meetings**, use **As known then** to explore a historical cutoff or **Retrospective** to compare an announcement with the prior policy statement. In **Indicators**, enable **Mark announced FOMC decisions**. See [meeting sources, recovery and verification](docs/meetings.md).

## Start here

1. Get a [FRED API key](https://fred.stlouisfed.org/docs/api/api_key.html). The same key covers ALFRED vintages.
2. On a fresh checkout, run `(umask 077; cp -n .env.example .env)`. Set `FRED_API_KEY` in the root `.env`. Never paste the key into chat or a PR.
3. Install [uv](https://docs.astral.sh/uv/) and use Python 3.10 or newer on Linux or macOS. The archive uses file locking. On Windows, run it in WSL.

```bash
uv sync --locked
uv run --locked fedcast backfill --series PAYEMS --series UNRATE --series CPILFESL
uv run --locked fedcast backfill --source fred
uv run --locked fedcast validate
uv run --locked fedcast validate --as-of 2024-06-11 --series PAYEMS --series UNRATE --series CPILFESL
uv run --locked fedcast replay --as-of 2024-06-11 --series PAYEMS
```

Backfill captures native observations and all available versions for observation periods starting in 1990. Validate rebuilds from checksummed raw pages and compares every row with Parquet. Adding `--as-of` also calls the FRED API to reconcile a date's numeric values. Replay returns ordered observation dates and values for an end-of-day vintage. Run from the repo root. Use `fedcast --data-dir PATH ...` for a separate archive.

The collector writes to ignored `data/`. The current manifest points to immutable files for each series. A run publishes the new manifest after all selected series validate. If a run fails, rerun the same command. The previous manifest stays readable and partial captures remain available for diagnosis. Keep `data/` local and private.

Run `uv run --locked ruff check`, `uv run --locked ruff format --check` and `uv run --locked pytest` for offline checks.

See the [Codex model guide](docs/model-guide.md) for prompts to kick off future milestones.

The [technical specification](docs/spec.md) defines the data contracts and architecture. The [milestone checklist](docs/milestones.md) tracks delivery. [AGENTS.md](AGENTS.md) describes how to implement and verify changes.
