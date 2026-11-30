"""Refresh the UK dashboard. Requires Python 3.9+ and curl; no API key."""
import calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
START_YEAR = 2015
ONS = "https://www.ons.gov.uk/"
SERIES = [
    ("IHYQ", "Real GDP growth", "%", "Quarterly", "economy/grossdomesticproductgdp/timeseries/ihyq/pn2",
     "Percentage change in inflation-adjusted, seasonally adjusted output from the previous quarter. ONS reports the quarterly rate without annualizing it."),
    ("D7G7", "Consumer price inflation", "%", "Monthly", "economy/inflationandpriceindices/timeseries/d7g7/mm23",
     "Percentage change in the all-items Consumer Prices Index from the same month one year earlier. A falling positive rate means prices are rising more slowly."),
    ("MGSX", "Unemployment rate", "%", "Monthly, rolling three months", "employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms",
     "Seasonally adjusted share of the UK labour force aged 16+ who are unemployed. Each estimate covers three months. ONS indexes it by the middle month. The chart uses the period end."),
    ("AUSS", "Sterling exchange rate", "USD/GBP", "Monthly", "economy/nationalaccounts/balanceofpayments/timeseries/auss/mret",
     "Monthly average US dollars per British pound. A rise means sterling buys more dollars and has appreciated against the dollar. The published average is used directly."),
]


def fetch(url):
    return subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
         "--connect-timeout", "15", "--max-time", "60", url],
        check=True, stdout=subprocess.PIPE
    ).stdout.decode("utf-8-sig")


class SourceTable(HTMLParser):
    """Collect plain text from table rows on the public ONS series page."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def shift_month(year, month, delta):
    index = year * 12 + month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def get_period(row, series_id):
    year = int(row["year"])
    if series_id == "IHYQ":
        quarter = int(row["quarter"][1:])
        month = 3 * quarter
        label = f"Q{quarter} {year}"
    else:
        month = list(calendar.month_name).index(row["month"])
        label = f"{calendar.month_abbr[month]} {year}"
        if series_id == "MGSX":
            start = shift_month(year, month, -1)
            end = shift_month(year, month, 1)
            year, month = end.year, end.month
            label = start.strftime("%b" if start.year == year else "%b %Y") + "–" + end.strftime("%b %Y")
    return date(year, month, calendar.monthrange(year, month)[1]), label


def load_series(spec):
    series_id, title, unit, frequency, path, method = spec
    url = ONS + path
    payload = json.loads(fetch(url + "/data"))
    if payload["description"]["cdid"] != series_id:
        raise ValueError(f"Unexpected series identifier at {url}")
    rows = payload["quarters" if series_id == "IHYQ" else "months"]
    points = []
    source_keys = {}
    for row in rows:
        if int(row["year"]) < START_YEAR - 1:
            continue
        end, period = get_period(row, series_id)
        if end.year < START_YEAR:
            continue
        value = Decimal(row["value"])
        if not value.is_finite() or end in source_keys:
            raise ValueError(f"Invalid or duplicate {series_id} observation for {end}")
        source_keys[end] = row["date"]
        points.append({"date": end.isoformat(), "period": period, "value": float(value)})
    points.sort(key=lambda p: p["date"])
    latest = points[-1]
    source_key = source_keys[max(source_keys)]

    # Fetch the independently rendered HTML presentation. Never compare a field to itself.
    parser = SourceTable()
    parser.feed(fetch(url))
    pattern = r"\d{4} Q[1-4]" if series_id == "IHYQ" else r"\d{4} [A-Z]{3}"
    table = [row for row in parser.rows if len(row) == 2 and re.fullmatch(pattern, row[0]) and row[1]]
    source_period, source_value = table[-1]
    if source_period != source_key or Decimal(source_value) != Decimal(str(latest["value"])):
        raise ValueError(f"{series_id}: feed {source_key} {latest['value']} vs source table {source_period} {source_value}")
    return dict(id=series_id, title=title, unit=unit, frequency=frequency, method=method,
                source="Office for National Statistics", url=url, points=points,
                check=dict(period=latest["period"], value=float(source_value), url=url,
                           source_key=source_key, source_text=source_value))


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(path)


def main():
    with ThreadPoolExecutor(max_workers=len(SERIES)) as pool:
        series = list(pool.map(load_series, SERIES))
    # Log only after every network retrieval and comparison has succeeded.
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    snapshot = dict(refreshed_at=timestamp, start_year=START_YEAR, series=series)
    lines = ["UK economic dashboard | Successful refresh", f"Completed at {timestamp} (UTC)",
             "Checks compare each ONS JSON feed with the latest row at matching frequency in its separately retrieved public HTML table.",
             "All dates below are observation periods. A refresh can succeed with unchanged observations.", ""]
    for s in series:
        p, c = s["points"][-1], s["check"]
        lines.extend([f"PASS  {s['title']} ({s['id']}) | {len(s['points'])} plotted observations",
                      f"Dashboard: {p['period']} | {p['value']} {s['unit']} | period end {p['date']}",
                      f"Official table: {c['source_key']} | {c['source_text']} {s['unit']}",
                      f"Table: {s['url']}", f"Feed: {s['url']}/data", ""])
    lines.extend(["MGSX uses the centre month as the ONS table key. The chart displays the full three-month interval.",
                  "Result: 4 of 4 official table comparisons passed."])
    log = "\n".join(lines) + "\n"
    atomic_write(ROOT / "snapshot.json", json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
    atomic_write(ROOT / "verification.log", log)
    print(log, end="")


if __name__ == "__main__":
    main()
