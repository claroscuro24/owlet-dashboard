"""Saved settings survive overlapping saves and relinking the same login."""

import asyncio

import pytest
from conftest import client_for, make_user

import app.main as main
from app.auth_store import AuthStore
from app.config import Settings
from app.store import ReadingStore


@pytest.mark.asyncio
async def test_overlapping_preference_saves_keep_both_changes(tmp_path):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    account = await store.create_account(email="sock@example.test")
    for i in range(20):
        await asyncio.gather(
            store.update_account_preferences(account["id"], dashboard_preferences={"o2_alert_threshold": 80 + i}),
            store.update_account_preferences(account["id"], dashboard_preferences={"history_backfill": {"run": i}}),
        )
        prefs = (await store.get_account(account["id"]))["dashboard_preferences"]
        assert (prefs["o2_alert_threshold"], prefs["history_backfill"]["run"]) == (80 + i, i)


@pytest.mark.asyncio
async def test_saving_preferences_of_an_unknown_account_is_an_error(tmp_path):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    with pytest.raises(KeyError):
        await store.update_account_preferences(7, dashboard_preferences={"baby_name": "Sample"})


@pytest.mark.asyncio
@pytest.mark.parametrize("desktop", [True, False])
async def test_relinking_keeps_the_interval_and_the_desktop_login(tmp_path, monkeypatch, desktop):
    class FakeClient:
        tokens = {"api_token": "a", "expiry": 1.0, "refresh": "r"}

        def __init__(self, **_kwargs): ...
        async def connect(self): ...
        def discard_password(self): ...
        async def read_once(self): await asyncio.sleep(3600)
        async def close(self): ...

    started = []

    class FakePoller(main.Poller):
        def start(self):
            started.append(self.interval_seconds)

    async def no_profiles(*_args): ...

    monkeypatch.setattr(main, "OwletClient", FakeClient)
    monkeypatch.setattr(main, "Poller", FakePoller)
    monkeypatch.setattr(main, "sync_profiles", no_profiles)
    db = tmp_path / "owlet.sqlite3"
    store, auth = ReadingStore(db), AuthStore(db)
    await store.init()
    user, session = await make_user(auth, "admin" if desktop else "parent@example.test")
    account = await store.create_account(email="sock@example.test", user_id=user["id"])
    await store.update_account_preferences(account["id"], poll_interval_seconds=60)
    await store.disconnect_account(account["id"], user_id=user["id"])
    settings = Settings(_env_file=None, DATABASE_PATH=db, OWLET_DESKTOP=desktop, HISTORY_BACKFILL=False)
    app = main.create_app(store=store, settings=settings, start_poller=True, auth_store=auth)
    client = client_for(app, session)      # not entered: no startup pollers
    if desktop:   # the desktop app reaches its server under this name
        client.base_url = "http://127.0.0.1:8877"
    reply = client.post("/api/accounts", json={"email": "sock@example.test", "password": "synthetic"})
    assert reply.status_code == 200, reply.text
    saved = await store.get_account(account["id"])
    assert (saved["status"], started) == ("active", [60])
    assert saved["owlet_password"] == ("synthetic" if desktop else None)
