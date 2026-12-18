"""A plain, printable summary of a date range.

One page a parent can print or save as PDF and take to an appointment: a row
per day, the alerts grouped by day, and what was logged by hand. It only lists
what was recorded. It makes no assessment, and says so on the page.
"""

from __future__ import annotations

import html
from collections import defaultdict
from datetime import datetime, time, timedelta, tzinfo
from typing import Any

REPORT_DAYS = (7, 14, 30)
# Fine enough that any real UTC offset (including :30 and :45) lands on a boundary.
REPORT_BUCKET = "15m"
MAX_LISTED = 200
MAX_TIMES = 24
# Scheduled nudges the dashboard writes for itself are not alerts.
_OWN_NOTES = {"night_readiness", "charge_reminder"}
# Raised by the dashboard when a reading crosses the level chosen in Settings,
# not by the sock: it is listed apart from Owlet's own alerts.
_OWN_LEVEL = "custom_low_oxygen"
_OWN_LEVEL_LABEL = "SpO₂ below your alert level"
# Also raised by the dashboard itself, from the readings it stores.
_OWN_EVENTS = {_OWN_LEVEL, "battery_threshold_10"}


def report_windows(tz: tzinfo, days: int, now: datetime) -> list[tuple[datetime, datetime]]:
    """Local days to read one at a time, oldest first, plus the day before the
    first so it is whole whatever the offset. The last one ends now."""
    today = now.astimezone(tz).date()
    windows = []
    for offset in range(days, -1, -1):
        day = today - timedelta(days=offset)
        start = datetime.combine(day, time(), tzinfo=tz)
        end = datetime.combine(day + timedelta(days=1), time(), tzinfo=tz)
        windows.append((start, min(end, now)))
    return windows


def rollups_before(rollups: list[dict[str, Any]], end: datetime) -> list[dict[str, Any]]:
    """Buckets of one window, without those built only from its lookahead."""
    return [row for row in rollups if (start := _parse(row.get("bucket_start"))) is not None and start < end]


