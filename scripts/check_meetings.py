"""Opt-in acceptance checks against captured Board publications and local FRED data."""

from datetime import date, datetime, timezone
from pathlib import Path

from streamlit.testing.v1 import AppTest

from fedcast.fomc import load, schedule_at, visible

rows, versions, capture = load(Path("data/normalized/fomc/meetings.parquet"))
events = {r["end"]: r for r in rows}
assert date(1990, 2, 7) in events
assert len(events) == len(rows)
june = events[date(2024, 6, 12)]
march = events[date(2020, 3, 15)]
assert june["statement_at"] == datetime(2024, 6, 12, 18, tzinfo=timezone.utc)
assert june["decision"] == "Hold" and (june["new_low"], june["new_high"]) == (5.25, 5.5)
assert june["effective_date"] == date(2024, 6, 13)
assert june["projections_date"] == date(2024, 6, 12)
assert not visible(june, "minutes", date(2024, 7, 2))
assert visible(june, "minutes", date(2024, 7, 3))
assert not visible(june, "statement", date(2024, 6, 11))
assert march["statement_at"] == datetime(2020, 3, 15, 21, tzinfo=timezone.utc)
assert march["status"] == "Unscheduled" and march["decision"] == "Cut"
assert (march["old_low"], march["old_high"], march["new_low"], march["new_high"]) == (
    1,
    1.25,
    0,
    0.25,
)
assert march["effective_date"] == date(2020, 3, 16)
assert march["minutes_date"] == date(2020, 4, 8)
assert events[date(2020, 3, 2)]["statement_date"] == date(2020, 3, 3)
assert events[date(2020, 3, 2)]["effective_date"] == date(2020, 3, 4)
assert next(iter(schedule_at(versions, date(2020, 3, 14)))) == date(2020, 3, 18)
assert next(iter(schedule_at(versions, date(2020, 3, 15)))) == date(2020, 4, 29)
assert date(2012, 7, 31) in schedule_at(versions, date(2012, 5, 15))
assert date(2012, 8, 1) in schedule_at(versions, date(2012, 5, 16))
app = AppTest.from_file(
    str(Path("src/fedcast/explorer.py").resolve()), default_timeout=120
).run()
app.sidebar.radio[0].set_value("Meetings").run()
for day, expected in [("2024-06-11", "2024-06-12"), ("2020-03-14", "2020-03-18")]:
    app.date_input[0].set_value(date.fromisoformat(day)).run()
    assert expected in app.subheader[0].value
    labels = app.dataframe[0].value.Series.tolist()
    assert "Core consumer price index (CPILFESL)" in labels
    assert "Core consumer spending price index (PCEPILFE)" in labels
    assert all(str(d) <= day for d in app.dataframe[-1].value.Released)
app.radio[0].set_value("Retrospective").run()
for year, day, result in [(2024, "2024-06-12", "Hold"), (2020, "2020-03-15", "Cut")]:
    app.selectbox[0].select(year).run()
    app.selectbox[1].select_index(
        next(i for i, v in enumerate(app.selectbox[1].options) if v.startswith(day))
    ).run()
    assert not app.error and not app.exception
    assert app.metric[1].value == result and app.code[0].value
print(
    capture,
    len(rows),
    "events verified against selected release boundaries and report views",
)
