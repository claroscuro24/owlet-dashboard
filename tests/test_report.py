from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.models import OwletReading
from app.report_page import build_report, render_report, report_windows, rollups_before
from tests.conftest import client_for, make_user

TZ = timezone(timedelta(hours=-7))
NOW = datetime(2026, 3, 10, 18, 0, tzinfo=UTC)  # 11:00 local on Mar 10


def _rollup(start_utc, **values):
    base = {
        "bucket_start": start_utc.isoformat(), "samples": 10, "sleep_seconds": 0,
        "deep_sleep_seconds": 0, "awake_seconds": 0, "duration_seconds": 900,
        "avg_heart_rate": None, "avg_oxygen_saturation": None, "min_oxygen_saturation": None,
    }
    return {**base, **values}


def test_days_follow_the_account_time_zone_not_utc():
    # 05:00 UTC on Mar 10 is 22:00 on Mar 9 in UTC-7.
    report = build_report(
        rollups=[_rollup(datetime(2026, 3, 10, 5, 0, tzinfo=UTC), sleep_seconds=900)],
        notifications=[], care_events=[], tz=TZ, days=7, now=NOW,
    )
    by_day = {row["date"]: row for row in report["rows"]}
    assert [row["date"] for row in report["rows"]][0] == date(2026, 3, 4)
    assert report["end"] == date(2026, 3, 10)
    assert by_day[date(2026, 3, 9)]["sleep_seconds"] == 900
    assert by_day[date(2026, 3, 10)]["has_readings"] is False


def test_daily_averages_are_weighted_and_lowest_is_the_minimum():
    day = datetime(2026, 3, 9, 20, 0, tzinfo=UTC)
    report = build_report(
        rollups=[
            _rollup(day, samples=30, avg_heart_rate=120, avg_oxygen_saturation=98, min_oxygen_saturation=95),
            _rollup(day + timedelta(minutes=15), samples=10, avg_heart_rate=140,
                    avg_oxygen_saturation=94, min_oxygen_saturation=91),
            _rollup(day + timedelta(minutes=30), samples=0, duration_seconds=0),  # no signal
        ],
        notifications=[], care_events=[], tz=TZ, days=7, now=NOW,
    )
    row = next(r for r in report["rows"] if r["date"] == date(2026, 3, 9))
    assert row["avg_heart_rate"] == pytest.approx(125)          # (30*120 + 10*140) / 40
    assert row["avg_oxygen_saturation"] == pytest.approx(97)
    assert row["min_oxygen_saturation"] == 91
    assert row["measured_seconds"] == 1800


def test_alerts_and_logged_events_are_sorted_filtered_and_counted():
    at = datetime(2026, 3, 9, 20, 0, tzinfo=UTC)
    report = build_report(
        rollups=[],
        notifications=[
            {"recorded_at": (at + timedelta(hours=1)).isoformat(), "event_type": "low_oxygen",
             "severity": "critical", "title": "Low oxygen alert"},
            {"recorded_at": at.isoformat(), "event_type": "low_battery", "severity": "warning",
             "title": "Low battery alert"},
            {"recorded_at": at.isoformat(), "event_type": "night_readiness", "severity": "info",
             "title": "the dashboard's own evening note"},
            {"recorded_at": (at - timedelta(days=30)).isoformat(), "event_type": "low_oxygen",
             "severity": "critical", "title": "outside the range"},
            {"recorded_at": "not a date", "event_type": "low_oxygen", "severity": "critical", "title": "x"},
        ],
        care_events=[
            {"at": at.isoformat(), "kind": "Feeding", "amount_ml": 90},
            {"at": (at + timedelta(hours=3)).isoformat(), "kind": "Feeding", "amount_ml": None},
            {"at": at.isoformat(), "kind": "O2 on", "note": "0.25 L"},
        ],
        tz=TZ, days=7, now=NOW,
    )
    assert [a["title"] for a in report["alerts"]] == ["Low battery alert", "Low oxygen alert"]
    row = next(r for r in report["rows"] if r["date"] == date(2026, 3, 9))
    assert (row["alerts"], row["feeds"], row["feed_ml"]) == (2, 2, 90)
    assert [(e["kind"], e["note"]) for e in report["logged"]] == [("O2 on", "0.25 L")]


