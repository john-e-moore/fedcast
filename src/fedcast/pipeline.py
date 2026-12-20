"""Streamlit views for local copies of Actions and S3 evidence."""

from datetime import datetime, timedelta
from html import escape

import streamlit as st

from fedcast.archive import manifest
from fedcast.labels import series_label
from fedcast.monitor import (
    CACHE,
    activate,
    attempts,
    cached,
    changes,
    current_history,
    now,
    overdue,
    read,
    refresh,
    store,
)

STYLE = """
<style>
.block-container {padding-top:3.8rem;max-width:1500px}
[data-testid="stMetric"] {border:1px solid #8096a544;border-radius:12px;padding:14px}
[data-testid="stMetricValue"] {font-size:1.45rem}
[data-testid="stSidebar"] h1 {color:#138877;letter-spacing:-1px}
.fc-grid {overflow:auto;max-height:400px;border:1px solid #8198ab44;border-radius:12px}
.fc-grid table {width:100%;font-size:13px;border-collapse:separate;border-spacing:5px}
.fc-grid th,.fc-grid td {border:none!important;white-space:nowrap;padding:7px 10px;text-align:center}
.fc-grid th:first-child {text-align:left}
.fc-grid td {border-radius:5px;background:#e5ebf2;color:#354a63}
.fc-grid .good {background:#c6f1e4;color:#075649}
.fc-grid .bad {background:#ffd6ce;color:#882515}
.fc-grid .live {background:#d7e7ff;color:#184e9b}
</style>"""


def grid(columns, rows, heading="Stage"):
    html = f'<div class="fc-grid" tabindex="0"><table><thead><tr><th>{heading}</th>'
    html += "".join(f"<th>{escape(c)}</th>" for c in columns) + "</tr></thead><tbody>"
    for label, values in rows.items():
        html += f"<tr><th>{escape(label)}</th>"
        for value in values:
            color = {
                "success": "good",
                "failure": "bad",
                "cancelled": "bad",
                "timed_out": "bad",
                "in_progress": "live",
                "queued": "live",
                "Fetched": "good",
            }.get(value, "")
            html += f'<td class="{color}">{escape(value.replace("_", " "))}</td>'
        html += "</tr>"
    st.html(html + "</tbody></table></div>")


