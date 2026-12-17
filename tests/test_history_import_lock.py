"""A large history import must leave room for live readings."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

import app.store as store_module
from app.models import HISTORY_SOURCE, OwletReading
from app.owlet_history import HistoryMinute
from app.store import ReadingStore

START = datetime(2026, 1, 1, tzinfo=UTC)


def minute(i):
    return HistoryMinute(
        recorded_at=START + timedelta(minutes=10 * i), heart_rate=120, oxygen_saturation=97,
        movement=1, sleep_state="8", raw={"source": HISTORY_SOURCE},
    )


@pytest.mark.asyncio
async def test_a_live_reading_gets_in_between_batches(tmp_path, monkeypatch):
    monkeypatch.setattr(store_module, "HISTORY_BATCH_ROWS", 10)
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    account = await store.create_account(email="sock@example.test")
    batches, live_after = [], []
    write = store._upsert_history_batch

    async def counted(*args):
        rows = await write(*args)
        batches.append(rows)
        return rows

    monkeypatch.setattr(store, "_upsert_history_batch", counted)
    importing = asyncio.create_task(
        store.upsert_history_minutes(account["id"], "SAMPLE", (minute(i) for i in range(95)))
    )
    while not batches:
        await asyncio.sleep(0)
    await store.insert_reading(
        OwletReading(device_serial="SAMPLE", recorded_at=START + timedelta(days=30), heart_rate=121,
                     oxygen_saturation=98, battery=70),
        account_id=account["id"],
    )
    live_after.append(len(batches))
    assert await importing == 95
    assert batches == [10] * 9 + [5]
    assert live_after[0] < len(batches)      # stored while the import was still running


@pytest.mark.asyncio
async def test_importing_twice_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(store_module, "HISTORY_BATCH_ROWS", 10)
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    account = await store.create_account(email="sock@example.test")
    rows = [minute(i) for i in range(25)]
    for _ in range(2):
        await store.upsert_history_minutes(account["id"], "SAMPLE", rows)
    assert len(await store.get_readings(hours=None, limit=1000, account_ids=[account["id"]])) == 25
