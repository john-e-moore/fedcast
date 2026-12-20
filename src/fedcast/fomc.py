"""Collect immutable Federal Reserve source documents and replay them offline."""

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from urllib.parse import urljoin
from uuid import uuid4
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from fedcast.archive import atomic_json

BASE = "https://www.federalreserve.gov"
POLICY = BASE + "/monetarypolicy/"
CAL = POLICY + "fomccalendars.htm"
RATES = [POLICY + "openmarket.htm", POLICY + "openmarket_archive.htm"]
ET = ZoneInfo("America/New_York")


class Sources:
    def __init__(self, root, offline=False):
        self.root = root
        self.lock = Lock()
        self.offline = offline
        self.index = root / "index.json"
        self.records = json.loads(self.index.read_text()) if self.index.exists() else {}

    def get(self, url):
        if not url.startswith(BASE + "/"):
            raise ValueError(url)
        if url not in self.records:
            if self.offline:
                raise ValueError("Missing source " + url)
            for retry in range(3):
                time.sleep(0.25 * 2**retry)
                try:
                    response = requests.get(url, timeout=30)
                    if response.status_code == 404:
                        break
                    response.raise_for_status()
                    body = response.content
                    if url.endswith(".pdf") and not body.startswith(b"%PDF"):
                        raise ValueError("Invalid PDF")
                    if not body:
                        raise ValueError("Empty document")
                    digest = hashlib.sha256(body).hexdigest()
                    path = self.root / (digest + Path(url).suffix)
                    self.root.mkdir(parents=True, exist_ok=True)
                    if not path.exists():
                        temp = self.root / uuid4().hex
                        temp.write_bytes(body)
                        temp.replace(path)
                    self.records[url] = dict(
                        path=path.name,
                        sha256=digest,
                        captured=datetime.now(timezone.utc).isoformat(),
                    )
                    break
                except (requests.RequestException, ValueError):
                    continue
            if url not in self.records:
                self.records[url] = {"missing": True}
                print("Unavailable", url, flush=True)
            with self.lock:
                atomic_json(self.index, self.records.copy())
        record = self.records[url]
        if record.get("missing"):
            return None
        body = (self.root / record["path"]).read_bytes()
        if hashlib.sha256(body).hexdigest() != record["sha256"]:
            raise ValueError("Checksum mismatch")
        return body

    def html(self, url):
        return BeautifulSoup(self.get(url) or b"", "html.parser")


def annual(year):
    return POLICY + f"fomchistorical{year}.htm"


def text(tag):
    return " ".join(tag.get_text(" ", strip=True).split())


def documents(block):
    links = {}
    for a in block.select("a[href]"):
        href = a["href"].strip().split("#")[0]
        if not href:
            continue
        url = urljoin(BASE, href)
        if not url.startswith(BASE + "/"):
            continue
        if text(a).lower() == "statement" or re.search(
            r"monetary\d{8}[ab]\.htm$", href
        ):
            kind = "statement"
        elif re.search(r"minutes|fomcmoa|\dmin\.htm", href, re.I):
            kind = "minutes"
        elif "fomcprojtabl" in href:
            kind = "projections"
        elif re.search(r"monetary\d{8}a1.htm", href):
            kind = "implementation"
        else:
            continue
        if kind not in links or links[kind].endswith(".pdf"):
            links[kind] = url
    return links


def panels(s):
    calendar = s.html(CAL)
    current = set()
    for block in calendar.select(".fomc-meeting"):
        year = int(text(block.find_previous("h4"))[:4])
        current.add(year)
        label = (
            text(block.select_one(".fomc-meeting__month"))
            + " "
            + text(block.select_one(".fomc-meeting__date"))
        )
        yield year, label, block, CAL
    for year in range(1990, min(current)):
        url = annual(year)
        headings = [h for h in s.html(url).select("h5") if str(year) in text(h)]
        if not headings:
            raise ValueError(f"Missing calendar {year}")
        for h in headings:
            yield year, text(h).split(" - ")[0], h.find_parent(class_="panel"), url


def download(s, urls):
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(s.get, dict.fromkeys(urls)):
            pass