def parse(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def stamp(value):
    return parse(value).strftime("%b %d · %H:%M UTC") if value else "Unknown"


def age(record):
    if not record.get("success"):
        return "Never synced"
    minutes = int((now() - parse(record["success"])).total_seconds() / 60)
    return f"{stamp(record['success'])} · {minutes} min ago"


def sync(item):
    try:
        with st.spinner("Checking pinned files against the archive…"):
            activate(
                CACHE, item, None if cached(CACHE, item["run_id"]).exists() else store()
            )
    except Exception:
        st.error(
            "Snapshot verification failed. Check AWS read access, cache integrity and available disk space. The active copy was preserved."
        )
        return
    st.session_state.use_cache = True
    st.session_state.pop("publication", None)
    st.rerun()


def open_series(view, series):
    st.session_state.update(source="S3 cache", view=view, focus=series)
    st.session_state.pop("publication", None)


@st.cache_data(show_spinner=False)
def compare(key, old, series):
    return changes(
        CACHE, manifest(cached(CACHE, key)), manifest(cached(CACHE, old)), series
    )


def series_grid(history, item, active):
    key = item["run_id"]
    previous = history.get(item.get("previous_run"))
    st.subheader("Series refreshes")
    st.caption(
        f"Publication {key} · Checkpoint {item['checkpoint']} · Collection started {stamp(item['checked_at'])}"
    )
    if key != active:
        if st.button("Verify and use this publication", type="primary"):
            sync(item)
    if not previous:
        st.info("No predecessor in the available history.")
        return
    old = previous["run_id"]
    ready = all(
        (cached(CACHE, k) / "metadata/current.json").exists() for k in (key, old)
    )
    if not ready:
        st.caption(
            "Comparison pending until both publications have been verified locally."
        )
        if not cached(CACHE, old).exists() and st.button(
            "Cache previous for comparison"
        ):
            try:
                activate(CACHE, previous, store(), select=False)
                st.rerun()
            except Exception:
                st.error("Previous publication unavailable. Check your S3 access.")
    rows = []
    diffs = {}
    for series, state in item["series"].items():
        prior = previous["series"].get(series)
        fetched = not prior or state["versions"] != prior["versions"]
        result = "Carried forward"
        if fetched:
            result = "Comparison pending" if prior else "Added series"
            if ready and prior:
                diffs[series] = compare(key, old, series)
                result = (
                    ", ".join(sorted({r["Change"] for r in diffs[series]}))
                    or "Unchanged"
                )
        rows.append(
            {
                "Series": series,
                "Fetch": "Fetched" if fetched else "Reused",
                "Result": result,
                "Capture UTC": stamp(state["ingested_at"]),
                "Latest period": state["profile"]["last_observation"],
                "Latest vintage": state["profile"]["last_vintage_start"],
            }
        )
    rows.sort(
        key=lambda r: (r["Fetch"] == "Reused", not diffs.get(r["Series"]), r["Series"])
    )
    st.caption(
        f"{sum(r['Fetch'] == 'Fetched' for r in rows)} fetched of {len(rows)} series · Select an indicator below to inspect values."
    )
    codes = [r["Series"] for r in rows]
    labels = {code: series_label(item["series"][code]) for code in codes}
    for row in rows:
        row["Series"] = labels[row["Series"]]
    st.dataframe(
        rows,
        hide_index=True,
        height=285,
        column_config={"Series": st.column_config.TextColumn(width=350, pinned=True)},
    )
    series = st.selectbox(
        "Inspect series", codes, format_func=labels.get, key=f"series_{key}"
    )
    if diffs.get(series):
        st.dataframe(diffs[series], hide_index=True)
    if key == active:
        for column, view in zip(st.columns(2), ["Indicators", "Revisions"]):
            column.button(f"Open in {view}", on_click=open_series, args=(view, series))


def runs_view(runs, history, active):
    today = now().date()
    cols = st.columns([2, 1, 1, 1])
    if "dates" not in st.session_state:
        st.session_state.dates = (today - timedelta(days=13), today)
    dates = cols[0].date_input("Run dates · UTC", key="dates")
    for col, field, label in zip(
        cols[1:], ["event", "mode", "outcome"], ["Trigger", "Mode", "Status"]
    ):
        options = ["All", *sorted({r[field] for r in runs})]
        if st.session_state.get(field) not in options:
            st.session_state[field] = "All"
        choice = col.selectbox(label, options, key=field)
        runs = [r for r in runs if choice == "All" or r[field] == choice]
    runs = [
        r
        for r in runs
        if len(dates) == 2 and dates[0] <= parse(r["startedAt"]).date() <= dates[1]
    ]
    if not runs:
        st.info("No matching attempts in the loaded history.")
        return
    by_id = {f"#{r['number']}.{r['attempt']}": r for r in reversed(runs)}
    for trigger, label in [("schedule", "Scheduled"), ("workflow_dispatch", "Manual")]:
        group = {k: v for k, v in by_id.items() if v["event"] == trigger}
        if not group:
            continue
        st.markdown(f"**{label}**")
        stages = dict.fromkeys(
            s for r in group.values() for s in r["steps"] if not s.startswith("Post ")
        )
        grid(
            [f"{k} · {r['startedAt'][5:10]}" for k, r in group.items()],
            {
                "Workflow": [r["outcome"] for r in group.values()],
                **{s: [r["steps"].get(s, "—") for r in group.values()] for s in stages},
            },
        )
    with st.expander("Series across publications"):
        recent = [
            p for p in list(history.values())[:14] if p.get("previous_run") in history
        ][::-1]
        if recent:
            grid(
                [p["checked_at"][5:16].replace("T", " ") for p in recent],
                {
                    series_label(recent[-1]["series"][key]): [
                        "—"
                        if key not in p["series"]
                        else "Reused"
                        if p["series"][key]["versions"]
                        == history[p["previous_run"]]["series"]
                        .get(key, {})
                        .get("versions")
                        else "Fetched"
                        for p in recent
                    ]
                    for key in sorted(recent[-1]["series"])
                },
                heading="Series",
            )
            st.caption(
                "Latest 14 comparable publications · Collection start in UTC · Fetch activity only"
            )
    if st.session_state.get("attempt_id") not in by_id:
        st.session_state.attempt_id = next(reversed(by_id))
    selected = st.selectbox("Run · attempt", list(reversed(by_id)), key="attempt_id")
    run = by_id[selected]
    duration = (
        parse(run["updatedAt"]) - parse(run["startedAt"])
        if run["status"] == "completed"
        else "In progress"
    )
    st.write(
        f"{run['event']} · {run['mode']} · {stamp(run['startedAt'])} · {duration} · Commit {run['headSha'][:8]}"
    )
    st.markdown(f"[Open attempt in GitHub]({run['url']}/attempts/{run['attempt']})")
    for step, outcome in run["steps"].items():
        if outcome in ("failure", "timed_out", "cancelled"):
            st.error(f"{step} · {outcome}")
    st.caption(
        f"Workflow {run['outcome']} · Audit {run['audit']} · Publication {run['publication'] or 'unconfirmed'}"
    )
    if run["publication"] in history:
        series_grid(history, history[run["publication"]], active)
    elif run["mode"] == "audit":
        st.info("Audit only · No publication expected.")
    else:
        st.warning("No confirmed publication linked to this attempt.")


def dashboard(view, snapshot):
    st.title(view)
    st.caption("FRED collection   /   main   /   us-east-2   ·   Read-only")
    s3 = read(CACHE, "s3")
    actions = read(CACHE, "actions")
    left, right = st.columns(2)
    if left.button("Refresh S3 history"):
        s3 = refresh(CACHE, "s3", current_history)
    history = s3.get("data", {}).get("history", {})
    if right.button("Refresh GitHub runs"):
        actions = refresh(
            CACHE, "actions", lambda: attempts(history, actions.get("data", []))
        )
    for col, record in [(left, s3), (right, actions)]:
        col.caption("Cached · " + age(record))
        if record.get("failed"):
            col.warning(
                f"Read failed {stamp(record['failed'])}. Check access. Showing prior evidence if available."
            )
    runs = actions.get("data", [])
    latest = next(iter(history.values()), {})
    active = read(CACHE, "active")
    if view == "Pipelines":
        runs_view(runs, history, active.get("id"))
        return
    cards = st.columns(4)
    audit = next((r for r in runs if r["audit"] == "success"), {})
    for col, label, value, when in [
        (
            cards[0],
            "Latest attempt",
            runs[0]["outcome"] if runs else "Unknown",
            runs[0]["startedAt"] if runs else None,
        ),
        (
            cards[1],
            "Published · checkpoint",
            latest.get("checkpoint", "Unknown"),
            s3.get("data", {}).get("published"),
        ),
        (
            cards[2],
            "Last passing audit",
            f"#{audit['number']}.{audit['attempt']}" if audit else "Unknown",
            audit.get("updatedAt"),
        ),
        (
            cards[3],
            "Research snapshot",
            snapshot.get("run_id", "None")[:8],
            snapshot.get("finished_at"),
        ),
    ]:
        col.metric(label, value)
        col.caption(("Capture ended " if col is cards[3] else "") + stamp(when))
    if (
        not actions.get("success")
        or actions.get("failed")
        or now() - parse(actions["success"]) > timedelta(minutes=30)
    ):
        st.info("Schedule status unknown. Refresh GitHub runs for current evidence.")
    elif overdue(runs, now()):
        st.warning(
            "No scheduled attempt observed after the 23:17 UTC trigger and three-hour grace period."
        )
    else:
        st.success("Scheduled attempt observed · Daily at 23:17 UTC")
    if runs and runs[0]["outcome"] not in ("success", "in_progress", "queued"):
        st.error(
            f"Latest attempt #{runs[0]['number']}.{runs[0]['attempt']} · {runs[0]['outcome']}. See Pipelines for details."
        )
    if latest:
        linked = next((r for r in runs if r["publication"] == latest["run_id"]), None)
        if not linked or linked["audit"] != "success":
            st.warning(
                "Latest publication audit · "
                + (linked["audit"] if linked else "unknown")
            )
        st.subheader("S3 publications")
        st.caption(
            f"Verified cache · {active.get('id', 'None')} · Last sync {stamp(active.get('synced'))}"
        )
        if st.session_state.get("publication_choice") not in history:
            st.session_state.publication_choice = latest["run_id"]
        key = st.selectbox(
            "Publication",
            list(history),
            key="publication_choice",
            format_func=lambda k: (
                f"{stamp(history[k]['checked_at'])} · {history[k]['mode']} · {k}"
            ),
        )
        series_grid(history, history[key], active.get("id"))
    else:
        st.info(
            "Refresh S3 history to browse publications, then verify a snapshot for research."
        )
