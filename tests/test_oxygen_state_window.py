"""Supplemental oxygen logged before the events window is still on."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import client_for, make_user

from app.auth_store import AuthStore
from app.config import Settings
from app.main import create_app
from app.store import ReadingStore


@pytest.fixture
async def family(tmp_path):
    db = tmp_path / "owlet.sqlite3"
    store, auth = ReadingStore(db), AuthStore(db)
    await store.init()
    owner, session = await make_user(auth, "owner@example.test")
    other, other_session = await make_user(auth, "other@example.test")
    mine = await store.create_account(email="sock@example.test", user_id=owner["id"])
    await store.create_account(email="other@example.test", user_id=other["id"])
    settings = Settings(_env_file=None, DATABASE_PATH=db)
    app = create_app(store=store, settings=settings, start_poller=False, auth_store=auth)
    return store, app, mine["id"], session, other_session


def days_ago(days):
    return datetime.now(UTC) - timedelta(days=days)


def carried(app, session, hours=336):
    with client_for(app, session) as client:
        return client.get(f"/api/events?hours={hours}").json()["oxygen_on_before"]


@pytest.mark.asyncio
async def test_oxygen_left_on_before_the_window_is_reported(family):
    store, app, account, session, other_session = family
    await store.create_care_event(account_id=account, at=days_ago(40), kind="O₂ off")
    mark = await store.create_care_event(account_id=account, at=days_ago(20), kind="O₂ on", note="0.5 L")
    await store.create_care_event(account_id=account, at=days_ago(16), kind="Feeding")
    assert [(m["id"], m["note"]) for m in carried(app, session)] == [(mark["id"], "0.5 L")]
    assert carried(app, session, hours=24 * 30) == []   # inside the window: in "events" already
    assert carried(app, other_session) == []


@pytest.mark.asyncio
async def test_oxygen_switched_off_before_the_window_is_not(family):
    store, app, account, session, _ = family
    await store.create_care_event(account_id=account, at=days_ago(20), kind="O₂ on")
    await store.create_care_event(account_id=account, at=days_ago(15), kind="O₂ off")
    assert carried(app, session) == []