def test_user_entered_text_is_escaped_in_the_page():
    hostile = '<img src=x onerror="alert(1)">'
    at = datetime(2026, 3, 9, 20, 0, tzinfo=UTC)
    report = build_report(
        rollups=[],
        notifications=[{"recorded_at": at.isoformat(), "event_type": "x", "severity": "warning", "title": hostile}],
        care_events=[{"at": at.isoformat(), "kind": hostile, "note": hostile}],
        tz=TZ, days=7, now=NOW,
    )
    page = render_report(report, baby_name=hostile)
    assert "<img" not in page
    assert page.count("&lt;img src=x") >= 4  # title tag, heading, alert, kind and note


@pytest.mark.asyncio
async def test_report_page_needs_a_session_and_shows_only_own_data(app_bundle):
    app, store, auth_store = app_bundle
    owner, session = await make_user(auth_store, "owner@example.test")
    other, other_session = await make_user(auth_store, "other@example.test")
    mine = await store.create_account(email="mine@example.test", user_id=owner["id"])
    theirs = await store.create_account(email="theirs@example.test", user_id=other["id"])
    await store.update_account_preferences(mine["id"], dashboard_preferences={"baby_name": "Sample"})
    now = datetime.now(UTC)
    for index in range(40):
        await store.insert_reading(
            OwletReading(
                device_serial="SIM1", recorded_at=now - timedelta(minutes=40 - index),
                heart_rate=120, oxygen_saturation=97, sleep_state="8",
            ),
            account_id=mine["id"],
        )
    await store.create_care_event(account_id=theirs["id"], at=now, kind="Private note of another family")

    anonymous = client_for(app).get("/report", follow_redirects=False)
    assert anonymous.status_code == 303 and anonymous.headers["location"] == "/login"

    client = client_for(app, session)
    page = client.get("/report?days=7")
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "Sample — Owlet Dashboard report" in page.text
    assert "not a medical record" in page.text
    assert "97.0%" in page.text
    assert "Private note of another family" not in page.text
    assert client.get("/report?days=9").status_code == 422
    assert client.get(f"/report?account={theirs['id']}").status_code == 404
    assert client_for(app, other_session).get(f"/report?account={mine['id']}").status_code == 404


def test_alerts_are_grouped_by_day_and_the_dashboard_level_is_kept_apart():
    day = datetime(2026, 3, 9, 15, 0, tzinfo=UTC)                # 08:00 local

    def dip(minutes, value):
        return {"recorded_at": (day + timedelta(minutes=minutes)).isoformat(), "event_type": "custom_low_oxygen",
                "severity": "warning", "title": f"O2 dipped to {value}%", "oxygen_saturation": value}

    report = build_report(
        rollups=[],
        notifications=[
            dip(120, 91), dip(0, 90), dip(60, 92),
            {"recorded_at": (day + timedelta(minutes=30)).isoformat(), "event_type": "low_oxygen",
             "severity": "critical", "title": "Low oxygen alert — 84%", "oxygen_saturation": 84},
            {"recorded_at": (day + timedelta(minutes=90)).isoformat(), "event_type": "sock_disconnected",
             "severity": "warning", "title": "Sock disconnected", "oxygen_saturation": 0},
            {**dip(24 * 60, 89)},
        ],
        care_events=[], tz=TZ, days=7, now=NOW,
    )
    lines = [(g["date"].day, g["source"], g["label"], len(g["times"]), g["lowest_oxygen"]) for g in report["events"]]
    assert lines == [
        (9, "Dashboard", "SpO₂ below your alert level", 3, 90),
        (9, "Owlet", "Low oxygen alert", 1, 84),
        (9, "Owlet", "Sock disconnected", 1, None),
        (10, "Dashboard", "SpO₂ below your alert level", 1, 89),
    ]
    assert [t.minute + t.hour * 60 for t in report["events"][0]["times"]] == [480, 540, 600]   # in time order
    row = next(r for r in report["rows"] if r["date"] == date(2026, 3, 9))
    assert (row["alerts"], row["dips"]) == (2, 3)                # the dashboard's level is not an Owlet alert

    page = render_report(report)
    assert page.count("SpO₂ below your alert level") == 2        # one line per day, not one per dip
    assert "8:00 AM · 9:00 AM · 10:00 AM" in page
    assert "O2 dipped to" not in page


