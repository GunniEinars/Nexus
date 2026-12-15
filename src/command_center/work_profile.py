"""The "While I'm working" profile (plan APP_VISION_GAP 7.3; base: temporary settings D186).

A profile is a named bundle of runtime settings applied temporarily through the owner's existing expiring-settings
mechanism (`set_runtime_settings` with `allow_expiring`). Pure standard library, no I/O: the desktop, mobile app or
command path builds the payload here and sends it to the normal owner command.
"""
from __future__ import annotations

from datetime import datetime, timezone

import runtime_settings as rs

#: profile name -> bare setting overrides. "away" has none: back to the owner's normal settings.
#: `max_workers` is not a key in runtime_settings.REGISTRY, so the "working" profile only carries the
#: registered reserve; a one-worker cap cannot be expressed as an owner runtime setting yet.
PROFILES: dict[str, dict] = {
    "working": {"principal_weekly_reserve": 0.70},
    "away": {},
}


def _aware_utc(moment: datetime) -> datetime:
    if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("until_utc must be a timezone-aware datetime")
    return moment.astimezone(timezone.utc)


def profile_settings(name: str, until_utc: datetime, current: dict) -> dict:
    """The `set_runtime_settings` payload that applies profile `name` until `until_utc`."""
    if name not in PROFILES:
        raise ValueError(f"unknown work profile: {name!r}")
    until = _aware_utc(until_utc)
    if until <= datetime.now(timezone.utc):
        raise ValueError("until_utc must be in the future")
    expires = until.isoformat().replace("+00:00", "Z")
    current = current or {}
    payload: dict[str, dict] = {}
    for key, value in PROFILES[name].items():
        entry: dict = {"value": value, "expires_utc": expires}
        if key in current:
            entry["revert_to"] = current[key]
        payload[key] = entry
    return payload


def describe(name: str) -> str:
    """One plain-English line for the owner describing what profile `name` actually sets."""
    if name not in PROFILES:
        raise ValueError(f"unknown work profile: {name!r}")
    settings = PROFILES[name]
    if name == "away":
        return "While you are away: your normal settings apply."
    sentences = []
    reserve = settings.get("principal_weekly_reserve")
    if reserve is not None:
        sentences.append(f"While you work: the principal stops at {reserve * 100:g}% of the weekly allowance.")
    workers = settings.get("max_workers")
    if workers is None:
        sentences.append("The number of workers is not limited by this profile yet.")
    else:
        sentences.append(f"At most {workers} worker{'s' if workers != 1 else ''} run at a time.")
    return " ".join(sentences)
