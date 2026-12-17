from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.auth_store import AuthStore
from app.main import create_app
from app.metrics import FRESH_SECONDS, render_metrics
from app.models import OwletReading
from app.store import ReadingStore
from tests.conftest import client_for, test_settings

TOKEN = "a-long-random-metrics-token"
NOW = datetime(2026, 3, 9, 20, 0, tzinfo=UTC)


def _reading(seconds_ago=5, **values):
    base = {"device_serial": "AC000W0000000", "recorded_at": NOW - timedelta(seconds=seconds_ago),
            "heart_rate": 121, "oxygen_saturation": 97.5, "battery": 80, "signal_strength": 44}
    return OwletReading(**{**base, **values})


def _samples(text):
    return {line.rsplit(" ", 1)[0]: line.rsplit(" ", 1)[1] for line in text.splitlines() if not line.startswith("#")}


def test_fresh_reading_is_exposed_without_anything_identifying():
    text = render_metrics(latest={7: _reading(charging=True, battery_minutes=600)}, collecting=True, version="0.1.14", now=NOW)
    samples = _samples(text)
    assert samples['owlet_heart_rate_bpm{account="7"}'] == "121"
    assert samples['owlet_oxygen_saturation_percent{account="7"}'] == "97.5"
    assert samples['owlet_battery_percent{account="7"}'] == "80"
    assert samples['owlet_sock_charging{account="7"}'] == "1"
    assert samples['owlet_battery_remaining_seconds{account="7"}'] == "36000"
    assert samples["owlet_collecting"] == "1" and samples['owlet_dashboard_info{version="0.1.14"}'] == "1"
    assert samples['owlet_last_reading_timestamp_seconds{account="7"}'] == str(int((NOW - timedelta(seconds=5)).timestamp()))
    assert "AC000W0000000" not in text                       # no serial, and nothing but the numeric id
    assert text.endswith("\n") and "# TYPE owlet_heart_rate_bpm gauge" in text


def test_stale_reading_keeps_its_timestamp_but_no_values():
    text = render_metrics(latest={1: _reading(seconds_ago=FRESH_SECONDS + 1)}, collecting=True, version="x", now=NOW)
    samples = _samples(text)
    assert 'owlet_last_reading_timestamp_seconds{account="1"}' in samples
    assert not [name for name in samples if "heart_rate" in name or "oxygen" in name or "battery" in name or "sock_" in name]


def test_sock_off_reading_drops_vitals_but_keeps_device_state():
    samples = _samples(render_metrics(
        latest={1: _reading(heart_rate=0, oxygen_saturation=0, sock_off=True), 2: None},
        collecting=False, version="x", now=NOW,
    ))
    assert 'owlet_heart_rate_bpm{account="1"}' not in samples
    assert 'owlet_oxygen_saturation_percent{account="1"}' not in samples
    assert samples['owlet_battery_percent{account="1"}'] == "80"
    assert samples['owlet_sock_off{account="1"}'] == "1"
    assert samples["owlet_linked_accounts"] == "2" and samples["owlet_collecting"] == "0"
    assert not [name for name in samples if 'account="2"' in name]


def test_missing_values_are_left_out():
    samples = _samples(render_metrics(latest={1: _reading(battery=None, signal_strength=float("nan"))},
                                      collecting=True, version="x", now=NOW))
    assert 'owlet_battery_percent{account="1"}' not in samples
    assert 'owlet_signal_strength{account="1"}' not in samples


def _app(tmp_path, **settings):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    auth_store = AuthStore(tmp_path / "owlet.sqlite3")
    app = create_app(store=store, settings=test_settings(**settings), start_poller=False, auth_store=auth_store)
    return app, store


@pytest.mark.parametrize("token", [None, "", "short"])
async def test_endpoint_does_not_exist_without_a_long_token(tmp_path, token):
    app, _ = _app(tmp_path, metrics_token=token)
    assert client_for(app).get("/metrics", headers={"Authorization": f"Bearer {token}"}).status_code == 404


async def test_endpoint_needs_the_token_and_serves_every_linked_account(tmp_path):
    app, store = _app(tmp_path, metrics_token=TOKEN)
    one = await store.create_account(email="one@example.test")
    gone = await store.create_account(email="gone@example.test")
    await store.update_account_status(gone["id"], "disconnected")
    recent = datetime.now(UTC) - timedelta(seconds=10)
    await store.insert_reading(_reading(recorded_at=recent - timedelta(minutes=1), heart_rate=110), account_id=one["id"])
    await store.insert_reading(_reading(recorded_at=recent, heart_rate=123), account_id=one["id"])
    await store.insert_reading(_reading(recorded_at=recent, heart_rate=99), account_id=gone["id"])
    client = client_for(app)

    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong-wrong-wrong-wrong-wrong"}).status_code == 401
    assert client.get("/metrics", headers={"Authorization": f"Basic {TOKEN}"}).status_code == 401
    assert client.get(f"/metrics?token={TOKEN}").status_code == 401          # never in the URL

    response = client.get("/metrics", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert response.headers["cache-control"] == "no-store"
    samples = _samples(response.text)
    assert samples[f'owlet_heart_rate_bpm{{account="{one["id"]}"}}'] == "123"   # the newest reading
    assert samples["owlet_linked_accounts"] == "1"
    assert "example.test" not in response.text and f'account="{gone["id"]}"' not in response.text


def test_a_reading_stamped_slightly_ahead_of_this_clock_is_still_current():
    now = datetime(2026, 3, 9, 20, tzinfo=UTC)

    def rendered(ahead):
        reading = OwletReading(
            device_serial="SIM-1", recorded_at=now + timedelta(seconds=ahead), heart_rate=120, oxygen_saturation=97
        )
        return render_metrics(latest={1: reading}, collecting=True, version="1", now=now)

    assert 'owlet_heart_rate_bpm{account="1"} 120' in rendered(5)
    assert "owlet_heart_rate_bpm{" not in rendered(120)
