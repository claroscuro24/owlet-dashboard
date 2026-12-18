"""Optional outbound heartbeat, for an external "is it still collecting?" check.

The dashboard cannot report its own outage: if the host loses power or the
collector stalls, nothing here is left running to say so. With ``HEARTBEAT_URL``
set, the server requests that URL every few minutes *only while fresh readings
are arriving*. Point it at a dead man's switch (healthchecks.io, Uptime Kuma's
push monitor, or anything similar that you host) and that service raises the
alarm when the pings stop.

The request is a bare GET: no account, device, or reading data is sent.
"""

from __future__ import annotations

import asyncio
import logging
import urllib.request
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

PING_TIMEOUT_SECONDS = 10
MAX_CLOCK_SKEW_SECONDS = 60


def is_usable_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def reading_age_seconds(latest: str | None, now: datetime) -> float | None:
    """Seconds since the newest stored reading, or None when there is none."""
    if not latest:
        return None
    try:
        moment = datetime.fromisoformat(latest)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return (now - moment).total_seconds()


def _get(url: str) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "owlet-dashboard-heartbeat"})
    with urllib.request.urlopen(request, timeout=PING_TIMEOUT_SECONDS) as response:  # noqa: S310 - operator-set URL
        response.read(64)


async def ping(url: str) -> None:
    await asyncio.to_thread(_get, url)


async def beat_once(
    latest_reading_at: Callable[[], Awaitable[str | None]],
    send: Callable[[], Awaitable[None]],
    *,
    max_reading_age: float,
    now: datetime | None = None,
) -> bool:
    """Send one heartbeat if readings are fresh. Returns whether it was sent."""
    age = reading_age_seconds(await latest_reading_at(), now or datetime.now(UTC))
    # A reading stamped slightly in the future (clock skew) still counts as fresh;
    # one far ahead would otherwise keep the pings going with nothing arriving.
    if age is None or not -MAX_CLOCK_SKEW_SECONDS <= age <= max_reading_age:
        return False
    await send()
    return True


async def run(
    latest_reading_at: Callable[[], Awaitable[str | None]],
    url: str,
    *,
    interval: float,
    max_reading_age: float,
) -> None:
    was_fresh = True
    while True:
        try:
            sent = await beat_once(
                latest_reading_at, lambda: ping(url), max_reading_age=max_reading_age
            )
            if not sent and was_fresh:
                logger.warning("No fresh readings; heartbeat paused until they resume")
            was_fresh = sent
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Never log the URL: it usually carries the monitor's secret token.
            logger.warning("Heartbeat request failed (%s); will retry", type(exc).__name__)
        await asyncio.sleep(interval)