# Dated announcements, including superseded calendars. Never backdate the live calendar.
SCHEDULES = "20110325a 20120516b 20130405a 20140605b 20150511a 20160628a 20170511b 20180525a 20190517a 20200702a 20210604a 20220624a 20230623a 20240809a 20250905a 20261112a".split()


def press(code):
    return BASE + "/newsevents/pressreleases/monetary" + code + ".htm"


def conference(block):
    link = block.select_one('a[href*="fomcpresconf"]')
    return urljoin(BASE, link["href"]) if link else None


def supplemental(s, blocks):
    urls = [conference(b) for _, _, b, _ in blocks if conference(b)]
    download(s, [*map(press, SCHEDULES), *urls])
    download(
        s,
        (
            u
            for conf in urls
            for k, u in documents(s.html(conf)).items()
            if k in ("implementation", "projections")
        ),
    )


def month(name):
    return datetime.strptime(name[:3], "%b").month


def span(year, label):
    m = re.match(
        r"([A-Za-z]+)(?:/([A-Za-z]+))? (\d+)(?:\s*[-–]\s*(?:([A-Za-z]+) )?(\d+))?",
        label,
    )
    a, b, start, c, end = m.groups()
    return date(year, month(a), int(start)), date(
        year, month(c or b or a), int(end or start)
    )


def target_changes(s):
    changes = {}
    moves = {}
    for url in RATES:
        tables = s.html(url).select("table.pubtables")
        if not tables:
            raise ValueError("Missing target history")
        for table in tables:
            year = int(text(table.find_previous("h4")))
            for row in table.select("tr"):
                cells = [text(cell) for cell in row.select("td")]
                if not cells:
                    continue
                when, up, down, level = cells
                day = span(year, when)[0]
                bounds = list(map(float, level.split("-")))
                if day in changes or bounds[0] > bounds[-1]:
                    raise ValueError("Conflicting target history")
                changes[day] = (bounds[0], bounds[-1], url)
                up, down = [
                    0 if n == "..." else int(n) for n in (up, down.split("-")[0])
                ]
                if bool(up) == bool(down):
                    raise ValueError(f"Ambiguous policy move {day}")
                moves[day] = up - down
    ordered = dict(sorted(changes.items()))
    # The first single-target row supplies both the change in bps and the new level.
    first = next(iter(ordered))
    initial = ordered[first][0] - moves[first] / 100
    previous = (initial, initial)
    for day, (low, high, _) in ordered.items():
        deltas = [
            round(100 * (low - previous[0]), 6),
            round(100 * (high - previous[1]), 6),
        ]
        if moves[day] not in deltas:
            raise ValueError(f"Target level conflicts with reported change {day}")
        previous = (low, high)
    return ordered, initial


DATE = r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})"


def released(value):
    match = re.search(DATE, value)
    if not match:
        return None
    name, day, year = match.groups()
    return date(int(year), month(name), int(day))


def instant(day, value):
    m = re.search(r"(\d{1,2}):(\d\d)\s*([ap])\.?m", value, re.I)
    if not day or not m:
        return None
    hour = int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0)
    return datetime(
        day.year, day.month, day.day, hour, int(m[2]), tzinfo=ET
    ).astimezone(timezone.utc)


def article(s, url):
    page = s.html(url)
    return (
        page.select_one("#article") or page.select_one("#content") or page.body or page
    )


CANCEL = BASE + "/mediacenter/files/FOMCpresconf20200315.pdf"


def notes(s, blocks):
    urls = [CANCEL]
    for year, _, block, _ in blocks:
        link = documents(block).get("statement")
        if 2015 <= year <= 2020 and link:
            urls += [
                urljoin(BASE, a["href"])
                for a in article(s, link).select("a[href]")
                if "Implementation Note" in text(a)
            ]
    download(s, urls)


