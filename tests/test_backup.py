import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app import backup
from app.auth_store import AuthStore
from app.main import create_app
from app.models import OwletReading
from app.store import ReadingStore
from tests.conftest import client_for, make_user
from tests.conftest import test_settings as _test_settings


async def _database_with_readings(tmp_path, count=5):
    store = ReadingStore(tmp_path / "owlet.sqlite3")
    await store.init()
    account = await store.create_account(email="sock@example.test")
    now = datetime.now(UTC)
    for index in range(count):
        await store.insert_reading(
            OwletReading(
                device_serial="SIM1",
                recorded_at=now - timedelta(seconds=5 * index),
                heart_rate=120,
                oxygen_saturation=98,
            ),
            account_id=account["id"],
        )
    return store


def _reading_count(path):
    with sqlite3.connect(path) as db:
        return db.execute("select count(*) from readings").fetchone()[0]


@pytest.mark.asyncio
async def test_backup_is_off_by_default(tmp_path):
    store = await _database_with_readings(tmp_path)
    assert _test_settings().database_backup_keep == 0
    assert backup.run_backup(store.db_path, keep=0) is None
    assert not backup.backup_dir(store.db_path).exists()


@pytest.mark.asyncio
async def test_backup_copies_the_live_database_once_per_day(tmp_path):
    store = await _database_with_readings(tmp_path, count=5)
    day = datetime(2026, 1, 10, 3, tzinfo=UTC)

    created = backup.run_backup(store.db_path, keep=3, now=day)

    assert created is not None and created.name == "owlet-2026-01-10.sqlite3"
    assert _reading_count(created) == 5
    assert created.stat().st_mode & 0o777 == 0o600
    # Same day again: nothing new is written, the first copy stays.
    assert backup.run_backup(store.db_path, keep=3, now=day + timedelta(hours=5)) is None
    assert [path.name for path in backup.list_backups(store.db_path)] == ["owlet-2026-01-10.sqlite3"]
    # The live database is untouched and still usable.
    assert _reading_count(store.db_path) == 5


@pytest.mark.asyncio
async def test_backup_keeps_only_the_newest_copies(tmp_path):
    store = await _database_with_readings(tmp_path)
    start = datetime(2026, 1, 10, 3, tzinfo=UTC)
    for offset in range(5):
        backup.run_backup(store.db_path, keep=3, now=start + timedelta(days=offset))

    names = [path.name for path in backup.list_backups(store.db_path)]
    assert names == ["owlet-2026-01-12.sqlite3", "owlet-2026-01-13.sqlite3", "owlet-2026-01-14.sqlite3"]


@pytest.mark.asyncio
async def test_failed_backup_leaves_older_copies_and_no_partial_file(tmp_path, monkeypatch):
    store = await _database_with_readings(tmp_path)
    start = datetime(2026, 1, 10, 3, tzinfo=UTC)
    backup.run_backup(store.db_path, keep=1, now=start)

    def broken(self, target, **kwargs):
        raise sqlite3.OperationalError("disk full")

    class Failing(sqlite3.Connection):
        backup = broken

    real_connect = sqlite3.connect
    monkeypatch.setattr(
        backup.sqlite3, "connect", lambda *a, **k: real_connect(*a, factory=Failing, **k)
    )
    with pytest.raises(sqlite3.OperationalError):
        backup.run_backup(store.db_path, keep=1, now=start + timedelta(days=1))

    folder = backup.backup_dir(store.db_path)
    assert sorted(path.name for path in folder.iterdir()) == ["owlet-2026-01-10.sqlite3"]


@pytest.mark.asyncio
async def test_unrelated_files_in_the_backup_folder_are_never_deleted(tmp_path):
    store = await _database_with_readings(tmp_path)
    folder = backup.backup_dir(store.db_path)
    folder.mkdir()
    (folder / "notes.txt").write_text("mine")
    (folder / "owlet-manual.sqlite3").write_text("mine")
    start = datetime(2026, 1, 10, 3, tzinfo=UTC)
    for offset in range(3):
        backup.run_backup(store.db_path, keep=1, now=start + timedelta(days=offset))

    assert sorted(path.name for path in folder.iterdir()) == [
        "notes.txt",
        "owlet-2026-01-12.sqlite3",
        "owlet-manual.sqlite3",
    ]


@pytest.mark.asyncio
async def test_health_reports_the_newest_backup(tmp_path):
    store = await _database_with_readings(tmp_path)
    auth = AuthStore(store.db_path)
    _, session = await make_user(auth, "owner@example.test")
    settings = _test_settings(DATABASE_PATH=store.db_path, DATABASE_BACKUP_KEEP=2)
    app = create_app(store=store, settings=settings, start_poller=False, auth_store=auth)

    with client_for(app, session) as client:
        before = client.get("/api/health").json()
        backup.run_backup(store.db_path, keep=2)
        after = client.get("/api/health").json()

    assert before["database_backups"] is True and before["last_database_backup"] is None
    assert after["last_database_backup"]


@pytest.mark.asyncio
async def test_a_copy_dated_ahead_never_costs_todays_copy(tmp_path):
    store = await _database_with_readings(tmp_path)
    backup.run_backup(store.db_path, keep=1, now=datetime(2027, 1, 1, 3, tzinfo=UTC))  # clock was wrong once

    created = backup.run_backup(store.db_path, keep=1, now=datetime(2026, 1, 10, 3, tzinfo=UTC))

    assert created is not None and created.exists()
    names = [path.name for path in backup.list_backups(store.db_path)]
    assert names == ["owlet-2026-01-10.sqlite3", "owlet-2027-01-01.sqlite3"]


@pytest.mark.asyncio
async def test_no_copy_when_the_disk_is_nearly_full(tmp_path, monkeypatch):
    store = await _database_with_readings(tmp_path)
    start = datetime(2026, 1, 10, 3, tzinfo=UTC)
    backup.run_backup(store.db_path, keep=3, now=start)
    real = backup.shutil.disk_usage
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda path: real(path)._replace(free=1024))

    with pytest.raises(OSError):
        backup.run_backup(store.db_path, keep=3, now=start + timedelta(days=1))

    folder = backup.backup_dir(store.db_path)
    assert sorted(path.name for path in folder.iterdir()) == ["owlet-2026-01-10.sqlite3"]
