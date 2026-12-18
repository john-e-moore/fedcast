# Fedcast

Fedcast will estimate market-implied probabilities for the next FOMC decision from economic data available at the time. The first product is a daily nowcast. Conditional jobs and inflation scenarios follow.

**Status** — Fedcast supports local historical replay and [automated S3 collection](docs/collection.md).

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
