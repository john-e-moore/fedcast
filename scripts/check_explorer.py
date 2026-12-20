"""Opt-in comparison against a local milestone 1 archive. Run from repo root."""

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from fedcast.monitor import CACHE, cached, read

app = AppTest.from_file(
    str(Path("src/fedcast/explorer.py").resolve()), default_timeout=120
).run()
cli_args = []
if "--cached" in sys.argv:
    app.sidebar.selectbox[0].select("S3 cache").run()
    active = read(CACHE, "active")["id"]
    assert app.session_state["publication"]["run_id"] == active
    cli_args = ["--data-dir", str(cached(CACHE, active))]
series = ["PAYEMS", "UNRATE", "CPILFESL"]
for day in ("2024-06-06", "2024-06-07", "2024-06-11", "2024-06-12"):
    app.date_input[1].set_value(date(1990, 1, 1))
    if day.endswith(("07", "12")):
        next(b for b in app.button if b.label == "Next").click()
    else:
        app.date_input[0].set_value(date.fromisoformat(day))
    app.run()
    assert not app.exception and not app.error
    assert str(app.date_input[0].value) == day
    command = [
        str(Path(sys.executable).with_name("fedcast")),
        *cli_args,
        "replay",
        "--as-of",
        day,
    ]
    for key in series:
        command.extend(["--series", key])
    cli = json.loads(subprocess.check_output(command))
    for key, table in zip(series, app.dataframe, strict=True):
        rows = [
            [str(d), v]
            for d, v in zip(table.value.Period, table.value.Value, strict=True)
        ][::-1]
        assert rows == cli[key], (key, day)
        print(day, key, len(rows), "matched")
app.checkbox[0].check().run()
assert not app.exception and not app.error and len(app.dataframe) == 4
for view in ("Revisions", "Data health"):
    app.sidebar.radio[0].set_value(view).run()
    assert not app.exception and not app.error and app.dataframe
