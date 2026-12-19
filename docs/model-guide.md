# Choosing a Codex model

**For milestone 2.5, use GPT-6.3 Astra with Medium reasoning effort.** The private explorer combines Streamlit and Plotly with existing replay logic. The key test is whether the charts show only what was known on the selected date. Medium is a good starting point for building the views and checking them against the CLI.

If the June 6–7 payroll revisions or June 11–12, 2024 core CPI boundary disagree with the [validated replay](m1-validation.md), switch to High for the investigation. For isolated chart styling or label changes, GPT-6.2 Sol at Medium is a reasonable alternative.

## Recommendations by milestone

These are project recommendations for the coding agent. Fedcast's daily pipeline needs no OpenAI API key or language model. See the [Codex model guide](https://developers.openai.com/codex/models/) and your model picker for available settings.

| [Milestone](milestones.md) | Model | Effort | What to check |
| --- | --- | --- | --- |
| 1. Local archive | GPT-6.2 Sol | Medium | Pagination, missing vintages and inclusive revision boundaries |
| 2. Automated collection | GPT-6.3 Astra | Medium | AWS permissions, publication failures and recovery |
| **2.5. Private macroeconomic research application** | **GPT-6.3 Astra** | **Medium** | Read-only access, chart and CLI agreement, revisions and stale data |
| 3A. FOMC history and decision explorer | GPT-6.3 Astra | Medium | Schedule changes, surprise actions and when documents became public |
| 3B. Market targets and expectations explorer | GPT-6.3 Astra | High | Snapshot cutoffs, meeting rollovers and distribution validation |
| 4A. Training data and feature explorer | GPT-6.3 Astra | High | Feature provenance, future data leakage and reproducible rebuilds |
| 4B. Model A baseline and explanations | GPT-6.3 Astra | High | Meeting-disjoint evaluation, soft targets and contributions that reconcile to probabilities |
| 5. Model C and changing policy regimes | GPT-6.3 Astra | High | Independent meeting counts, regime comparisons and uncertainty |
| 6. Model B and conditional release scenarios | GPT-6.3 Astra | High | Consensus timing, overlapping news and same-meeting event windows |
| 7. Client-facing research and reporting | GPT-6.3 Astra | Medium | Reproducible claims, hindsight labels and audience-specific display rights |

## Kickoff prompt

Replace N with one exact milestone ID, such as `2.5`, `3A` or `4B`. Sending this prompt authorizes GitHub publication and merging for that milestone.

> Complete milestone N only. Read AGENTS.md, docs/spec.md and docs/milestones.md. Create codex/ branches, commit in logical chunks, push, open PRs, review the diffs, repair failures and merge when required checks and applicable acceptance tests pass. Continue through verification and update the checklist with evidence. Do not bypass branch protection. Report PR links, tests, data coverage, unresolved issues and anything that still requires my access. Stop before the next milestone.

Milestones 2.5 and 3A can proceed without CME access. For 3B, confirm licensing and provide credentials through a secret store. Never include secret values in a prompt. Purchases, deployments and client distribution require separate authorization.
