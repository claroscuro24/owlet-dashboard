import sqlite3
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.models import OwletReading
from app.poller import CHARGE_REMINDER_BELOW_PERCENT, Poller
from tests.conftest import client_for, make_user
from tests.test_push import bundle, owner_with_device  # noqa: F401 - fixture + helper

SERIAL = "SYNTHETIC0001"


def _local_noon_offset(now_utc: datetime) -> int:
    """A UTC offset that puts 'now' near local noon, so the reminder window
    never straddles midnight whenever the test runs."""
    return max(-840, min(840, 12 * 60 - (now_utc.hour * 60 + now_utc.minute)))


async def _arm(bundle, account, *, minutes_ago=30, battery=40.0, charging=False, age_minutes=1):  # noqa: F811
    """Set the reminder `minutes_ago` and store one recent sock reading."""
    now_utc = datetime.now(UTC)
    bundle["clock"].moment = now_utc
    offset = _local_noon_offset(now_utc)
    local_now = now_utc.astimezone(timezone(timedelta(minutes=offset)))
    await bundle["store"].update_account_preferences(
        account["id"],
        dashboard_preferences={
            "charge_reminder_time": (local_now - timedelta(minutes=minutes_ago)).strftime("%H:%M"),
            "tz_offset_minutes": offset,
        },
    )
    if battery is not None:
        await bundle["store"].insert_reading(
            OwletReading(
                device_serial=SERIAL,
                recorded_at=now_utc - timedelta(minutes=age_minutes),
                heart_rate=120,
                oxygen_saturation=98,
                battery=battery,
                charging=charging,
            ),
            account_id=account["id"],
        )
    return Poller(
        bundle["store"], read_once=None, account_id=account["id"], event_sink=bundle["push"].enqueue
    )


async def _reminders(bundle, account):  # noqa: F811
    notes = await bundle["store"].get_notifications(hours=None, account_ids=[account["id"]])
    return [n for n in notes["items"] if n["event_type"] == "charge_reminder"]


@pytest.mark.asyncio
async def test_reminder_is_off_until_a_time_is_chosen(bundle):  # noqa: F811
    _user, account, _client = await owner_with_device(bundle)
    poller = await _arm(bundle, account)
    await bundle["store"].update_account_preferences(
        account["id"], dashboard_preferences={"charge_reminder_time": None}
    )
    await poller._maybe_remind_to_charge()
    await bundle["push"].drain()
    assert await _reminders(bundle, account) == []
    assert bundle["transport"].sent == []


@pytest.mark.asyncio
async def test_low_sock_off_the_charger_is_reminded_once(bundle):  # noqa: F811
    _user, account, _client = await owner_with_device(bundle)
    poller = await _arm(bundle, account, battery=40.0)

    await poller._maybe_remind_to_charge()
    await poller._maybe_remind_to_charge()        # next poll tick
    poller._last_charge_reminder_key = None       # a restart must not repeat it
    await poller._maybe_remind_to_charge()
    await bundle["push"].drain()

    reminders = await _reminders(bundle, account)
    assert len(reminders) == 1
    assert reminders[0]["severity"] == "info"
    assert "40%" in reminders[0]["message"]
    # One push, generic text: no battery figure, no serial.
    assert len(bundle["transport"].sent) == 1
    body = bundle["transport"].sent[0][1]["body"]
    assert "charger" in body and "40" not in body and SERIAL not in body


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "state",
    [
        {"battery": float(CHARGE_REMINDER_BELOW_PERCENT)},  # enough battery
        {"battery": 20.0, "charging": True},                # already on the charger
        {"battery": 20.0, "age_minutes": 45},               # sock has gone quiet: level unknown
        {"battery": None},                                  # no readings at all
        {"battery": 20.0, "minutes_ago": -30},              # not time yet
        {"battery": 20.0, "minutes_ago": 150},              # long overdue: would land mid-night
    ],
)
async def test_reminder_stays_quiet_when_there_is_nothing_to_do(bundle, state):  # noqa: F811
    _user, account, _client = await owner_with_device(bundle)
    poller = await _arm(bundle, account, **state)
    await poller._maybe_remind_to_charge()
    await bundle["push"].drain()
    assert await _reminders(bundle, account) == []
    assert bundle["transport"].sent == []


@pytest.mark.asyncio
async def test_reminder_fires_later_in_the_window_if_the_sock_comes_off_low(bundle):  # noqa: F811
    _user, account, _client = await owner_with_device(bundle)
    poller = await _arm(bundle, account, battery=30.0, charging=True, age_minutes=5)
    await poller._maybe_remind_to_charge()
    assert await _reminders(bundle, account) == []

    await bundle["store"].insert_reading(
        OwletReading(
            device_serial=SERIAL, recorded_at=datetime.now(UTC), heart_rate=120,
            oxygen_saturation=98, battery=30.0, charging=False,
        ),
        account_id=account["id"],
    )
    await poller._maybe_remind_to_charge()
    assert len(await _reminders(bundle, account)) == 1


@pytest.mark.asyncio
async def test_reminder_time_preference_is_validated(app_bundle):
    app, store, auth_store = app_bundle
    user, session = await make_user(auth_store, "parent@example.test")
    account = await store.create_account(email="sock@example.test", user_id=user["id"])
    client = client_for(app, session)

    def save(value):
        response = client.patch(
            f"/api/accounts/{account['id']}",
            json={"dashboard_preferences": {"charge_reminder_time": value}},
        )
        assert response.status_code == 200, response.text
        return response.json()["account"]["dashboard_preferences"].get("charge_reminder_time")

    assert save("18:30") == "18:30"
    assert save("6pm") == "18:30"      # rejected: previous value kept
    assert save(None) is None


@pytest.mark.asyncio
async def test_a_failed_save_is_tried_again_the_same_evening(bundle, monkeypatch):  # noqa: F811
    _user, account, _client = await owner_with_device(bundle)
    poller = await _arm(bundle, account)
    save, calls = bundle["store"].insert_custom_notification, []

    async def busy_once(**kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return await save(**kwargs)

    monkeypatch.setattr(bundle["store"], "insert_custom_notification", busy_once)
    with pytest.raises(sqlite3.OperationalError):
        await poller._maybe_remind_to_charge()
    await poller._maybe_remind_to_charge()
    assert len(await _reminders(bundle, account)) == 1


@pytest.mark.asyncio
async def test_a_restart_does_not_send_the_same_reminder_again(bundle, monkeypatch):  # noqa: F811
    _user, account, _client = await owner_with_device(bundle)
    announced = []
    for _ in range(2):  # the second poller is the one after a restart
        poller = await _arm(bundle, account)
        monkeypatch.setattr(poller, "_announce", lambda events: announced.extend(events))
        await poller._maybe_remind_to_charge()
    assert len(announced) == 1
    assert len(await _reminders(bundle, account)) == 1
