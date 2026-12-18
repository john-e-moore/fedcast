# Choosing a Codex model

These recommendations cover the coding agent running each milestone. Fedcast's daily pipeline needs no OpenAI API key or language model.

| Milestone | Suggested model and effort | Reason |
| --- | --- | --- |
| 1. Local archive | GPT-6.2 Sol Medium | Most work is Python plumbing and fixture tests. Use Astra for a second look if vintage boundaries disagree. |
| 2. Automation | GPT-6.3 Astra Medium | Trace IAM, workflow permissions and failure recovery across GitHub and AWS. |
| 3. Market targets | GPT-6.3 Astra Medium | Resolve source semantics, meeting rollovers and ambiguous timestamps. |
| 4. Baseline | GPT-6.3 Astra Pro if available, otherwise Medium | Spend the most reasoning effort on leakage, soft targets and evaluation design. |

For one setting throughout, choose GPT-6.3 Astra Medium. For a lower-cost pass use Sol Medium and reserve Astra for unresolved validation failures. These are project judgments. Check the [Codex model guide](https://developers.openai.com/codex/models/) and your picker for available settings. Persistent mode can help with multi-stage work when available.

## Kickoff prompt

Replace N with one milestone number. The prompt explicitly authorizes GitHub publication and merging for that milestone when you send it.

> Complete milestone N only. Read AGENTS.md, docs/spec.md and docs/milestones.md. Create codex/ branches, commit in logical chunks, push, open PRs, review the diffs, repair failures and merge when required checks and applicable acceptance tests pass. Continue through verification and update the checklist with evidence. Do not bypass branch protection. Report PR links, tests, data coverage, unresolved issues and anything that still requires my access. Stop before the next milestone.

For milestone 2, specify the AWS account, region and permitted deployment scope when ready to provision resources. For milestone 3, provide credentials through a secret store. Never include secret values in a prompt.
