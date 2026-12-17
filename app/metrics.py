"""Prometheus text exposition of the latest reading per linked account.

For people who want their own charts in Grafana. It carries only numbers the
dashboard already stores, labelled by the account's numeric id: no names, no
e-mail addresses, no device serials. Values from a reading that is stale, or
taken while the sock was off or disconnected, are left out rather than
repeated, so a flat line never stands in for a sock that stopped reporting.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.models import OwletReading
from app.quality import is_offline_reading

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"
MIN_TOKEN_LENGTH = 20
# Older than this, a reading no longer describes "now".
FRESH_SECONDS = 300
# Owlet stamps readings with its own clock, which can run slightly ahead of ours.
CLOCK_SKEW_SECONDS = 30

# (metric, help, attribute, needs the sock to be on and reporting vitals, multiplier)
_GAUGES = (
    ("owlet_heart_rate_bpm", "Pulse rate from the latest reading.", "heart_rate", True, 1),
    ("owlet_oxygen_saturation_percent", "SpO2 from the latest reading.", "oxygen_saturation", True, 1),
    ("owlet_oxygen_saturation_10_reading_average_percent", "Owlet's 10-reading smoothed SpO2.", "oxygen_10_av", True, 1),
    ("owlet_movement", "Movement value reported by the sock.", "movement", True, 1),
    ("owlet_skin_temperature", "Skin temperature reported by the sock.", "skin_temperature", True, 1),
    ("owlet_battery_percent", "Sock battery level.", "battery", False, 1),
    ("owlet_battery_remaining_seconds", "Sock battery time remaining.", "battery_minutes", False, 60),
    ("owlet_signal_strength", "Signal quality between the sock and the Base Station.", "signal_strength", False, 1),
)
_FLAGS = (
    ("owlet_sock_charging", "1 while the sock is on its charger.", lambda r: r.charging),
    ("owlet_sock_off", "1 while Owlet reports the sock as off.", lambda r: r.sock_off),
    ("owlet_sock_disconnected", "1 while Owlet reports the sock as disconnected.", lambda r: r.sock_disconnected),
)


def token_is_usable(token: str | None) -> bool:
    return bool(token) and len(token) >= MIN_TOKEN_LENGTH


def _number(value: Any) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return repr(float(value)) if value != int(value) else str(int(value))


def render_metrics(
    *,
    latest: dict[int, OwletReading | None],
    collecting: bool,
    version: str,
    now: datetime,
) -> str:
    """`latest` maps each linked account id to its newest reading, if any."""
    lines: list[str] = []

    def family(name: str, text: str, samples: list[tuple[str, str]]) -> None:
        if not samples:
            return
        lines.append(f"# HELP {name} {text}")
        lines.append(f"# TYPE {name} gauge")
        lines.extend(f"{name}{labels} {value}" for labels, value in samples)

    safe_version = "".join(ch for ch in version if ch.isalnum() or ch in ".-+_")
    family("owlet_dashboard_info", "Owlet Dashboard version.", [(f'{{version="{safe_version}"}}', "1")])
    family("owlet_collecting", "1 while at least one account is being polled.", [("", "1" if collecting else "0")])
    family("owlet_linked_accounts", "Accounts linked to this dashboard.", [("", str(len(latest)))])

    readings = {account: reading for account, reading in sorted(latest.items()) if reading is not None}
    family(
        "owlet_last_reading_timestamp_seconds",
        "Unix time of the newest stored reading.",
        [(f'{{account="{account}"}}', str(int(reading.recorded_at.timestamp()))) for account, reading in readings.items()],
    )
    fresh = {
        account: reading
        for account, reading in readings.items()
        if -CLOCK_SKEW_SECONDS <= (now - reading.recorded_at).total_seconds() <= FRESH_SECONDS
    }
    for name, text, attribute, needs_vitals, multiplier in _GAUGES:
        samples = []
        for account, reading in fresh.items():
            if needs_vitals and is_offline_reading(reading):
                continue
            raw = getattr(reading, attribute)
            value = _number(raw * multiplier if isinstance(raw, (int, float)) and not isinstance(raw, bool) else raw)
            if value is not None:
                samples.append((f'{{account="{account}"}}', value))
        family(name, text, samples)
    for name, text, flag in _FLAGS:
        family(name, text, [(f'{{account="{account}"}}', "1" if flag(reading) else "0") for account, reading in fresh.items()])
    return "\n".join(lines) + "\n"