def test_summary_describes_only_days_with_readings():
    report = build_report(
        rollups=[
            _rollup(datetime(2026, 3, 9, 8, 0, tzinfo=UTC), samples=10, sleep_seconds=3600, duration_seconds=3600,
                    avg_oxygen_saturation=98, avg_heart_rate=120, min_oxygen_saturation=95),
            _rollup(datetime(2026, 3, 8, 8, 0, tzinfo=UTC), samples=10, sleep_seconds=7200, duration_seconds=10800,
                    avg_oxygen_saturation=96, avg_heart_rate=128, min_oxygen_saturation=91),
        ],
        notifications=[], care_events=[], tz=TZ, days=7, now=NOW,
    )
    summary = report["summary"]
    assert summary["days_with_readings"] == 2
    assert summary["sleep_seconds_per_day"] == 5400
    assert summary["avg_oxygen_saturation"] == pytest.approx(96.5)   # weighted by time with readings
    assert summary["avg_heart_rate"] == pytest.approx(126)
    assert summary["min_oxygen_saturation"] == 91
    empty = build_report(rollups=[], notifications=[], care_events=[], tz=TZ, days=7, now=NOW)
    assert empty["summary"]["days_with_readings"] == 0 and "0 of 7" in render_report(empty)


@pytest.mark.asyncio
async def test_with_two_accounts_the_report_shows_one_child_not_both(app_bundle):
    app, store, auth_store = app_bundle
    owner, session = await make_user(auth_store, "owner@example.test")
    first = await store.create_account(email="first@example.test", user_id=owner["id"])
    second = await store.create_account(email="second@example.test", user_id=owner["id"])
    await store.update_account_preferences(first["id"], dashboard_preferences={"baby_name": "First"})
    await store.update_account_preferences(second["id"], dashboard_preferences={"baby_name": "Second"})
    now = datetime.now(UTC)
    for account, oxygen in ((first, 99), (second, 91)):
        for index in range(30):
            await store.insert_reading(
                OwletReading(device_serial=f"SIM{account['id']}", recorded_at=now - timedelta(minutes=30 - index),
                             heart_rate=120, oxygen_saturation=oxygen, sleep_state="8"),
                account_id=account["id"],
            )
    client = client_for(app, session)

    default = client.get("/report?days=7").text
    assert "First — Owlet Dashboard report" in default and "99.0%" in default
    assert "91" not in default and "95.0%" not in default                  # no blend of the two
    chosen = client.get(f"/report?days=7&account={second['id']}").text
    assert "Second — Owlet Dashboard report" in chosen and "91.0%" in chosen


def test_the_low_battery_notice_is_listed_as_the_dashboards_own():
    day = datetime(2026, 3, 9, 15, 0, tzinfo=UTC)
    report = build_report(
        rollups=[],
        notifications=[{"recorded_at": day.isoformat(), "event_type": "battery_threshold_10",
                        "severity": "warning", "title": "Owlet sock battery is low"}],
        care_events=[], tz=TZ, days=7, now=NOW,
    )
    assert [(g["source"], g["label"]) for g in report["events"]] == [("Dashboard", "Owlet sock battery is low")]
    row = next(r for r in report["rows"] if r["date"] == date(2026, 3, 9))
    assert (row["alerts"], row["dips"]) == (0, 0)


def test_report_windows_are_whole_local_days_ending_now():
    now = datetime(2026, 3, 11, 17, 30, tzinfo=UTC)                      # 10:30 local
    windows = report_windows(TZ, 7, now)
    assert len(windows) == 8
    assert windows[0][0] == datetime(2026, 3, 4, 7, 0, tzinfo=UTC)      # local midnight, Mar 4
    assert all(end == start2 for (_, end), (start2, _) in zip(windows, windows[1:]))
    assert windows[-1][1] == now
    rows = [{"bucket_start": "2026-03-11T06:45:00+00:00"}, {"bucket_start": "2026-03-11T07:00:00+00:00"}]
    assert rollups_before(rows, datetime(2026, 3, 11, 7, 0, tzinfo=UTC)) == rows[:1]


def test_the_shell_carries_the_chosen_account_to_the_report_link():
    from app.shell import SHELL_JS
    assert "'/data', '/report']" in SHELL_JS
