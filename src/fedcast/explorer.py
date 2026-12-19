"""Local Streamlit entry point. Run from the repository root."""

import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from polars.exceptions import PolarsError

from fedcast.archive import manifest, verify
from fedcast.fred import FredError
from fedcast.research import failures, health, revisions, series_view

ROOT = Path(os.getenv("FEDCAST_DATA_DIR", "data"))
COLORS = ["#00796B", "#2858A7", "#974B89", "#AA5500"]


@st.cache_data(show_spinner=False)
def validate(root, state, signature):
    return verify(root, state) == state["profile"]


def checked(state):
    files = [
        state["parquet"],
        state["metadata_path"],
        *[p["path"] for p in state["pages"]],
    ]
    signature = [(ROOT / name).stat().st_mtime_ns for name in files]
    if not validate(ROOT.resolve(), state, signature):
        raise FredError("Profile mismatch")


def step(delta):
    st.session_state.cutoff += timedelta(days=delta)


def status(snapshot):
    st.subheader("Local publication")
    st.code(snapshot["run_id"])
    st.write(
        "Last successful check", snapshot.get("checked_at") or snapshot["finished_at"]
    )
    failed = failures(ROOT)
    if failed:
        st.warning(
            f"Last recorded local failure · {failed[0]['failed_at']} · {failed[0]['run_id']}"
        )
    else:
        st.caption(
            "No recorded local failures. Cloud jobs and older unlogged attempts are unknown."
        )
    rows = health(ROOT, snapshot, datetime.now(timezone.utc).date())
    st.dataframe(rows, hide_index=True)
    st.caption(
        "Age uses the latest observation period. Stale after 10 daily, 35 weekly, 120 monthly or 240 quarterly days. Gaps and nulls cover the whole archive. Release schedules are unavailable."
    )


def source(key, state):
    entry = state["registry"]
    st.caption(
        f"FRED / ALFRED · {key} · {entry['name']} · {entry['units']} · {entry['frequency_short']} · {entry['seasonal_adjustment_short']} · Series run {state['run_id']}"
    )


def charts(states, keys, start, cutoff):
    mode = st.radio(
        "Measure", ["Level", "Change", "Growth (%)", "Index (100)"], horizontal=True
    )
    overlay = "DFF" in states and st.checkbox(
        "Overlay effective federal funds rate (%)"
    )
    if mode == "Index (100)":
        st.caption(
            "Each series starts at 100 on its first numeric period on or after the selected start. A zero base is unavailable."
        )
    elif mode != "Level":
        st.caption(
            "Compared with the preceding calendar period at the series frequency. Missing periods stay blank."
        )
    if not keys:
        st.info("Select at least one indicator.")
        return
    rate = []
    if overlay:
        checked(states["DFF"])
        rate = series_view(ROOT, states["DFF"], cutoff, start, "Level")
        if not rate:
            st.warning("No rate history available in this window.")
    fig = make_subplots(
        rows=len(keys),
        cols=1,
        shared_xaxes=True,
        specs=[[{"secondary_y": True}] for _ in keys],
        subplot_titles=[states[k]["registry"]["name"] for k in keys],
    )
    details = {}
    cards = st.columns(len(keys))
    for i, key in enumerate(keys, 1):
        state = states[key]
        checked(state)
        entry = state["registry"]
        rows = series_view(ROOT, state, cutoff, start, mode)
        details[key] = rows
        if not any(r["Chart"] is not None for r in rows):
            st.warning(f"{key} · No usable values for this measure and date range.")
        unit = {
            "Growth (%)": "%",
            "Index (100)": "Index",
            "Change": "Percentage points"
            if entry["units"] == "Percent"
            else entry["units"],
        }.get(mode, entry["units"])
        if rows:
            last = rows[-1]
            number = last["Chart"]
            card = cards[i - 1]
            card.metric(
                key, "—" if number is None else f"{number:,.3f}".rstrip("0").rstrip(".")
            )
            card.caption(f"{unit} · {last['Period']} · Vintage {last['Vintage']}")
        fig.add_trace(
            go.Scatter(
                x=[r["Period"] for r in rows],
                y=[r["Chart"] for r in rows],
                customdata=[str(r["Vintage"]) for r in rows],
                name=key,
                mode="lines+markers",
                marker_size=4,
                line_color=COLORS[i - 1],
                hovertemplate="%{x|%b %d, %Y} · %{y:,.4f}<br>Vintage %{customdata}",
            ),
            row=i,
            col=1,
        )
        fig.update_yaxes(title_text=unit, row=i, col=1, secondary_y=False)
        if rate and key != "DFF":
            fig.add_trace(
                go.Scatter(
                    x=[r["Period"] for r in rate],
                    y=[r["Value"] for r in rate],
                    name="DFF (%)",
                    mode="lines",
                    line=dict(color="#C78326", dash="dot"),
                    showlegend=False,
                ),
                row=i,
                col=1,
                secondary_y=True,
            )
            fig.update_yaxes(title_text="DFF (%)", row=i, col=1, secondary_y=True)
    fig.update_layout(
        height=300 * len(keys) + 90, margin=dict(t=45, b=20), showlegend=False
    )
    st.plotly_chart(fig)
    if overlay:
        details.setdefault("DFF", rate)
    for key, rows in details.items():
        source(key, states[key])
        with st.expander(f"{key} · observations and vintages"):
            st.dataframe(rows[::-1], hide_index=True)