def schedules(s):
    """Store full, dated replacements of the remaining schedule for each year."""
    from io import BytesIO

    from pypdf import PdfReader

    versions = []
    for code in SCHEDULES:
        url = press(code)
        value = text(article(s, url))
        issued = released(value[:60])
        if issued != datetime.strptime(code[:8], "%Y%m%d").date():
            raise ValueError("Schedule issue date mismatch")
        years = {
            "20120516b": [2012, 2013],
            "20240809a": [2025, 2026],
            "20250905a": [2027],
            "20261112a": [2027],
        }.get(code, [issued.year + 1])
        for year in years:
            part = value
            if len(years) > 1:
                part = re.split(f"for {year}:", value, flags=re.I)[-1]
                part = re.split(f"for {year + 1}:", part, flags=re.I)[0]
            part = re.sub(r", and (?:Wednesday|Thursday), ", "-", part)
            labels = re.findall(
                r"([A-Z][a-z]+ \d{1,2}(?:[-–](?:[A-Z][a-z]+ )?\d{1,2})?)(?= \((?:Tuesday|Wednesday|Monday)| (?:Tuesday|Wednesday)|,? and | Tuesday,| The Committee|$)",
                part,
            )
            if "Tuesday," in part:
                labels = re.findall(r"Tuesday, (\w+ \d+-\w+ \d+)(?![\d,])", part)
            days = [span(year, label)[1] for label in labels]
            if code == "20261112a":
                days.remove(date(2027, 10, 27))  # Strategy discussion only.
            expected = (
                5
                if code == "20120516b" and year == 2012
                else 7
                if code == "20261112a"
                else 8
            )
            if len(days) != expected or days != sorted(set(days)):
                raise ValueError(f"Invalid schedule {code} {days}")
            versions.append(dict(issued=issued, year=year, dates=days, source=url))
            # Many releases also publish the first meeting of the following year.
            jan = re.search(rf"January (?:\d+-)?(\d+), {year + 1}\b", part)
            if jan and year == years[-1]:
                versions.append(
                    dict(
                        issued=issued,
                        year=year + 1,
                        dates=[date(year + 1, 1, int(jan[1]))],
                        source=url,
                    )
                )
    transcript = PdfReader(BytesIO(s.get(CANCEL)))
    if "scheduled for next Tuesday and Wednesday" not in " ".join(
        " ".join(p.extract_text() for p in transcript.pages).split()
    ):
        raise ValueError("Cancellation evidence missing")
    versions.append(
        dict(
            issued=date(2020, 3, 15), year=2020, remove=date(2020, 3, 18), source=CANCEL
        )
    )
    return sorted(versions, key=lambda x: x["issued"])


def schedule_at(versions, as_of):
    """End-of-day dates only. Do not consult realized meetings here."""
    result = {}
    for event in versions:
        if event["issued"] > as_of:
            continue
        if "remove" in event:
            result.pop(event["remove"], None)
        else:
            result = {d: u for d, u in result.items() if d.year != event["year"]}
            result.update({d: event["source"] for d in event["dates"]})
    return {d: u for d, u in sorted(result.items()) if d > as_of}


def visible(row, kind, cutoff):
    day = row.get(kind + "_date")
    if day is None:
        return False
    if isinstance(cutoff, datetime):
        stamp = row.get(kind + "_at")
        return stamp <= cutoff if stamp else day < cutoff.astimezone(ET).date()
    return day <= cutoff


def release_info(value, kind):
    label = {
        "minutes": "Minutes",
        "projections": "Projection[s]? Materials",
        "statement": "FOMC Meeting Statement",
    }[kind]
    match = re.search(label + r"[^()]{0,70}\(Released ([^)]*)", value, re.I)
    if match:
        day = released(match[1])
        return day, instant(day, match[1])
    return None, None


