from datetime import UTC, datetime, timedelta

import pytest

from app import heartbeat
from app.auth_store import AuthStore
from app.main import create_app
from app.models import OwletReading
from app.store import ReadingStore
from tests.conftest import client_for, make_user
from tests.conftest import test_settings as _test_settings

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


async def _beat(latest, max_age=600):
    sent = []

    async def latest_reading_at():
        return latest

    async def send():
        sent.append(True)

    result = await heartbeat.beat_once(latest_reading_at, send, max_reading_age=max_age, now=NOW)
    return result, len(sent)


@pytest.mark.asyncio
async def test_heartbeat_is_sent_only_while_readings_are_fresh():
    assert await _beat((NOW - timedelta(seconds=30)).isoformat()) == (True, 1)
    assert await _beat((NOW - timedelta(seconds=601)).isoformat()) == (False, 0)
    assert await _beat(None) == (False, 0)                       # nothing collected yet
    assert await _beat("not a timestamp") == (False, 0)
    assert await _beat((NOW + timedelta(seconds=20)).isoformat()) == (True, 1)  # clock skew
    # A reading stamped far ahead says nothing about collection right now.
    assert await _beat((NOW + timedelta(hours=2)).isoformat()) == (False, 0)


def test_only_http_urls_are_accepted():
    assert heartbeat.is_usable_url("https://hc-ping.com/abc")
    assert heartbeat.is_usable_url("http://uptime.local:3001/api/push/abc")
    for bad in (None, "", "file:///etc/passwd", "ftp://example.test/x", "hc-ping.com/abc", "https://"):
        assert not heartbeat.is_usable_url(bad)


@pytest.mark.asyncio
async def test_a_failing_monitor_never_stops_the_loop(monkeypatch):
    calls = []

    async def latest_reading_at():
        return datetime.now(UTC).isoformat()

    async def failing_ping(url):
        calls.append(url)
        raise OSError("monitor unreachable")

    async def stop_after_three(seconds):
        if len(calls) >= 3:
            raise RuntimeError("stop")

    monkeypatch.setattr(heartbeat, "ping", failing_ping)
    monkeypatch.setattr(heartbeat.asyncio, "sleep", stop_after_three)
    with pytest.raises(RuntimeError):
        await heartbeat.run(latest_reading_at, "https://monitor.example.test/t", interval=1, max_reading_age=600)
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_health_reports_seconds_since_the_last_reading(tmp_path):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    auth = AuthStore(store.db_path)
    _, session = await make_user(auth, "owner@example.test")
    account = await store.create_account(email="sock@example.test")
    app = create_app(store=store, settings=_test_settings(), start_poller=False, auth_store=auth)

    with client_for(app, session) as client:
        assert client.get("/api/health").json()["seconds_since_last_reading"] is None
        await store.insert_reading(
            OwletReading(
                device_serial="SIM1", recorded_at=datetime.now(UTC) - timedelta(seconds=90),
                heart_rate=120, oxygen_saturation=98,
            ),
            account_id=account["id"],
        )
        age = client.get("/api/health").json()["seconds_since_last_reading"]
    assert 88 <= age <= 100
