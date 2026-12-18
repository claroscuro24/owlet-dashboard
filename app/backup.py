"""Optional daily copies of the SQLite database.

Off unless ``DATABASE_BACKUP_KEEP`` is above zero. Each day's copy is taken with
SQLite's online backup API, so it is consistent while the poller keeps writing,
and lands next to the database in ``backups/``. Older copies beyond the keep
count are removed. A failed copy is logged and retried on the next check; it
never touches the live database or the previous copies.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 3600
FREE_SPACE_MARGIN_BYTES = 200 * 1024 * 1024
_NAME = re.compile(r"^owlet-(\d{4}-\d{2}-\d{2})\.sqlite3$")


def backup_dir(database_path: Path) -> Path:
    return Path(database_path).parent / "backups"


def list_backups(database_path: Path) -> list[Path]:
    """Finished daily copies, oldest first."""
    folder = backup_dir(database_path)
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.is_file() and _NAME.match(path.name))


def _copy(database_path: Path, target: Path) -> None:
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    # The live database shares this disk: never fill it up for a copy.
    needed = Path(database_path).stat().st_size
    if shutil.disk_usage(target.parent).free < needed + FREE_SPACE_MARGIN_BYTES:
        raise OSError("not enough free disk space for a database backup")
    try:
        # Read-only source: a backup must never create or alter the live database.
        source_uri = f"{Path(database_path).resolve().as_uri()}?mode=ro"
        with (
            closing(sqlite3.connect(source_uri, uri=True, timeout=30)) as source,
            closing(sqlite3.connect(partial)) as copy,
        ):
            source.backup(copy)
            status = copy.execute("PRAGMA quick_check").fetchone()
            if not status or status[0] != "ok":
                raise sqlite3.DatabaseError(f"backup failed its integrity check: {status}")
        os.chmod(partial, 0o600)
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def run_backup(database_path: Path, *, keep: int, now: datetime | None = None) -> Path | None:
    """Make today's copy if it is missing, then prune. Returns the new copy, if any."""
    if keep <= 0:
        return None
    database_path = Path(database_path)
    if not database_path.is_file():
        return None
    day = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%d")
    folder = backup_dir(database_path)
    target = folder / f"owlet-{day}.sqlite3"
    created = None
    if not target.exists():
        folder.mkdir(parents=True, exist_ok=True)
        _copy(database_path, target)
        created = target
    # Prune only after today's copy exists, so a failing backup never eats old ones.
    # A copy dated ahead of today (the clock was wrong once) takes nobody's place.
    copies = [path for path in list_backups(database_path) if path.name <= target.name]
    for stale in copies[:-keep]:
        stale.unlink(missing_ok=True)
    return created


def last_backup_at(database_path: Path) -> str | None:
    copies = list_backups(database_path)
    if not copies:
        return None
    return datetime.fromtimestamp(max(path.stat().st_mtime for path in copies), UTC).isoformat()


async def run(database_path: Path, *, keep: int, interval: float = CHECK_INTERVAL_SECONDS) -> None:
    """Background loop: check on start, then hourly."""
    while True:
        try:
            created = await asyncio.to_thread(run_backup, database_path, keep=keep)
            if created is not None:
                logger.info("Database backup written: %s", created.name)
        except Exception:
            logger.exception("Database backup failed; will retry")
        await asyncio.sleep(interval)