def meeting(s, year, label, block, url):
    start, end = span(year, label)
    links = documents(block)
    conf = conference(block)
    info = ""
    if conf:
        page = s.html(conf)
        info = text(page)
        projection = page.select_one('a[href*="fomcprojtabl"]')
        if projection and "Projections Materials" not in info:
            release = projection.find_next("span", class_="time--sm")
            if (
                release
                and "Released" in text(release)
                and release.find_previous("a").get("href", "").find("fomcprojtabl") >= 0
            ):
                info = "Projections Materials " + text(release) + " " + info
        for kind, link in documents(page).items():
            if kind in ("implementation", "projections"):
                links.setdefault(kind, link)
    status = "Scheduled"
    if "cancelled" in label:
        status = "Cancelled"
    elif "notation" in label:
        status = "Notation vote"
    elif "unscheduled" in label or "Conference Call" in label:
        status = "Unscheduled"
    row = dict(
        meeting_id=f"FOMC-{end}",
        start=start,
        end=end,
        status=status,
        calendar=url,
        conference=conf,
        timezone="America/New_York",
        statement_text=None,
        effective_date=None,
        effective_at=None,
    )
    for kind in ("statement", "minutes", "projections", "implementation"):
        row[kind] = links.get(kind)
        row[kind + "_date"] = None
        row[kind + "_at"] = None
    for kind in ("minutes", "projections"):
        if kind in links:
            day, stamp = release_info(info, kind)
            calendar_day, _ = (
                release_info(text(block), kind) if kind == "minutes" else (None, None)
            )
            if day and calendar_day and day != calendar_day:
                raise ValueError(f"Conflicting release {end} {day} {calendar_day}")
            row[kind + "_date"] = day or calendar_day
            row[kind + "_at"] = stamp
    if "statement" in links:
        doc = article(s, links["statement"])
        body = text(doc)
        day = released(body[:190])
        if not day or day < end or day > end + timedelta(days=14):
            raise ValueError(f"Statement mismatch {end}")
        row["statement_date"] = day
        row["statement_at"] = instant(day, body[:190])
        conf_day, conf_at = release_info(info, "statement")
        if not row["statement_at"] and day == conf_day:
            row["statement_at"] = conf_at
        paragraphs = [
            text(p)
            for p in doc.select("p")
            if not p.get("class")
            and not text(p).startswith(("Implementation Note", "For media inquiries"))
        ]
        row["statement_text"] = (
            "\n\n".join(paragraphs) if sum(map(len, paragraphs)) > 200 else body
        )
        for a in doc.select("a[href]"):
            if "Implementation Note" in text(a):
                row["implementation"] = urljoin(BASE, a["href"])
                break
    if row["implementation"]:
        note = row["implementation"]
        if note not in s.records:
            raise ValueError(f"Missing implementation {note}")
        if not note.endswith(".pdf"):
            content = text(article(s, note))
            match = re.search(
                "Effective " + DATE + ", the Federal Open Market Committee directs",
                content,
                re.I,
            )
            if match:
                row["effective_date"] = released(match[0])
            issued = re.search("Implementation Note issued " + DATE, content, re.I)
            if issued:
                row["implementation_date"] = released(issued[0])
    return row


def decisions(rows, rates, initial=None):
    """Link only same-day or next-day effective changes to a dated announcement."""
    used = set()
    for row in rows:
        day = row["statement_date"] or row["end"]
        if row["status"] in ("Cancelled", "Notation vote"):
            continue
        effective = next(
            (
                d
                for d in (day, day + timedelta(days=1))
                if d in rates and (d == day or row["statement_date"])
            ),
            None,
        )
        if effective:
            if effective in used or row["effective_date"] not in (None, effective):
                raise ValueError(f"Ambiguous target change {day}")
            used.add(effective)
            row["effective_date"] = effective
        elif not row["statement_date"] or row["status"] != "Scheduled":
            continue
        row["decision_day"] = day
    for day in rates.keys() - used:
        rows.append(
            dict(
                meeting_id=f"TARGET-{day}",
                start=None,
                end=day,
                status="Target change only",
                effective_date=day,
                decision_day=day,
                calendar=rates[day][2],
            )
        )
    for row in rows:
        day = row.get("decision_day")
        if not day:
            continue
        effective = row.get("effective_date") or day
        prior = [d for d in rates if d < effective]
        if prior:
            row["old_low"], row["old_high"], row["prior_source"] = rates[prior[-1]]
        elif initial is not None and effective == min(rates):
            row["old_low"] = row["old_high"] = initial
            row["prior_source"] = rates[effective][2]
        if effective in rates:
            row["new_low"], row["new_high"], row["rate_source"] = rates[effective]
        elif prior:
            row["new_low"], row["new_high"], row["rate_source"] = rates[prior[-1]]
        if "old_low" in row:
            delta = row["new_low"] + row["new_high"] - row["old_low"] - row["old_high"]
            row["decision"] = "Hike" if delta > 0 else "Cut" if delta < 0 else "Hold"
    return sorted(rows, key=lambda r: r["end"])


