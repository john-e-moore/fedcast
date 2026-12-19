# Milestone 2.5 verification

The [local explorer](../README.md#private-explorer) was tested with the 29-series milestone 1 archive, manifest `ba8ea779f9ce44e99d07e5b0f1d930ef`. Run from the repository root with the full archive in `data/` and FEDCAST_DATA_DIR unset.

```bash
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest
uv run --locked fedcast validate
uv run --locked python scripts/check_explorer.py
```

Lint and formatting passed. All 21 offline tests passed, including synthetic future revisions, missing periods, zero bases, corrupted files, staleness and a failed update followed by a successful publication while the session stayed pinned. Validation rebuilt the local archive from checksummed raw evidence.

Streamlit AppTest compared all 4,951 displayed period/value pairs with CLI replay across PAYEMS, UNRATE and CPILFESL. All matched.

| Cutoff in 2024 | Rows | Boundary evidence |
| --- | ---: | --- |
| June 6 | 1,236 | April payrolls 158,286 thousand |
| June 7 | 1,238 | April revised to 158,271 thousand, May 158,543 thousand |
| June 11 | 1,238 | May unemployment 4.0%, April core CPI 317.622 |
| June 12 | 1,239 | May core CPI 318.140 first visible |

The script advances both boundaries with Next and exercises the DFF overlay, revisions and data health. A local Chromium smoke test also rendered Plotly, switched to growth and opened both other views.

The CLI and app share a replay query. Independent provider and release evidence comes from [milestone 1](m1-validation.md). No new live provider calls or cloud operations were needed. Daily vintages do not establish intraday publication times. Observation age is a freshness heuristic. The archive does not include a release calendar to confirm delays.
