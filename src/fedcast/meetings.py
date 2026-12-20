"""Two distinct views of a meeting: contemporary evidence and retrospective review."""

import os
import re
from datetime import date, timedelta
from difflib import unified_diff
from pathlib import Path

import streamlit as st

from fedcast.archive import replay_versions
from fedcast.fomc import ET, load, schedule_at, visible
from fedcast.labels import series_label

PATH = (
    Path(os.environ.get("FEDCAST_FOMC_DIR", "data"))
    / "normalized/fomc/meetings.parquet"
)


@st.cache_data(show_spinner=False)
def archive(path, modified):
    return load(path)


def history():
    return archive(PATH, PATH.stat().st_mtime_ns)


def overlay(fig, start, cutoff):
    if not PATH.exists() or not st.checkbox("Mark announced FOMC decisions"):
        return
    rows, _, _ = history()
    shapes = []
    for r in rows:
        day = r["statement_date"]
        if r["decision"] and day and start <= day <= cutoff:
            shapes.append(
                dict(
                    type="line",
                    xref="x",
                    yref="paper",
                    x0=day,
                    x1=day,
                    y0=0,
                    y1=1,
                    line=dict(
                        width=1,
                        dash="dot",
                        color={"Cut": "#187958", "Hold": "#8795aa", "Hike": "#b04532"}[
                            r["decision"]
                        ],
                    ),
                )
            )
    fig.update_layout(shapes=shapes)
    st.caption(
        "Announcement dates · Green cuts, gray holds, red hikes. Only dated statements are marked."
    )
    with st.expander("Decisions in view"):
        st.dataframe(
            [
                {
                    "Announcement": r["statement_date"],
                    "Decision": r["decision"],
                    "Meeting": r["meeting_id"],
                }
                for r in rows
                if r["decision"]
                and r["statement_date"]
                and start <= r["statement_date"] <= cutoff
            ],
            hide_index=True,
        )


def economy(root, states, day, checked):
    st.subheader(f"Economy · {day} close")
    values = []
    for key in ("PAYEMS", "UNRATE", "CPILFESL", "PCEPILFE", "DFF"):
        if key not in states:
            continue
        state = states[key]
        checked(state)
        rows = replay_versions(root, state, day)
        if rows:
            period, value, vintage = rows[-1]
            values.append(
                {
                    "Series": series_label(state),
                    "Period": period,
                    "Value": value,
                    "Units": state["registry"]["units"],
                    "Vintage": vintage,
                }
            )
    if values:
        st.dataframe(
            values,
            hide_index=True,
            column_config={
                "Series": st.column_config.TextColumn(width=350, pinned=True)
            },
        )
        st.caption(
            "Core indexes exclude food and energy. The consumer spending price index measures personal consumption expenditures (PCE)."
        )
    else:
        st.info("No covered vintages at this cutoff.")


def bounds(row, prefix):
    low, high = row[prefix + "_low"], row[prefix + "_high"]
    if low is None:
        return "Unknown"
    return f"{low:g}%" if low == high else f"{low:g}–{high:g}%"


def published(row, kind):
    stamp = row[kind + "_at"]
    if stamp:
        return stamp.astimezone(ET).strftime("%b %d, %Y · %H:%M %Z")
    return str(row[kind + "_date"] or "Date unknown") + " · time unknown"


def report(root, states, last, checked):
    st.title("FOMC meetings")
    if not PATH.exists():
        st.info("Build the meeting archive with uv run --locked python -m fedcast.fomc")
        return
    rows, versions, capture = history()
    st.caption(f"Board of Governors · Eastern time · Capture {capture}")
    mode = st.radio("Evidence", ["As known then", "Retrospective"], horizontal=True)
    if mode == "As known then":
        day = st.date_input(
            "Information available by end of day",
            min(last, date(2024, 6, 11)),
            min_value=date(1990, 1, 1),
            max_value=last,
        )
        schedule = schedule_at(versions, day)
        if schedule:
            next_day = next(iter(schedule))
            st.subheader(f"Next published decision date · {next_day}")
            st.markdown(f"[Dated schedule]({schedule[next_day]}) · Tentative")
        else:
            st.info("No future decision date supported by archived schedule evidence.")
        economy(root, states, day, checked)
        st.subheader("Public releases")
        docs = [
            {"Released": r[k + "_date"], "Document": k.title(), "Source": r[k]}
            for r in rows
            for k in ("statement", "minutes", "projections", "implementation")
            if r[k] and visible(r, k, day)
        ]
        st.dataframe(
            sorted(docs, key=lambda d: d["Released"], reverse=True)[:20],
            column_config={"Source": st.column_config.LinkColumn()},
            hide_index=True,
        )
        return
    st.caption(
        "Includes later documents and outcomes. Dates without prior schedule evidence are historical only."
    )
    years = sorted({r["end"].year for r in rows}, reverse=True)
    year = st.selectbox("Year", years, index=years.index(2024) if 2024 in years else 0)
    options = [r for r in rows if r["end"].year == year]
    row = st.selectbox(
        "Meeting or action",
        options,
        format_func=lambda r: (
            f"{r['end']} · {r['status']} · {r['decision'] or 'No classified decision'}"
        ),
    )
    st.subheader(f"{row['status']} · {row['start'] or row['end']} to {row['end']}")
    cols = st.columns(3)
    cols[0].metric("Prior target", bounds(row, "old"))
    cols[1].metric("Outcome", row["decision"] or "Unknown")
    cols[2].metric("New target", bounds(row, "new"))
    st.write(
        f"Announcement · {published(row, 'statement')}  |  Effective · {row['effective_date'] or 'Unknown'} (time unknown)"
    )
    st.markdown(
        " · ".join(
            f"[{title}]({row[k]})"
            for k, title in [
                ("calendar", "Historical record"),
                ("schedule_source", "Advance schedule"),
                ("rate_source", "Target history"),
                ("conference", "Release evidence"),
            ]
            if row[k]
        )
    )
    if not row["schedule_source"]:
        st.caption("No verified advance decision date for this event.")
    for k in ("statement", "implementation", "projections", "minutes"):
        if row[k]:
            st.markdown(f"[{k.title()}]({row[k]}) · {published(row, k)}")
    if row["statement_text"]:
        prev = [
            r
            for r in rows
            if r["statement_text"]
            and r["decision"]
            and r["statement_date"] < row["statement_date"]
        ]
        if prev:
            prior = prev[-1]
            st.subheader("Statement changes")
            st.markdown(
                f"Compared with [the previous policy statement]({prior['statement']}) · {prior['statement_date']}"
            )

            def sentences(r):
                return re.split(r"(?<=[.!?])\s+", r["statement_text"])

            diff = list(unified_diff(sentences(prior), sentences(row), lineterm=""))
            st.code("\n".join(diff) or "No text changes", language="diff")
        with st.expander("Full extracted text"):
            st.text(row["statement_text"])
    before = (row["statement_date"] or row["end"]) - timedelta(days=1)
    if before <= last and row["status"] != "Cancelled":
        st.caption(
            "Prior-day replay excludes same-day releases. This historical selection does not imply advance notice."
        )
        economy(root, states, before, checked)
