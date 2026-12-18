import sqlite3
from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.models import OwletReading
from app.sleep_days import SleepDays, day_bounds, summarize_day
from tests.conftest import client_for, make_user

TZ = timezone(timedelta(hours=-7))
DAY = date(2026, 3, 9)
START, END = day_bounds(DAY, TZ)


def reading(moment, state="8", *, hr=120, offline=False):
    return OwletReading(
        device_serial="SIM1", recorded_at=moment, heart_rate=0 if offline else hr,
        oxygen_saturation=0 if offline else 97, sleep_state=str(state),
    )


def minute_run(start, minutes, state, **kwargs):
    return [reading(start + timedelta(minutes=index), state, **kwargs) for index in range(minutes)]


def test_day_bounds_follow_the_local_calendar_including_dst():
    assert START == datetime(2026, 3, 9, 7, 0, tzinfo=UTC)
    assert END - START == timedelta(hours=24)
    spring = day_bounds(date(2026, 3, 8), ZoneInfo("America/Denver"))   # clocks jump forward
    assert spring[1] - spring[0] == timedelta(hours=23)


def test_totals_split_by_state_and_skip_offline_readings():
    rows = (
        minute_run(START, 30, "8")                                      # 30 min light
        + minute_run(START + timedelta(minutes=30), 20, "15")           # 20 min deep
        + minute_run(START + timedelta(minutes=50), 10, "8", offline=True)
        + minute_run(START + timedelta(minutes=60), 15, "1")            # 15 min awake
        + [reading(START + timedelta(minutes=75), "1")]                 # closes the last minute
    )
    totals = summarize_day(rows, START, END)
    assert totals["light_sleep_seconds"] == 30 * 60
    assert totals["deep_sleep_seconds"] == 20 * 60
    assert totals["sleep_seconds"] == 50 * 60
    assert totals["awake_seconds"] == 15 * 60
    assert totals["measured_seconds"] == 65 * 60
    assert (totals["sleep_sessions"], totals["longest_sleep_seconds"]) == (1, 50 * 60)


def test_sessions_merge_short_pauses_and_ignore_short_dozes():
    rows = (
        minute_run(START, 20, "8")                                      # 20 min asleep
        + minute_run(START + timedelta(minutes=20), 8, "1")             # 8 min awake: same session
        + minute_run(START + timedelta(minutes=28), 20, "15")           # 20 min asleep
        + minute_run(START + timedelta(minutes=48), 30, "1")            # 30 min awake: session ends
        + minute_run(START + timedelta(minutes=78), 10, "8")            # 10 min doze: too short
        + minute_run(START + timedelta(minutes=88), 30, "1")
    )
    totals = summarize_day(rows, START, END)
    assert totals["sleep_sessions"] == 1
    assert totals["longest_sleep_seconds"] == 48 * 60
    assert totals["sleep_seconds"] == 50 * 60


def test_sleep_across_midnight_is_split_between_the_two_days():
    before = END - timedelta(minutes=30)
    rows = minute_run(before, 60, "8") + [reading(before + timedelta(minutes=60), "1")]
    first = summarize_day(rows, START, END)
    second = summarize_day(rows, END, END + timedelta(days=1))
    assert first["sleep_seconds"] == 30 * 60
    assert second["sleep_seconds"] == 30 * 60
    assert first["sleep_sessions"] == second["sleep_sessions"] == 1


def test_an_interval_straddling_midnight_counts_once_on_the_earlier_day():
    rows = [reading(END - timedelta(seconds=30), "8"), reading(END + timedelta(seconds=30), "1"),
            reading(END + timedelta(seconds=90), "1")]
    assert summarize_day(rows, START, END)["sleep_seconds"] == 60
    assert summarize_day(rows, END, END + timedelta(days=1))["sleep_seconds"] == 0


def test_long_gaps_are_not_counted_as_sleep():
    rows = [reading(START, "8"), reading(START + timedelta(hours=2), "8"), reading(START + timedelta(hours=2, minutes=1), "8")]
    assert summarize_day(rows, START, END)["sleep_seconds"] == 60


