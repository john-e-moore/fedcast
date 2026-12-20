# Meeting history and point-in-time research

Run the [explorer](../README.md#private-explorer) with a local FRED archive or verified S3 cache. The meeting archive is independent and local. It requires no API key. Run one collector at a time from the repository root.

```bash
uv sync --locked
uv run --locked python -m fedcast.fomc
```

Each new run prints a unique capture ID. The collector stores original HTML and PDF bytes under `data/raw/fomc/<capture>/` with a URL, retrieval time and SHA-256 index. It prefers HTML when the same release is offered in two formats. Keep these files private and retain earlier captures. Retry an interrupted download with `--capture ID`. Omit that option to refresh the indexes in a new capture. The command validates the evidence and replaces `data/normalized/fomc/meetings.parquet` atomically after successful readback. Its metadata includes the source capture ID and dated calendar versions.

For recovery run `uv run --locked python -m fedcast.fomc --offline --capture ID` with a previously successful ID. This verifies checksums and republishes that snapshot without network requests. Preserve a damaged capture for diagnosis and use a fresh ID for a replacement. For a separate directory pass `--data-dir PATH` and set `FEDCAST_FOMC_DIR` to the same path before launching Streamlit.

## Reading a report

- **As known then** uses the selected day's close. The next date comes only from dated advance announcements. Future emergency meetings cannot enter this list. The latest 20 public releases use documented release dates. Unknown dates are withheld. Intraday checks require a verified time for same-day releases.
- **Retrospective** includes subsequent documents, rates and an extracted text comparison with the previous classified policy statement. Use the source links for original formatting. The macro table uses the day before announcement and excludes same-day releases. For undated announcements the reference is the day before the event. The date selection itself carries hindsight.
- **Indicators** marks dated policy announcements through the selected cutoff. These markers describe outcomes. They cannot establish a causal effect on the selected series.

## Verification on December 20, 2026

Capture `m3a` used 846 source records. The [Board calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) and historical pages beginning in [1990](https://www.federalreserve.gov/monetarypolicy/fomchistorical1990.htm) yielded 377 events including calls, votes, a cancellation and future calendar entries. Ten additional effective dates from the [target tables](https://www.federalreserve.gov/monetarypolicy/openmarket.htm) and [historical archive](https://www.federalreserve.gov/monetarypolicy/openmarket_archive.htm) have no matched meeting. They remain separate records.

Of 387 records, 58 are cuts, 53 hikes and 149 holds. The other 127 remain unclassified. The collector matches target changes on announcement day or the next day, or on the event date where announcement evidence is absent. It checks levels against the published move and reconstructs the first prior target from the July 1990 decrease. It infers a hold only for a scheduled statement without a matched change. A call alone does not establish a policy action.

| Case | Reconstructed evidence |
| --- | --- |
| [June 12, 2024](https://www.federalreserve.gov/newsevents/pressreleases/monetary20240612a.htm) | The [2023 schedule](https://www.federalreserve.gov/newsevents/pressreleases/monetary20230623a.htm) supported June 12 as of June 11. Hold at 5.25–5.50%, 14:00 EDT. [Implementation](https://www.federalreserve.gov/newsevents/pressreleases/monetary20240612a1.htm) effective June 13. [Projections and minutes](https://www.federalreserve.gov/monetarypolicy/fomcpresconf20240612.htm) released June 12 and July 3 respectively. |
| [March 15, 2020](https://www.federalreserve.gov/newsevents/pressreleases/monetary20200315a.htm) | March 14 still pointed to March 18. The Sunday 17:00 EDT announcement cut 1–1.25% to 0–0.25%, effective March 16. The [press conference](https://www.federalreserve.gov/mediacenter/files/FOMCpresconf20200315.pdf) superseded the scheduled meeting. The next scheduled decision became April 29. Minutes arrived April 8. |
| [March 2, 2020](https://www.federalreserve.gov/monetarypolicy/fomchistorical2020.htm) | The statement appeared March 3. The corrected target table records March 4 as effective. Minutes are included with March 15. |
| [2012 revision](https://www.federalreserve.gov/newsevents/pressreleases/monetary20120516b.htm) | The July 31 date changed to August 1 only from the May 16 schedule revision onward. |

### Limitations

Advance schedule evidence covers selected releases for 2012–27. Earlier calendar labels are retrospective. The list of dated sources in `fomc.py` needs extending when the Board publishes new schedules or changes. The current calendar alone cannot establish earlier knowledge. The October 2027 strategy discussion is excluded from the [revised decision schedule](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm).

There are 252 statement or announcement links, 116 with times. Of 304 minutes associations, 274 have dated releases. The archive includes 63 dated projection releases and 89 implementation links. Earlier standalone projection materials are incomplete. Effective dates are available on 168 records. Exact effective instants remain unknown. Current Board pages can reflect corrections made after original publication. Original bytes here represent the capture date.

### Reproduction

The implementation at `f82b4b9` passed these checks. The capture ID below is local to the validation machine. Substitute your own after collection.

```bash
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest
uv run --locked python -m fedcast.fomc --capture m3a --offline
uv run --locked python scripts/check_meetings.py
```

All 31 offline tests passed. Two offline builds of the same source capture produced identical Parquet bytes. The acceptance script checked historical boundaries and both report modes. Chromium rendered the indicator overlay, public release list and retrospective comparison. No external deployment or market data calls were involved.
