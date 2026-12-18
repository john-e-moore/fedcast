# Fedcast

Fedcast will estimate market-implied probabilities for the next FOMC decision from economic data available at the time. The first product is a daily nowcast. Conditional jobs and inflation scenarios follow.

**Status** — Planning complete. No collector, cloud resources or scheduled jobs exist yet.

## Start here

1. Get a [FRED API key](https://fred.stlouisfed.org/docs/api/api_key.html). The same key covers ALFRED vintages.
2. On a fresh checkout, run `(umask 077; cp -n .env.example .env)`. Set `FRED_API_KEY` in the root `.env`. Never paste the key into chat or a PR.
3. Choose a [Codex model and milestone prompt](docs/model-guide.md). Start with [Milestone 1](docs/milestones.md#milestone-1). It runs locally without AWS or CME credentials.

The [technical specification](docs/spec.md) defines the data contracts and architecture. The [milestone checklist](docs/milestones.md) tracks delivery. [AGENTS.md](AGENTS.md) describes how to implement and verify changes.