async def _account(store, auth_store, email="owner@example.test"):
    user, session = await make_user(auth_store, email)
    account = await store.create_account(email=f"sock-{email}", user_id=user["id"])
    await store.update_account_preferences(account["id"], dashboard_preferences={"tz_offset_minutes": -420})
    return user, session, await store.get_account(account["id"])


async def _insert(store, account, rows):
    for row in rows:
        await store.insert_reading(row, account_id=account["id"])


def _saved(store):
    with sqlite3.connect(store.db_path) as db:
        return db.execute(
            "SELECT day, readings, sleep_seconds FROM sleep_days_v1 ORDER BY day"
        ).fetchall()


@pytest.mark.asyncio
async def test_finished_days_are_saved_once_and_today_is_not(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(days=1, hours=10)                              # 10:00 on Mar 11
    await _insert(store, account, minute_run(START + timedelta(hours=1), 61, "8"))          # Mar 9
    await _insert(store, account, minute_run(END + timedelta(days=1, hours=2), 31, "8"))    # Mar 11 (today)
    sleep_days = SleepDays(store)

    assert await sleep_days.refresh(now) == 2                            # Mar 9 and the empty Mar 10
    assert _saved(store) == [("2026-03-09", 61, 3600), ("2026-03-10", 0, 0)]
    assert await sleep_days.refresh(now) == 0                            # nothing changed: nothing rewritten

    # Even a stray saved row for today must not hide readings still arriving.
    with sqlite3.connect(store.db_path) as db:
        db.execute(
            "INSERT INTO sleep_days_v1 VALUES (?, '2026-03-11', 1, 0, '', 0, 0, 0, 0, 0, 0, 0, 'x')",
            (account["id"],),
        )
    days = await sleep_days.read(account, 3, now)
    assert [(d["day"], d["sleep_seconds"], d["complete"]) for d in days] == [
        ("2026-03-09", 3600, True), ("2026-03-10", 0, True), ("2026-03-11", 1800, False),
    ]


@pytest.mark.asyncio
async def test_a_backfilled_day_is_recomputed(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(hours=10)
    await _insert(store, account, minute_run(START + timedelta(hours=1), 31, "8"))
    sleep_days = SleepDays(store)
    await sleep_days.refresh(now)
    assert _saved(store) == [("2026-03-09", 31, 1800)]

    await _insert(store, account, minute_run(START + timedelta(hours=5), 31, "15"))   # history arrives later
    assert await sleep_days.refresh(now) == 1
    assert _saved(store) == [("2026-03-09", 62, 3600)]


@pytest.mark.asyncio
async def test_saved_days_are_used_without_rereading_readings(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(hours=10)
    await _insert(store, account, minute_run(START + timedelta(hours=1), 61, "8"))
    sleep_days = SleepDays(store)
    await sleep_days.refresh(now)
    with sqlite3.connect(store.db_path) as db:
        db.execute("DELETE FROM readings")                                # e.g. a future retention job
    days = await sleep_days.read(account, 2, now)
    assert days[0]["day"] == "2026-03-09" and days[0]["sleep_seconds"] == 3600


@pytest.mark.asyncio
async def test_api_is_scoped_to_the_signed_in_user_and_cleans_up_with_the_account(app_bundle):
    app, store, auth_store = app_bundle
    _user, session, mine = await _account(store, auth_store)
    _other, other_session, theirs = await _account(store, auth_store, "other@example.test")
    yesterday = datetime.now(UTC) - timedelta(days=1)
    await _insert(store, theirs, minute_run(yesterday, 40, "8"))

    assert client_for(app).get("/api/sleep-days").status_code == 401
    client = client_for(app, session)
    body = client.get("/api/sleep-days?days=3").json()
    assert len(body["days"]) == 3
    assert {d["account_id"] for d in body["days"]} == {mine["id"]}
    assert sum(d["sleep_seconds"] for d in body["days"]) == 0
    assert client.get(f"/api/sleep-days?account={theirs['id']}").status_code == 404
    assert client.get("/api/sleep-days?days=366").status_code == 422
    theirs_total = sum(
        d["sleep_seconds"] for d in client_for(app, other_session).get("/api/sleep-days?days=3").json()["days"]
    )
    assert theirs_total == 39 * 60

    await SleepDays(store).refresh(datetime.now(UTC) + timedelta(days=2))
    assert any(row[0] for row in _saved(store))
    with sqlite3.connect(store.db_path) as db:
        db.execute("DELETE FROM accounts WHERE id = ?", (theirs["id"],))
        left = db.execute("SELECT COUNT(*) FROM sleep_days_v1 WHERE account_id = ?", (theirs["id"],)).fetchone()[0]
    assert left == 0


@pytest.mark.asyncio
async def test_an_oxygen_challenge_on_a_saved_day_is_left_out_at_once(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(hours=10)
    start = START + timedelta(hours=1)
    await _insert(store, account, minute_run(start, 121, "8"))
    sleep_days = SleepDays(store)
    await sleep_days.refresh(now)

    async def slept():
        return (await sleep_days.read(account, 2, now))[0]["sleep_seconds"]

    assert await slept() == 7200
    challenge = await store.create_oxygen_challenge(
        start_time=start, end_time=start + timedelta(minutes=60), account_id=account["id"]
    )
    during = await slept()                                               # before any refresh
    assert during < 7200
    assert await sleep_days.refresh(now) == 1
    assert _saved(store) == [("2026-03-09", 121, during)]
    assert await sleep_days.refresh(now) == 0

    await store.delete_oxygen_challenge(challenge["id"])
    assert await slept() == 7200
    assert await sleep_days.refresh(now) == 1
    assert _saved(store) == [("2026-03-09", 121, 7200)]


@pytest.mark.asyncio
async def test_an_open_challenge_does_not_rewrite_finished_days_forever(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(hours=10)
    await _insert(store, account, minute_run(START + timedelta(hours=1), 31, "8"))
    await _insert(store, account, minute_run(END + timedelta(hours=1), 31, "8"))
    await store.create_oxygen_challenge(start_time=START + timedelta(hours=20), account_id=account["id"])
    sleep_days = SleepDays(store)
    assert await sleep_days.refresh(now) == 1
    await _insert(store, account, minute_run(END + timedelta(hours=2), 31, "8"))   # its end moves on
    assert await sleep_days.refresh(now) == 0


@pytest.mark.asyncio
async def test_days_saved_before_the_basis_column_are_recomputed(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(hours=10)
    await _insert(store, account, minute_run(START + timedelta(hours=1), 31, "8"))
    await SleepDays(store).refresh(now)
    with sqlite3.connect(store.db_path) as db:
        db.execute("ALTER TABLE sleep_days_v1 DROP COLUMN basis")
        db.execute("UPDATE sleep_days_v1 SET sleep_seconds = 1")
    later = SleepDays(store)
    assert (await later.read(account, 2, now))[0]["sleep_seconds"] == 1800
    assert await later.refresh(now) == 1
    assert _saved(store) == [("2026-03-09", 31, 1800)]


@pytest.mark.asyncio
async def test_a_saved_day_is_corrected_when_the_next_reading_arrives_after_midnight(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    now = END + timedelta(hours=10)
    await _insert(store, account, minute_run(END - timedelta(minutes=30), 30, "8"))   # 23:30-23:59
    sleep_days = SleepDays(store)
    await sleep_days.refresh(now)
    assert _saved(store) == [("2026-03-09", 30, 29 * 60)]       # the last minute has no end yet

    await _insert(store, account, [reading(END, "8")])          # 00:00, tomorrow's first reading
    assert await sleep_days.refresh(now) == 1
    assert _saved(store) == [("2026-03-09", 31, 30 * 60)]


@pytest.mark.asyncio
async def test_an_account_unlinked_while_its_days_are_computed_leaves_no_row(app_bundle):
    _app, store, auth_store = app_bundle
    _user, _session, account = await _account(store, auth_store)
    await _insert(store, account, minute_run(START + timedelta(hours=1), 31, "8"))
    sleep_days = SleepDays(store)
    real_compute = sleep_days._compute

    async def compute_then_unlink(*args):
        totals = await real_compute(*args)
        with sqlite3.connect(store.db_path) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("DELETE FROM accounts WHERE id = ?", (account["id"],))
        return totals

    sleep_days._compute = compute_then_unlink
    await sleep_days.refresh(END + timedelta(hours=10))
    assert _saved(store) == []