def build(s):
    versions = schedules(s)
    rows = [meeting(s, *args) for args in panels(s)]
    by_end = {row["end"]: row for row in rows}
    # The historical calendar explicitly groups the March 2 call with March 15.
    for field in ("minutes", "minutes_date", "minutes_at"):
        by_end[date(2020, 3, 2)][field] = by_end[date(2020, 3, 15)][field]
    if date(2027, 10, 27) in by_end:
        by_end[date(2027, 10, 27)]["status"] = "Strategy discussion"
    for year in range(1990, 2027):
        if (
            sum(
                r["end"].year == year and r["status"] in ("Scheduled", "Cancelled")
                for r in rows
            )
            < 8
        ):
            raise ValueError(f"Incomplete annual meeting history {year}")
    rates, initial = target_changes(s)
    if len(rates) < 111:
        raise ValueError("Incomplete target history")
    rows = decisions(rows, rates, initial)
    if len({r["meeting_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate meeting")
    for row in rows:
        if row.get("minutes_date") and row["minutes_date"] < row["end"]:
            raise ValueError("Minutes predate meeting")
        for field in ("statement", "implementation", "minutes", "projections"):
            if row.get(field) and row[field] not in s.records:
                raise ValueError(f"Missing {field} {row[field]}")
        row["schedule_source"] = (
            schedule_at(versions, row["end"] - timedelta(days=1)).get(row["end"])
            if row["status"] == "Scheduled"
            else None
        )
    return rows, versions


def publish(root, s):
    import polars as pl

    if not s.records or any(r.get("missing") for r in s.records.values()):
        raise ValueError("Incomplete capture. Retry before publication.")
    for url in s.records:
        s.get(url)
    rows, versions = build(s)
    folder = root / "normalized/fomc"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "meetings.parquet"
    temp = folder / f".{uuid4().hex}.parquet"
    schedule = json.dumps(versions, default=str)
    frame = pl.from_dicts(
        rows,
        infer_schema_length=None,
        schema_overrides={"effective_at": pl.Datetime("us", "UTC")},
    )
    frame.write_parquet(temp, metadata={"schedules": schedule, "capture": s.root.name})
    if not pl.read_parquet(temp).equals(frame):
        raise ValueError("Round trip failed")
    temp.replace(target)
    print(s.root.name, len(rows), "events", len(s.records), "sources")


def load(path):
    import polars as pl

    meta = pl.read_parquet_metadata(path)
    versions = json.loads(meta["schedules"])
    for version in versions:
        version["issued"] = date.fromisoformat(version["issued"])
        if "remove" in version:
            version["remove"] = date.fromisoformat(version["remove"])
        else:
            version["dates"] = list(map(date.fromisoformat, version["dates"]))
    return pl.read_parquet(path).to_dicts(), versions, meta["capture"]


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--capture", default=uuid4().hex)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.capture):
        parser.error("Invalid capture ID")
    print("Capture", args.capture, flush=True)
    s = Sources(args.data_dir / "raw/fomc" / args.capture, args.offline)
    if not args.offline:
        s.records = {u: r for u, r in s.records.items() if not r.get("missing")}
        download(s, [CAL, *RATES])
        calendar = s.html(CAL)
        first = min(
            int(text(b.find_previous("h4"))[:4])
            for b in calendar.select(".fomc-meeting")
        )
        download(s, map(annual, range(1990, first)))
        blocks = list(panels(s))
        download(s, (url for _, _, b, _ in blocks for url in documents(b).values()))
        supplemental(s, blocks)
        notes(s, blocks)
    s.offline = True
    publish(args.data_dir, s)


if __name__ == "__main__":
    main()
