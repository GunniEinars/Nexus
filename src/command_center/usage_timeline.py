"""Claude usage timeline for the morning report (N67): rate-limit windows over time, from the principal's own output.

:func:`timeline` reads the Claude Code stream-json files the caller names and returns one point per
``{"type": "rate_limit_event"}`` line, in time order:

    {"observed_utc": "...Z", "five_hour": 0.06, "seven_day": 0.91}

``five_hour``/``seven_day`` are the utilizations under ``rate_limit_info.unifiedWindows`` as floats (``None`` when
that window is absent or its ``utilization`` is not a real number). :func:`hourly` turns such points into the row-per-
hour series the morning report draws: for every full UTC hour between the two bounds, the last known point at or
before that hour.

This module only opens the files it is given; it never lists or scans a directory, never reads a ``logs`` folder on
its own, and copies nothing from a line except the event type and those numeric windows. It is read-only, standard
library only, and never raises: malformed lines, unrelated lines, unreadable or missing files, odd window values and
unparseable bounds are skipped (see the notes below).

Decisions taken alone (the assignment left them open):

* **One point per line, even without windows.** Every ``rate_limit_event`` line yields a point; a line whose
  ``rate_limit_info`` or ``unifiedWindows`` is missing still counts, with ``None`` windows, because the assignment says
  one point per line and an absent window must not be invented.
* **Time of a point.** A line carrying ``written_at`` or ``timestamp`` (ISO-8601 or epoch seconds, milliseconds when
  the value is above ``1e11``) uses that instant. Stream-json lines usually carry none, so the file's modification
  time is used. All untimed points of one file therefore share that file's mtime, and the stable time sort keeps the
  line order within the file (the mtime is the time of the file's last point, so the earlier points cannot be
  separated further without inventing times).
* **``since_utc`` is inclusive.** Points at exactly the bound are kept. A missing or unparseable ``since_utc`` adds
  no lower bound (all points are returned) rather than silently discarding data.
* **Utilization is reported, not clamped.** A real finite JSON number (``bool`` excluded) becomes ``float``; a string,
  ``bool``, NaN/Infinity or missing value becomes ``None``. The provider's number is expected in 0..1 and is passed
  through unchanged, so a surprising value is visible rather than hidden by a clamp.
* **Full hours.** :func:`hourly` starts at the first full UTC hour at or after ``start_utc`` and ends at the last full
  hour at or before ``end_utc`` (both inclusive). Each row has ``hour_utc`` plus the last known point's
  ``observed_utc``/``five_hour``/``seven_day``; before any known point the row carries three ``None`` values so the
  hourly axis stays complete. An unparseable bound, a non-dict point or a point with an unparseable time is skipped;
  when ``start_utc`` is after ``end_utc`` the result is empty.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

#: A numeric time above this is read as milliseconds rather than seconds (the same convention as the supervisor).
_EPOCH_MS_THRESHOLD = 1e11

#: Event fields that can carry an observation time; stream-json itself normally carries none.
_TIME_KEYS = ("written_at", "timestamp")


def _parse_instant(value: object) -> datetime | None:
    """An ISO-8601 or epoch value as an aware UTC datetime; ``None`` for anything unusable (never a guessed time)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        if not math.isfinite(seconds) or seconds <= 0:
            return None
        if seconds > _EPOCH_MS_THRESHOLD:
            seconds /= 1000.0
        try:
            return datetime.fromtimestamp(seconds, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _iso(moment: datetime) -> str:
    """A UTC instant in the repository's ``...Z`` seconds form."""
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _utilisation(value: object) -> float | None:
    """A real, finite JSON number as ``float``; ``None`` for a bool, a string, NaN/Infinity or anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _windows(event: dict) -> tuple[float | None, float | None]:
    """``(five_hour, seven_day)`` utilizations from ``rate_limit_info.unifiedWindows`` (``None`` when not reported)."""
    info = event.get("rate_limit_info")
    unified = info.get("unifiedWindows") if isinstance(info, dict) else None
    if not isinstance(unified, dict):
        return None, None

    def utilisation(name: str) -> float | None:
        window = unified.get(name)
        return _utilisation(window.get("utilization")) if isinstance(window, dict) else None

    return utilisation("five_hour"), utilisation("seven_day")


def _event(line: str) -> dict | None:
    """A parsed ``rate_limit_event`` object, or ``None`` for a blank, malformed or unrelated line."""
    if not line or not line.strip():
        return None
    try:
        value = json.loads(line)
    except (TypeError, ValueError):
        return None
    if not isinstance(value, dict) or value.get("type") != "rate_limit_event":
        return None
    return value


def _event_time(event: dict) -> datetime | None:
    """The line's own observation time (``written_at``, else ``timestamp``), or ``None`` when it carries none."""
    for key in _TIME_KEYS:
        moment = _parse_instant(event.get(key))
        if moment is not None:
            return moment
    return None


def _floor_hour(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)


def _ceil_hour(moment: datetime) -> datetime:
    floor = _floor_hour(moment)
    return floor if floor == moment else floor + timedelta(hours=1)


def _hours(first: datetime, last: datetime) -> Iterable[datetime]:
    hour = first
    while hour <= last:
        yield hour
        hour += timedelta(hours=1)


def timeline(files: list[Path], since_utc: str) -> list[dict]:
    """One point per ``rate_limit_event`` line in the supplied files, in time order, at or after ``since_utc``.

    Each point is ``{"observed_utc": str, "five_hour": float | None, "seven_day": float | None}``. A line's own
    ``written_at``/``timestamp`` wins; otherwise the file's modification time is used (all untimed points of a file
    share it, and the stable sort keeps their line order). Missing/unreadable files and malformed or unrelated lines
    are skipped. Never raises.
    """
    since = _parse_instant(since_utc) if since_utc is not None else None
    try:
        paths = list(files or [])
    except TypeError:
        return []

    points: list[tuple[datetime, dict]] = []
    for entry in paths:
        try:
            path = Path(entry)
            mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        except (OSError, TypeError, ValueError, OverflowError):
            continue
        try:
            stream = path.open("r", encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        with stream:
            for line in stream:
                event = _event(line)
                if event is None:
                    continue
                observed = _event_time(event) or mtime
                if since is not None and observed < since:
                    continue
                five_hour, seven_day = _windows(event)
                points.append((observed, {"observed_utc": _iso(observed),
                                          "five_hour": five_hour, "seven_day": seven_day}))

    points.sort(key=lambda item: item[0])
    return [point for _observed, point in points]


def hourly(points: list[dict], start_utc: str, end_utc: str) -> list[dict]:
    """The last known point at or before each full UTC hour from ``start_utc`` to ``end_utc``.

    Each row is ``{"hour_utc": str, "observed_utc": str | None, "five_hour": float | None,
    "seven_day": float | None}``. A point exactly on the hour counts as known for it; before any known point the row
    carries ``None`` values. Unparseable bounds yield ``[]``; malformed points are skipped. Never raises.
    """
    start = _parse_instant(start_utc)
    end = _parse_instant(end_utc)
    if start is None or end is None:
        return []
    first = _ceil_hour(start)
    last = _floor_hour(end)
    if first > last:
        return []

    try:
        supplied = list(points or [])
    except TypeError:
        supplied = []
    known: list[tuple[datetime, dict]] = []
    for point in supplied:
        if not isinstance(point, dict):
            continue
        observed = _parse_instant(point.get("observed_utc"))
        if observed is not None:
            known.append((observed, point))
    known.sort(key=lambda item: item[0])

    rows: list[dict] = []
    index = 0
    for hour in _hours(first, last):
        while index < len(known) and known[index][0] <= hour:
            index += 1
        if index == 0:
            rows.append({"hour_utc": _iso(hour), "observed_utc": None, "five_hour": None, "seven_day": None})
        else:
            observed, point = known[index - 1]
            rows.append({"hour_utc": _iso(hour), "observed_utc": _iso(observed),
                         "five_hour": _utilisation(point.get("five_hour")),
                         "seven_day": _utilisation(point.get("seven_day"))})
    return rows