def _parse(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo is not None else None


def build_report(
    *,
    rollups: list[dict[str, Any]],
    notifications: list[dict[str, Any]],
    care_events: list[dict[str, Any]],
    tz: tzinfo,
    days: int,
    now: datetime,
) -> dict[str, Any]:
    """Fold fine-grained rollups, alerts and logged events into local days."""
    today = now.astimezone(tz).date()
    dates = [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
    wanted = set(dates)
    acc: dict[Any, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    lowest: dict[Any, float] = {}

    for row in rollups:
        start = _parse(row.get("bucket_start"))
        if start is None:
            continue
        day = start.astimezone(tz).date()
        if day not in wanted:
            continue
        samples = row.get("samples") or 0
        bucket = acc[day]
        for key in ("sleep_seconds", "deep_sleep_seconds", "awake_seconds", "duration_seconds"):
            bucket[key] += row.get(key) or 0
        # Averages of averages are weighted by how many readings each holds.
        for key in ("avg_heart_rate", "avg_oxygen_saturation"):
            if row.get(key) is not None and samples:
                bucket[key + "_sum"] += row[key] * samples
                bucket[key + "_n"] += samples
        low = row.get("min_oxygen_saturation")
        if low is not None and (day not in lowest or low < lowest[day]):
            lowest[day] = low

    alerts = []
    alert_counts: dict[Any, int] = defaultdict(int)
    dip_counts: dict[Any, int] = defaultdict(int)
    grouped: dict[tuple, dict[str, Any]] = {}
    for item in notifications:
        moment = _parse(item.get("recorded_at"))
        if moment is None or item.get("event_type") in _OWN_NOTES:
            continue
        if item.get("severity") not in ("warning", "critical"):
            continue
        local = moment.astimezone(tz)
        if local.date() not in wanted:
            continue
        kind = str(item.get("event_type") or "")
        title = str(item.get("title") or kind)
        own = kind in _OWN_EVENTS
        if kind == _OWN_LEVEL:
            dip_counts[local.date()] += 1
        elif not own:
            alert_counts[local.date()] += 1
        alerts.append({"at": local, "title": title})
        # One line per day and kind of event instead of one line per alert.
        # The measured value is dropped from the label and kept as the lowest.
        label = _OWN_LEVEL_LABEL if kind == _OWN_LEVEL else title.split(" — ")[0]
        group = grouped.setdefault((local.date(), own, label), {
            "date": local.date(), "source": "Dashboard" if own else "Owlet", "label": label,
            "times": [], "lowest_oxygen": None,
        })
        group["times"].append(local)
        oxygen = item.get("oxygen_saturation")
        if "oxygen" in kind and isinstance(oxygen, (int, float)) and not isinstance(oxygen, bool) and oxygen > 0:
            if group["lowest_oxygen"] is None or oxygen < group["lowest_oxygen"]:
                group["lowest_oxygen"] = oxygen
    alerts.sort(key=lambda entry: entry["at"])
    events = list(grouped.values())
    for group in events:
        group["times"].sort()
    events.sort(key=lambda group: (group["date"], group["times"][0]))

    logged = []
    feeds: dict[Any, int] = defaultdict(int)
    feed_ml: dict[Any, float] = defaultdict(float)
    for event in care_events:
        moment = _parse(event.get("at"))
        if moment is None:
            continue
        local = moment.astimezone(tz)
        if local.date() not in wanted:
            continue
        kind = str(event.get("kind") or "")
        if kind == "Feeding":
            feeds[local.date()] += 1
            amount = event.get("amount_ml")
            if isinstance(amount, (int, float)) and not isinstance(amount, bool):
                feed_ml[local.date()] += amount
            continue
        logged.append({"at": local, "kind": kind, "note": str(event.get("note") or "")})
    logged.sort(key=lambda entry: entry["at"])

    def mean(day, key):
        count = acc[day].get(key + "_n")
        return acc[day][key + "_sum"] / count if count else None

    rows = [
        {
            "date": day,
            "has_readings": acc[day].get("duration_seconds", 0) > 0,
            "sleep_seconds": int(acc[day].get("sleep_seconds", 0)),
            "deep_sleep_seconds": int(acc[day].get("deep_sleep_seconds", 0)),
            "awake_seconds": int(acc[day].get("awake_seconds", 0)),
            "measured_seconds": int(acc[day].get("duration_seconds", 0)),
            "avg_heart_rate": mean(day, "avg_heart_rate"),
            "avg_oxygen_saturation": mean(day, "avg_oxygen_saturation"),
            "min_oxygen_saturation": lowest.get(day),
            "alerts": alert_counts.get(day, 0),
            "dips": dip_counts.get(day, 0),
            "feeds": feeds.get(day, 0),
            "feed_ml": round(feed_ml[day]) if feed_ml.get(day) else None,
        }
        for day in dates
    ]
    measured = [row for row in rows if row["has_readings"]]

    def weighted(key):
        pairs = [(row[key], row["measured_seconds"]) for row in measured if row[key] is not None]
        total = sum(weight for _, weight in pairs)
        return sum(value * weight for value, weight in pairs) / total if total else None

    lows = [row["min_oxygen_saturation"] for row in measured if row["min_oxygen_saturation"] is not None]
    summary = {
        "days_with_readings": len(measured),
        "sleep_seconds_per_day": round(sum(row["sleep_seconds"] for row in measured) / len(measured)) if measured else 0,
        "avg_oxygen_saturation": weighted("avg_oxygen_saturation"),
        "avg_heart_rate": weighted("avg_heart_rate"),
        "min_oxygen_saturation": min(lows) if lows else None,
    }
    return {
        "days": days,
        "summary": summary,
        "events": events,
        "start": dates[0],
        "end": dates[-1],
        "generated_at": now.astimezone(tz),
        "rows": rows,
        "alerts": alerts,
        "logged": logged,
    }


def _duration(seconds: int) -> str:
    if seconds <= 0:
        return "—"
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


def _number(value: float | None, suffix: str = "", digits: int = 0) -> str:
    return "—" if value is None else f"{value:.{digits}f}{suffix}"


def _day(value) -> str:
    return f"{value.strftime('%a')} {value.strftime('%b')} {value.day}"


def _time(moment: datetime) -> str:
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'AM' if moment.hour < 12 else 'PM'}"


def _clock(moment: datetime) -> str:
    return f"{_day(moment)}, {_time(moment)}"


def _count(value: int) -> str:
    return str(value) if value else '<span class="nil">—</span>'


def _tile(value: str, label: str, detail: str = "") -> str:
    extra = f"<small>{detail}</small>" if detail else ""
    return f'<div class="tile"><b>{value}</b><span>{label}</span>{extra}</div>'


def _day_cell(date, previous) -> str:
    """The day once per group of rows, so the eye finds each day at a glance."""
    return f'<th scope="row">{html.escape(_day(date))}</th>' if date != previous else '<th class="same"></th>'


def _events_table(events: list[dict[str, Any]]) -> str:
    if not events:
        return '<p class="none">No alerts were recorded in this period.</p>'
    body, previous = [], None
    for group in events[:MAX_LISTED]:
        times = [_time(moment) for moment in group["times"]]
        shown = " · ".join(times[:MAX_TIMES])
        if len(times) > MAX_TIMES:
            shown += f" · and {len(times) - MAX_TIMES} more"
        lowest = group["lowest_oxygen"]
        body.append(
            f'<tr class="{"first" if group["date"] != previous else ""}">'
            + _day_cell(group["date"], previous)
            + f'<td class="what">{html.escape(group["label"])}<small>{html.escape(group["source"])}</small></td>'
            f'<td class="num">{len(times)}</td>'
            f'<td class="num">{_number(lowest, "%") if lowest is not None else "<span class=nil>—</span>"}</td>'
            f'<td class="times">{html.escape(shown)}</td></tr>'
        )
        previous = group["date"]
    more = len(events) - MAX_LISTED
    tail = f'<p class="none">…and {more} more lines not shown.</p>' if more > 0 else ""
    return (
        '<div class="scroll"><table class="list"><thead><tr><th>Day</th><th>Event</th><th class="num">Times</th>'
        '<th class="num">Lowest SpO₂</th><th>When</th></tr></thead><tbody>'
        + "".join(body) + "</tbody></table></div>" + tail
    )


def _logged_table(logged: list[dict[str, Any]]) -> str:
    if not logged:
        return '<p class="none">Nothing else was logged in this period.</p>'
    body, previous = [], None
    for entry in logged[:MAX_LISTED]:
        date = entry["at"].date()
        body.append(
            f'<tr class="{"first" if date != previous else ""}">'
            + _day_cell(date, previous)
            + f'<td class="clock">{html.escape(_time(entry["at"]))}</td>'
            f'<td class="what">{html.escape(entry["kind"])}</td>'
            f'<td class="times">{html.escape(entry["note"])}</td></tr>'
        )
        previous = date
    more = len(logged) - MAX_LISTED
    tail = f'<p class="none">…and {more} more not shown.</p>' if more > 0 else ""
    return (
        '<div class="scroll"><table class="list"><thead><tr><th>Day</th><th class="clock">Time</th><th>Entry</th>'
        "<th>Details</th></tr></thead><tbody>" + "".join(body) + "</tbody></table></div>" + tail
    )


def render_report(report: dict[str, Any], *, baby_name: str = "", account: int | None = None) -> str:
    esc = html.escape
    rows = "".join(
        f'<tr class="{"" if row["has_readings"] else "empty"}">'
        f"<th scope=\"row\">{esc(_day(row['date']))}</th>"
        + (
            f"<td>{_duration(row['sleep_seconds'])}</td>"
            f"<td>{_duration(row['deep_sleep_seconds'])}</td>"
            f"<td>{_duration(row['awake_seconds'])}</td>"
            f"<td>{_number(row['avg_heart_rate'])}</td>"
            f"<td>{_number(row['avg_oxygen_saturation'], '%', 1)}</td>"
            f"<td>{_number(row['min_oxygen_saturation'], '%')}</td>"
            f"<td>{_duration(row['measured_seconds'])}</td>"
            if row["has_readings"]
            else '<td colspan="7" class="none">no readings</td>'
        )
        + f"<td>{_count(row['alerts'])}</td>"
        + f"<td>{_count(row['dips'])}</td>"
        + "<td>"
        + (str(row["feeds"]) if row["feeds"] else '<span class="nil">—</span>')
        + (f"<small> · {row['feed_ml']} ml</small>" if row["feed_ml"] else "")
        + "</td></tr>"
        for row in report["rows"]
    )
    summary = report["summary"]
    tiles = (
        _tile(f"{summary['days_with_readings']} of {report['days']}", "days with readings")
        + _tile(_duration(summary["sleep_seconds_per_day"]), "sleep per day", "average of days with readings")
        + _tile(_number(summary["avg_oxygen_saturation"], "%", 1), "average SpO₂")
        + _tile(_number(summary["min_oxygen_saturation"], "%"), "lowest SpO₂", "single lowest reading")
        + _tile(_number(summary["avg_heart_rate"]), "average pulse rate", "beats per minute")
    )
    suffix = f"&account={account}" if account else ""
    ranges = "".join(
        f'<b>{days} days</b>'
        if days == report["days"]
        else f'<a href="/report?days={days}{suffix}">{days} days</a>'
        for days in REPORT_DAYS
    )
    heading = esc(baby_name) if baby_name else "Owlet Dashboard report"
    title = f"{baby_name} — Owlet Dashboard report" if baby_name else "Owlet Dashboard report"
    kicker = "Owlet Dashboard report" if baby_name else "Home monitoring summary"
    period = f"{_day(report['start'])} – {_day(report['end'])}, {report['end'].year}"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex" />
<title>{esc(title)}</title>
<style>
  :root {{ --ink: #1c1b22; --soft: #6b6876; --line: #dcd9e3; --wash: #f5f4f8; --accent: #4b3fa7; }}
  * {{ box-sizing: border-box; }}
  body {{ font: 14px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--ink);
    background: #ecebf0; margin: 0; padding: 24px 16px 48px; }}
  .sheet {{ background: #fff; max-width: 920px; margin: 0 auto; padding: 40px 44px 36px;
    border-radius: 6px; box-shadow: 0 1px 3px rgba(20, 18, 40, .12), 0 12px 32px rgba(20, 18, 40, .08); }}
  .bar {{ max-width: 920px; margin: 0 auto 14px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }}
  .bar a {{ color: var(--accent); text-decoration: none; }}
  .bar .ranges {{ display: inline-flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden;
    background: #fff; margin-left: auto; }}
  .bar .ranges > * {{ padding: 6px 12px; border-right: 1px solid var(--line); }}
  .bar .ranges > :last-child {{ border-right: 0; }}
  .bar .ranges b {{ background: var(--accent); color: #fff; font-weight: 600; }}
  .bar button {{ font: inherit; font-weight: 600; padding: 7px 16px; cursor: pointer; color: #fff;
    background: var(--accent); border: 0; border-radius: 8px; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 24px;
    border-bottom: 2px solid var(--ink); padding-bottom: 14px; }}
  .kicker {{ font-size: 11px; letter-spacing: .14em; text-transform: uppercase; color: var(--soft); margin: 0 0 4px; }}
  h1 {{ font-size: 28px; line-height: 1.15; margin: 0; letter-spacing: -.01em; }}
  .period {{ text-align: right; color: var(--soft); font-size: 12.5px; white-space: nowrap; }}
  .period b {{ display: block; color: var(--ink); font-size: 15px; }}
  .tiles {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin: 20px 0 6px; }}
  .tile {{ border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; }}
  .tile b {{ display: block; font-size: 20px; line-height: 1.2; font-variant-numeric: tabular-nums; }}
  .tile span {{ display: block; font-size: 12px; }}
  .tile small {{ display: block; font-size: 10.5px; color: var(--soft); }}
  h2 {{ font-size: 11.5px; letter-spacing: .14em; text-transform: uppercase; color: var(--accent);
    margin: 30px 0 8px; }}
  .scroll {{ overflow-x: auto; }}
  table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; font-size: 13px; }}
  th, td {{ padding: 7px 8px; text-align: right; border-bottom: 1px solid var(--line); vertical-align: top; }}
  thead th {{ font-size: 10.5px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase;
    color: var(--soft); border-bottom: 1.5px solid var(--ink); vertical-align: bottom; line-height: 1.3; }}
  tbody th, thead th:first-child {{ text-align: left; white-space: nowrap; font-weight: 600; }}
  table.days tbody tr:nth-child(even) {{ background: var(--wash); }}
  table.days td {{ white-space: nowrap; }}
  tr.empty th {{ color: var(--soft); font-weight: 400; }}
  td.none {{ text-align: center; color: var(--soft); font-style: italic; }}
  .nil {{ color: #b5b2bf; }}
  td small, .what small {{ color: var(--soft); font-size: 11px; }}
  table.list th, table.list td {{ text-align: left; }}
  table.list .num {{ text-align: right; white-space: nowrap; }}
  table.list .what {{ white-space: nowrap; }}
  table.list .what small {{ display: block; }}
  table.list th:first-child {{ width: 118px; }}
  table.list .clock {{ width: 92px; white-space: nowrap; }}
  table.list .times {{ color: #3d3a48; line-height: 1.6; }}
  table.list tbody tr:not(.first) th, table.list tbody tr:not(.first) td {{ border-top: 0; }}
  table.list tbody tr.first th, table.list tbody tr.first td {{ border-top: 1px solid var(--line); }}
  table.list th, table.list td {{ border-bottom: 0; }}
  table.list tbody tr:last-child th, table.list tbody tr:last-child td {{ border-bottom: 1px solid var(--line); }}
  p.none {{ color: var(--soft); font-style: italic; margin: 4px 0; }}
  .fine {{ color: var(--soft); font-size: 11.5px; margin: 8px 0 0; }}
  footer {{ margin-top: 30px; padding-top: 12px; border-top: 1px solid var(--line); color: var(--soft);
    font-size: 11.5px; }}
  footer b {{ color: var(--ink); }}
  @media (max-width: 700px) {{
    .sheet {{ padding: 24px 18px; }}
    header {{ display: block; }}
    .period {{ text-align: left; margin-top: 8px; }}
    .tiles {{ grid-template-columns: repeat(2, 1fr); }}
    table.list .what {{ white-space: normal; }}
    table.list .times {{ min-width: 230px; }}
    table.list th:first-child {{ width: auto; }}
    .bar .ranges {{ margin-left: 0; }}
  }}
  @media print {{
    @page {{ margin: 14mm 13mm; }}
    body {{ background: #fff; padding: 0; font-size: 10.5px; }}
    .bar {{ display: none; }}
    .sheet {{ box-shadow: none; border-radius: 0; padding: 0; max-width: none; }}
    h1 {{ font-size: 22px; }}
    table {{ font-size: 10px; }}
    th, td {{ padding: 4.5px 6px; }}
    thead {{ display: table-header-group; }}
    tr, .tile, footer {{ break-inside: avoid; }}
    h2 {{ break-after: avoid; }}
    table.days tbody tr:nth-child(even), .bar .ranges b {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  }}
</style>
</head>
<body>
<div class="bar">
  <a href="/">← Dashboard</a>
  <span class="ranges">{ranges}</span>
  <button type="button" onclick="window.print()">Print or save as PDF</button>
</div>
<main class="sheet">
<header>
  <div>
    <p class="kicker">{kicker}</p>
    <h1>{heading}</h1>
  </div>
  <p class="period"><b>{esc(period)}</b>Generated {esc(_clock(report['generated_at']))}</p>
</header>
<section class="tiles">{tiles}</section>
<h2>Day by day</h2>
<div class="scroll">
<table class="days">
<thead><tr>
  <th>Day</th><th>Sleep</th><th>Deep sleep</th><th>Awake</th>
  <th>Pulse rate<br>avg bpm</th><th>SpO₂<br>average</th><th>SpO₂<br>lowest</th>
  <th>Time with<br>readings</th><th>Owlet<br>alerts</th><th>Below your<br>alert level</th><th>Feeds<br>logged</th>
</tr></thead>
<tbody>{rows}</tbody>
</table>
</div>
<p class="fine">Days follow the account's time zone. Sleep, deep sleep and awake are Owlet's own
sleep states while the sock was reporting. "Lowest" is the single lowest reading stored that day,
which a brief movement artefact can produce. Oxygen challenge periods are excluded.</p>
<h2>Alerts by day</h2>
{_events_table(report["events"])}
<p class="fine">"Owlet" lines are alerts raised by the sock and Base Station. "Dashboard" lines
are raised by this dashboard itself and are not Owlet alerts: the low-battery notice, and alerts
for readings below the low-O₂ level chosen in its settings. Those are sent at most once every
10 minutes, so they do not count every reading below that level.</p>
<h2>Logged by hand</h2>
{_logged_table(report["logged"])}
<footer><b>About this page.</b> It lists what an Owlet sock recorded at home and what was logged
by hand. It is not a medical record and makes no assessment. Readings from a home monitor can
be affected by movement, sock fit and gaps in the connection.</footer>
</main>
</body>
</html>"""
