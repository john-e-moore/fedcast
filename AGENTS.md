# Working on Fedcast

Read [the specification](docs/spec.md) and [the checklist](docs/milestones.md). Implement only the requested milestone. If the user requests planning only, leave implementation and deployment untouched.

## Delivery

1. Inspect Git status and existing work. Preserve unrelated edits. Start from the current default branch for new work and use `codex/mN-description` branches.
2. Make small, coherent commits with tests. Separate independently reviewable changes into PRs when helpful. Keep setup and recovery instructions current.
3. Run the project's documented checks and the milestone's acceptance tests. Inspect the diff, fix failures and repeat. Document exact commands and results, including any skipped live checks.
4. When authorized to publish, push and open a draft PR using the template. Review changes and CI, address feedback, then mark ready. Merge only when authorized and required checks and reviews pass. Respect branch protection. Verify the merged revision and any post-merge jobs.
5. Update the checklist as evidence becomes available. Distinguish merged code from live verification. Report remaining blockers and stop at the requested milestone boundary.

## Data and credentials

- Never print, commit or overwrite local secrets. Redact API keys in URLs and errors. Use synthetic fixtures in Git and keep provider payloads, generated datasets, cloud state and model artifacts out of commits.
- Keep offline tests independent of network access. Test time boundaries, missing data, retries and idempotence. Validate against live sources where authorized. A mock-only pass cannot establish historical accuracy.
- Preserve raw evidence and prior successful publications. Do not silently replace missing vintages with current data or normalize away invalid provider records.
- Keep purchases, infrastructure deployment and external publication within the user's authorized scope. Continue independent work if a dependency is missing.