def main():
    st.set_page_config(page_title="Fedcast · Research", layout="wide")
    st.sidebar.title("Fedcast")
    if st.sidebar.button("Reload publication") or "publication" not in st.session_state:
        st.session_state.publication = manifest(ROOT)
    snapshot = st.session_state.publication
    states = snapshot["series"]
    if not states:
        st.info("No local publication. Follow the archive setup in README.md.")
        return
    view = st.sidebar.radio("Research", ["Indicators", "Revisions", "Data health"])
    st.sidebar.caption(f"Pinned manifest · {snapshot['run_id']}")
    last = date.fromisoformat(
        (snapshot.get("checkpoint") or snapshot["finished_at"])[:10]
    )
    first = date(1990, 1, 1)
    if "cutoff" not in st.session_state or st.session_state.cutoff > last:
        st.session_state.cutoff = last
    cutoff = st.sidebar.date_input(
        "As of · end of day", key="cutoff", min_value=first, max_value=last
    )
    left, right = st.sidebar.columns(2)
    left.button("Previous", on_click=step, args=(-1,), disabled=cutoff <= first)
    right.button("Next", on_click=step, args=(1,), disabled=cutoff >= last)
    start = st.sidebar.date_input(
        "Start / index base",
        max(first, last - timedelta(days=5 * 365)),
        min_value=first,
        max_value=last,
    )
    if view == "Data health":
        status(snapshot)
        return
    if start > cutoff:
        st.warning("Choose a start date on or before the cutoff.")
        return
    labels = {k: f"{k} · {v['registry']['name']}" for k, v in states.items()}
    if view == "Indicators":
        defaults = [k for k in ("PAYEMS", "UNRATE", "CPILFESL") if k in states]
        keys = st.sidebar.multiselect(
            "Indicators",
            list(states),
            default=defaults or list(states)[:1],
            format_func=labels.get,
            max_selections=4,
        )
        st.title("Economic indicators")
        st.caption(
            f"Known by {cutoff} · Daily vintage evidence only. Each panel uses its own scale."
        )
        charts(states, keys, start, cutoff)
    else:
        key = st.sidebar.selectbox("Series", list(states), format_func=labels.get)
        state = states[key]
        checked(state)
        st.title("Revision history")
        source(key, state)
        st.info(
            f"Then uses {cutoff}. Earliest and latest use the entire pinned archive and may include later evidence. Earliest numeric vintages are unverified first prints. Blank values are unavailable."
        )
        rows = revisions(ROOT, state, cutoff, start)
        if rows:
            st.dataframe(rows, hide_index=True)
        else:
            st.warning("No history in this window.")


try:
    main()
except (OSError, ValueError, KeyError, FredError, PolarsError, EOFError):
    st.error(
        "Cannot verify the local archive. Check the publication with fedcast validate or restore a known good copy."
    )
