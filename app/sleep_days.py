"""Daily sleep rollups, saved so old days never need their readings re-read.

One row per account and local day in ``sleep_days_v1``. Like the reading
rollups, the table is a rebuildable optimization and never a source of truth:
emptying it loses nothing, and bumping ``VERSION`` recomputes every day.

A day runs midnight to midnight in the account's time zone. Durations use the
same earlier-sample attribution as the rest of the app (nothing is inferred
across gaps over 30 minutes), offline readings are skipped, and oxygen
challenge periods are excluded. A sleep session is a run of light/deep sleep
with pauses of at most ten minutes that lasts at least fifteen, the definition
the evening report already uses for naps; a run crossing midnight is split
there and counts on each side if that part is long enough.

Past days are recomputed when their reading count changes, which is what a
history backfill does, or when what the day is made of does: its bounds (the
account's time zone) or the oxygen challenges inside it. Today is always
computed live and never stored.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any

from app.analytics import (
    AWAKE_STATE,
    MAX_DURATION_GAP_SECONDS,
    _duration_to_next,
    _normalized_sleep_state,
)
from app.config import account_timezone
from app.models import OwletReading
from app.quality import is_offline_reading
from app.store import ReadingStore

logger = logging.getLogger(__name__)

VERSION = 1
MAX_DAYS = 365
REFRESH_SECONDS = 3600
SESSION_PAUSE_SECONDS = 600
SESSION_MIN_SECONDS = 900
DAY_READING_LIMIT = 60_000
_LOOKAHEAD = timedelta(seconds=MAX_DURATION_GAP_SECONDS + 1)
_FIELDS = (
    "sleep_seconds", "light_sleep_seconds", "deep_sleep_seconds", "awake_seconds",
    "measured_seconds", "sleep_sessions", "longest_sleep_seconds",
)


def day_bounds(day: date, tz: tzinfo) -> tuple[datetime, datetime]:
    """UTC start and end of a local calendar day (23 or 25 hours across DST)."""
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start.astimezone(UTC), end.astimezone(UTC)


def summarize_day(readings: list[OwletReading], start: datetime, end: datetime) -> dict[str, int]:
    """Fold time-ordered readings into one day's totals. Readings at or after
    ``end`` only serve to time the last reading before it."""
    totals = dict.fromkeys(_FIELDS, 0)
    run_start: datetime | None = None
    run_end: datetime | None = None

    def close_run() -> None:
        if run_start is not None and run_end is not None:
            length = int((run_end - run_start).total_seconds())
            if length >= SESSION_MIN_SECONDS:
                totals["sleep_sessions"] += 1
                totals["longest_sleep_seconds"] = max(totals["longest_sleep_seconds"], length)

    for index, reading in enumerate(readings):
        moment = reading.recorded_at
        if moment < start or moment >= end or is_offline_reading(reading):
            continue
        # Earlier-sample attribution, as everywhere else: the whole interval
        # counts on the day of the reading that starts it.
        seconds = _duration_to_next(readings, index)
        if seconds <= 0:
            continue
        totals["measured_seconds"] += seconds
        state = _normalized_sleep_state(reading)
        if state in ("8", "15"):
            totals["sleep_seconds"] += seconds
            totals["light_sleep_seconds" if state == "8" else "deep_sleep_seconds"] += seconds
            if run_end is not None and (moment - run_end).total_seconds() > SESSION_PAUSE_SECONDS:
                close_run()
                run_start = None
            if run_start is None:
                run_start = moment
            run_end = moment + timedelta(seconds=seconds)
        elif state == AWAKE_STATE:
            totals["awake_seconds"] += seconds
    close_run()
    return totals


def day_basis(start: datetime, end: datetime, challenges: list[tuple[datetime, datetime]]) -> str:
    """What a day's totals depend on besides its readings. Challenges are cut to
    the day, so one that is still open does not keep changing past days."""
    limit = end + _LOOKAHEAD
    inside = sorted(
        (max(first, start).astimezone(UTC).isoformat(), min(last, limit).astimezone(UTC).isoformat())
        for first, last in challenges
        if first <= limit and last >= start
    )
    return "|".join([start.isoformat(), end.isoformat(), *(f"{first}/{last}" for first, last in inside)])


class SleepDays:
    def __init__(self, store: ReadingStore):
        self.store = store
        self._ready = False

    async def _ensure(self) -> None:
        if self._ready:
            return
        await self.store.init()
        async with self.store._connect() as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS sleep_days_v1 (
                    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                    day TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    readings INTEGER NOT NULL,
                    basis TEXT NOT NULL DEFAULT '',
                    sleep_seconds INTEGER NOT NULL,
                    light_sleep_seconds INTEGER NOT NULL,
                    deep_sleep_seconds INTEGER NOT NULL,
                    awake_seconds INTEGER NOT NULL,
                    measured_seconds INTEGER NOT NULL,
                    sleep_sessions INTEGER NOT NULL,
                    longest_sleep_seconds INTEGER NOT NULL,
                    computed_at TEXT NOT NULL,
                    PRIMARY KEY (account_id, day)
                )
            """)
            columns = {row[1] for row in await (await db.execute("PRAGMA table_info(sleep_days_v1)")).fetchall()}
            if "basis" not in columns:  # saved by an earlier build: those days are recomputed
                await db.execute("ALTER TABLE sleep_days_v1 ADD COLUMN basis TEXT NOT NULL DEFAULT ''")
            await db.execute("""
                CREATE TRIGGER IF NOT EXISTS delete_account_sleep_days_v1
                AFTER DELETE ON accounts
                BEGIN
                    DELETE FROM sleep_days_v1 WHERE account_id = OLD.id;
                END
            """)
            await db.commit()
        self._ready = True

    async def run(self) -> None:
        while True:
            try:
                await self.refresh(datetime.now(UTC))
            except Exception:
                logger.exception("Could not refresh daily sleep rollups")
            await asyncio.sleep(REFRESH_SECONDS)

    async def refresh(self, now: datetime) -> int:
        """Bring every account's finished days up to date. Returns days written."""
        written = 0
        for account in await self.store.list_accounts():
            try:
                written += await self.refresh_account(account, now)
            except Exception:
                logger.exception("Could not refresh daily sleep for account %s", account["id"])
        return written

    async def refresh_account(self, account: dict[str, Any], now: datetime) -> int:
        await self._ensure()
        account_id = int(account["id"])
        tz = account_timezone(account.get("dashboard_preferences") or {})
        today = now.astimezone(tz).date()
        first = await self._first_day(account_id, tz)
        if first is None:
            return 0
        first = max(first, today - timedelta(days=MAX_DAYS))
        saved = await self._saved(account_id)
        challenges = await self.store.get_oxygen_challenge_intervals(account_id=account_id)
        written = 0
        day = first
        while day < today:
            start, end = day_bounds(day, tz)
            # The last reading of a day lasts until the next one, which may be
            # tomorrow's first: count those too, so its arrival updates the day.
            count = await self._count(account_id, start, end + _LOOKAHEAD)
            basis = day_basis(start, end, challenges)
            if saved.get(day.isoformat()) != (VERSION, count, basis):
                await self._write(account_id, day, count, basis, await self._compute(account_id, start, end))
                written += 1
                await asyncio.sleep(0)  # a long first catch-up must not hog the loop
            day += timedelta(days=1)
        return written

    async def read(self, account: dict[str, Any], days: int, now: datetime) -> list[dict[str, Any]]:
        """The last ``days`` local days, oldest first. Saved days come from the
        table; today, and any day not saved as it stands now, is computed from
        readings."""
        await self._ensure()
        account_id = int(account["id"])
        tz = account_timezone(account.get("dashboard_preferences") or {})
        today = now.astimezone(tz).date()
        wanted = [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
        async with self.store._connect() as db:
            cursor = await db.execute(
                f"""
                SELECT day, basis, {', '.join(_FIELDS)} FROM sleep_days_v1
                WHERE account_id = ? AND version = ? AND day >= ?
                """,
                (account_id, VERSION, wanted[0].isoformat()),
            )
            stored = {
                (row[0], row[1]): dict(zip(_FIELDS, row[2:], strict=True)) for row in await cursor.fetchall()
            }
        challenges = await self.store.get_oxygen_challenge_intervals(account_id=account_id)
        out = []
        for day in wanted:
            key = day.isoformat()
            start, end = day_bounds(day, tz)
            saved = stored.get((key, day_basis(start, end, challenges)))
            if day != today and saved is not None:
                out.append({"day": key, "account_id": account_id, "complete": True, **saved})
                continue
            totals = await self._compute(account_id, start, min(end, now) if day == today else end)
            out.append({"day": key, "account_id": account_id, "complete": day != today, **totals})
        return out

    async def _compute(self, account_id: int, start: datetime, end: datetime) -> dict[str, int]:
        rows = await self.store.get_readings_window(
            start=start, end=end + _LOOKAHEAD, limit=DAY_READING_LIMIT, account_ids=[account_id]
        )
        rows = await self.store.exclude_challenge_readings(rows, account_id=account_id)
        return summarize_day(rows, start, end)

    async def _count(self, account_id: int, start: datetime, end: datetime) -> int:
        async with self.store._connect() as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM readings WHERE account_id = ? AND recorded_at >= ? AND recorded_at < ?",
                (account_id, start.isoformat(), end.isoformat()),
            )
            return int((await cursor.fetchone())[0])

    async def _first_day(self, account_id: int, tz: tzinfo) -> date | None:
        async with self.store._connect() as db:
            cursor = await db.execute(
                "SELECT MIN(recorded_at) FROM readings WHERE account_id = ?", (account_id,)
            )
            row = await cursor.fetchone()
        if not row or not row[0]:
            return None
        moment = datetime.fromisoformat(row[0])
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        return moment.astimezone(tz).date()

    async def _saved(self, account_id: int) -> dict[str, tuple[int, int, str]]:
        async with self.store._connect() as db:
            cursor = await db.execute(
                "SELECT day, version, readings, basis FROM sleep_days_v1 WHERE account_id = ?", (account_id,)
            )
            return {row[0]: (int(row[1]), int(row[2]), str(row[3])) for row in await cursor.fetchall()}

    async def _write(
        self, account_id: int, day: date, count: int, basis: str, totals: dict[str, int]
    ) -> None:
        async with self.store._connect() as db:
            await db.execute(
                f"""
                INSERT OR REPLACE INTO sleep_days_v1
                    (account_id, day, version, readings, basis, {', '.join(_FIELDS)}, computed_at)
                SELECT ?, ?, ?, ?, ?, {', '.join('?' for _ in _FIELDS)}, ?
                WHERE EXISTS (SELECT 1 FROM accounts WHERE id = ?)
                """,
                (
                    account_id, day.isoformat(), VERSION, count, basis,
                    *(totals[name] for name in _FIELDS), datetime.now(UTC).isoformat(),
                    account_id,   # it may have been unlinked while the day was computed
                ),
            )
            await db.commit()
