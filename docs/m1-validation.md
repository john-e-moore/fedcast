# Milestone 1 validation

## Reproduce the checks

```bash
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest
uv run --locked fedcast backfill --source fred
uv run --locked fedcast validate
uv run --locked fedcast validate --as-of 2024-06-11 --series PAYEMS --series UNRATE --series CPILFESL
uv run --locked fedcast validate --as-of 2024-06-06 --series PAYEMS
uv run --locked fedcast validate --as-of 2024-06-07 --series PAYEMS
uv run --locked fedcast validate --as-of 2024-06-12 --series CPILFESL
```

Offline verification passed in a fresh checkout on Python 3.10 with the locked dependencies. All 14 tests passed, including pagination, vintage windows, missing values, reruns, interrupted writes, replay boundaries and credential redaction. Ruff lint and formatting checks passed.

## Historical replay

The June 11, 2024 end-of-day replay matched 1,238 numeric values from separate single-date FRED queries across PAYEMS, UNRATE and CPILFESL. Both sides had zero null rows for those snapshots. The final backfill also matched 1,796 NFCI values at the same cutoff.

| Check | Archive result | Source |
| --- | --- | --- |
| May payrolls at June 11 cutoff | 158,543 thousand. Up 272 thousand from the revised April level. | [June 7 BLS employment report](https://www.bls.gov/news.release/archives/empsit_06072024.htm) |
| May unemployment at June 11 cutoff | 4.0% | [June 7 BLS employment report](https://www.bls.gov/news.release/archives/empsit_06072024.htm) |
| Latest core CPI at June 11 cutoff | April index 317.622. Up 0.3% from March after rounding. | [May 15 BLS CPI report](https://www.bls.gov/news.release/archives/cpi_05152024.htm) |
| CPI release boundary | May core index 318.140 first appears June 12. | [June 12 BLS CPI report](https://www.bls.gov/news.release/archives/cpi_06122024.htm) |
| Payroll revision boundary | April level was 158,286 thousand June 6 and 158,271 thousand June 7. With the March revision, the April gain changed from 175 to 165 thousand. | [May 3 BLS employment report](https://www.bls.gov/news.release/archives/empsit_05032024.htm), [June 7 BLS employment report](https://www.bls.gov/news.release/archives/empsit_06072024.htm) |

A vintage date supports daily replay. Intraday modeling requires official release times and market snapshots with verified cutoffs.

## Large-series replay

The broad DFF request exceeded FRED's 2,000-vintage JSON limit. The collector looked up the actual vintage dates and split on 2012-01-12, 2018-03-05 and 2024-03-08, sharing the boundary day between requests. Independent single-date FRED queries matched all nine DFF snapshots for each boundary and its adjacent days. There were 92,454 numeric comparisons and no null differences. The 10,000-row and 100,000-row pagination runs produced identical values and vintage intervals across all 13,526 DFF versions.

## Full archive coverage

The live backfill collected **729,985 validated observation versions across 29 series**. The offline rebuild from checksummed raw pages reproduced every Parquet row and all coverage counts. The local manifest ID is `ba8ea779f9ce44e99d07e5b0f1d930ef`. The run used collector revision `b8239fe`.

The first vintage is the earliest archive date in the collected data. Observation periods predating that date may only be available in later snapshots. Nulls represent FRED's explicit missing markers. Observation gaps count longer-than-four-day daily breaks, longer-than-seven-day weekly breaks, and missing monthly or quarterly periods. The daily heuristic includes some market closures. Vintage gaps count uncovered days between versions of the same observation.

| Series | Versions | First observation | Last observation | First vintage | Latest version start | Null versions | Observation gaps | Vintage gaps |
| --- | ---: | --- | --- | --- | --- | ---: | ---: | ---: |
| `CPIAUCSL` | 2091 | 1990-01-01 | 2026-11-01 | 1990-02-21 | 2026-12-10 | 30 | 0 | 0 |
| `CPILFESL` | 1831 | 1990-01-01 | 2026-11-01 | 1996-12-12 | 2026-12-10 | 1 | 0 | 0 |
| `PCEPI` | 4876 | 1990-01-01 | 2026-10-01 | 2000-08-01 | 2026-11-25 | 219 | 0 | 0 |
| `PCEPILFE` | 4868 | 1990-01-01 | 2026-10-01 | 2000-08-01 | 2026-11-25 | 219 | 0 | 0 |
| `PPIFIS` | 817 | 2009-11-01 | 2026-11-01 | 2014-02-19 | 2026-12-15 | 0 | 0 | 0 |
| `PAYEMS` | 6433 | 1990-01-01 | 2026-11-01 | 1990-02-02 | 2026-12-04 | 0 | 0 | 0 |
| `UNRATE` | 869 | 1990-01-01 | 2026-11-01 | 1990-02-02 | 2026-12-04 | 1 | 0 | 0 |
| `CES0500000003` | 1592 | 2006-03-01 | 2026-11-01 | 2011-03-04 | 2026-12-04 | 36 | 0 | 0 |
| `ICSA` | 6618 | 1990-01-06 | 2026-12-12 | 2009-05-28 | 2026-12-17 | 2 | 0 | 0 |
| `CCSA` | 7195 | 1990-01-06 | 2026-12-05 | 2009-09-10 | 2026-12-17 | 0 | 0 | 0 |
| `CIVPART` | 824 | 1990-01-01 | 2026-11-01 | 1997-02-07 | 2026-12-04 | 1 | 0 | 0 |
| `JTSJOL` | 2154 | 2000-12-01 | 2026-10-01 | 2010-08-11 | 2026-12-01 | 0 | 0 | 0 |
| `JTSQUR` | 705 | 2000-12-01 | 2026-10-01 | 2010-08-11 | 2026-12-01 | 0 | 0 | 0 |
| `U6RATE` | 729 | 1994-01-01 | 2026-11-01 | 2011-03-04 | 2026-12-04 | 1 | 0 | 0 |
| `GDPC1` | 1825 | 1990-01-01 | 2026-07-01 | 1991-12-04 | 2026-11-25 | 17 | 0 | 0 |
| `RSAFS` | 5576 | 1992-01-01 | 2026-11-01 | 2001-06-13 | 2026-12-16 | 0 | 0 | 0 |
| `INDPRO` | 9883 | 1990-01-01 | 2026-11-01 | 1990-02-16 | 2026-12-16 | 0 | 0 | 0 |
| `HOUST` | 2504 | 1990-01-01 | 2026-11-01 | 1990-02-15 | 2026-12-17 | 0 | 0 | 0 |
| `PCEC96` | 5070 | 1990-01-01 | 2026-10-01 | 1990-03-01 | 2026-11-25 | 387 | 0 | 0 |
| `MICH` | 447 | 1990-01-01 | 2026-11-01 | 1999-02-26 | 2026-11-20 | 0 | 0 | 0 |
| `DFF` | 13526 | 1990-01-01 | 2026-12-17 | 2005-06-28 | 2026-12-18 | 0 | 0 | 0 |
| `DFEDTARU` | 6577 | 2008-12-16 | 2026-12-18 | 2008-12-17 | 2026-12-18 | 0 | 0 | 0 |
| `DFEDTARL` | 6577 | 2008-12-16 | 2026-12-18 | 2008-12-17 | 2026-12-18 | 0 | 0 | 0 |
| `T5YIE` | 6254 | 2003-01-02 | 2026-12-18 | 2014-01-27 | 2026-12-18 | 257 | 0 | 0 |
| `T10YIE` | 6254 | 2003-01-02 | 2026-12-18 | 2014-01-27 | 2026-12-18 | 257 | 0 | 0 |
| `DGS2` | 9650 | 1990-01-01 | 2026-12-17 | 2005-06-28 | 2026-12-18 | 400 | 0 | 0 |
| `DGS10` | 9649 | 1990-01-01 | 2026-12-17 | 2005-06-28 | 2026-12-18 | 399 | 0 | 0 |
| `NFCI` | 594922 | 1990-01-05 | 2026-12-11 | 2011-05-25 | 2026-12-16 | 0 | 0 | 0 |
| `VIXCLS` | 9669 | 1990-01-02 | 2026-12-17 | 2010-11-22 | 2026-12-17 | 305 | 0 | 0 |
