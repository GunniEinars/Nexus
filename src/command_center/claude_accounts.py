"""G5/CP17: read the owner's Claude account folders and their usage windows, without ever reading a sign-in.

The owner keeps isolated Claude Code config folders under ``<data root>/claude/<name>`` (D166). This module is
read-only and standard-library only:

* :func:`accounts` lists each folder and says whether that folder carries a ``.credentials.json`` file. It calls only
  ``Path.is_file()`` on that name: the file is never opened, read, sized or copied, because the sign-in is
  credential material. The matching folder for the run's ``CLAUDE_CONFIG_DIR`` is marked ``active`` (case-insensitive,
  normalised Windows paths).
* :func:`latest_windows` reads Claude Code's own ``rate_limit_event`` from stream-json lines: only the last such event
  counts, and only the numeric ``rate_limit_info.unifiedWindows`` windows are returned. Malformed lines are skipped
  and the function never raises. Nothing else in a line is copied, so no message content or transcript text leaves it.
* :func:`usage_for` picks the newest stream-json file whose recorded config folder is the account's and returns that
  file's windows. The caller supplies the files; this module never scans a state or log directory.

``accounts`` reports the folder facts plus ``None`` usage fields; the caller fills them from :func:`usage_for` (the
folder listing has no log paths of its own). A window that the account has not reported (or whose ``utilization`` is
not a real number) is ``None`` rather than an invented figure. ``resetsAt`` is epoch seconds (a milliseconds value is
also accepted, as the supervisor's own limit reader does); an absent or unparseable reset is ``None``.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

CREDENTIALS_FILE = ".credentials.json"


def _normal(path: str | os.PathLike[str]) -> str:
    """A comparable absolute path: Windows-normalised and case-insensitive."""
    return os.path.normcase(os.path.normpath(os.path.abspath(os.fspath(path)))).casefold()


def _number(value: object) -> float | None:
    """A real JSON number as ``float`` (``bool`` is an ``int`` subclass but is not a utilisation)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _epoch(value: object) -> float | None:
    """``resetsAt`` as epoch seconds: a number (seconds, or milliseconds when clearly too large) or an ISO string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        if seconds <= 0:
            return None
        return seconds / 1000.0 if seconds > 1e11 else seconds
    if isinstance(value, str):
        text = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            moment = datetime.fromisoformat(text)
        except (TypeError, ValueError, OverflowError):
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    return None


def _utc(value: object) -> str | None:
    """An epoch or ISO-8601 value as a ``...Z`` UTC string, or ``None`` when it cannot be read."""
    seconds = _epoch(value)
    if seconds is None:
        return None
    try:
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    except (OverflowError, OSError, ValueError):
        return None


def _window(raw: object) -> dict | None:
    """One ``unifiedWindows`` entry as ``{utilization, resets_utc, status}``, or ``None`` when it is not reported."""
    if not isinstance(raw, dict):
        return None
    utilization = _number(raw.get("utilization"))
    if utilization is None:
        return None
    status = raw.get("status")
    return {
        "utilization": utilization,
        "resets_utc": _utc(raw.get("resetsAt")),
        "status": status if isinstance(status, str) else "",
    }


def _observed(event: dict) -> str | None:
    for key in ("written_at", "timestamp"):
        observed = _utc(event.get(key))
        if observed is not None:
            return observed
    return None


def accounts(data_root: Path, active_dir: str | None) -> list[dict]:
    """One entry per ``<data_root>/claude/<name>`` folder, in case-insensitive name order.

    ``signed_in`` is only ``(folder / ".credentials.json").is_file()``; that file is never opened or read. ``active``
    is true when the folder is the run's config folder (case-insensitive, normalised). Usage fields are ``None`` here;
    the caller fills them with :func:`usage_for`. A missing or unreadable ``claude`` folder yields an empty list.
    """
    try:
        target = _normal(active_dir) if active_dir is not None else None
    except TypeError:
        target = None
    try:
        folders = sorted((entry for entry in (Path(data_root) / "claude").iterdir() if entry.is_dir()),
                         key=lambda entry: entry.name.casefold())
    except OSError:
        return []
    result: list[dict] = []
    for folder in folders:
        result.append({
            "name": folder.name,
            "signed_in": (folder / CREDENTIALS_FILE).is_file(),
            "active": target is not None and _normal(folder) == target,
            "five_hour": None,
            "seven_day": None,
            "observed_utc": None,
        })
    return result


def latest_windows(lines: Iterable[str]) -> dict | None:
    """The last ``rate_limit_event`` line's unified windows, or ``None`` when no such event exists.

    Returns ``{"five_hour": w | None, "seven_day": w | None, "observed_utc": ISO | None}`` where each ``w`` is
    ``{"utilization": float, "resets_utc": ISO | None, "status": str}``. Lines that are not a JSON object, or whose
    ``rate_limit_info`` is not an object, are skipped; the last event carrying a ``rate_limit_info`` object wins even
    when its ``unifiedWindows`` is absent (that account has not reported those windows yet). Never raises.
    """
    chosen: dict | None = None
    try:
        iterator = iter(lines)
    except TypeError:
        return None
    for line in iterator:
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(event, dict) and event.get("type") == "rate_limit_event" \
                and isinstance(event.get("rate_limit_info"), dict):
            chosen = event
    if chosen is None:
        return None
    info = chosen["rate_limit_info"]
    windows = info.get("unifiedWindows") if isinstance(info.get("unifiedWindows"), dict) else {}
    return {
        "five_hour": _window(windows.get("five_hour")),
        "seven_day": _window(windows.get("seven_day")),
        "observed_utc": _observed(chosen),
    }


def usage_for(account_dir: str, logs: list[tuple[Path, str | None]]) -> dict | None:
    """The newest supplied stream-json file whose config folder is ``account_dir``, read with :func:`latest_windows`.

    ``logs`` is a list of ``(stream-json file, config dir that run used)``. Files whose config dir is ``None`` or a
    different folder are ignored; the remaining candidates are compared by modification time and only the newest is
    read. No match, an unreadable file, or a newest file without a rate-limit event yields ``None``. Never raises.
    """
    try:
        target = _normal(account_dir)
    except TypeError:
        return None
    newest: Path | None = None
    newest_mtime: float | None = None
    for entry in logs or ():
        try:
            path, config_dir = entry
        except (TypeError, ValueError):
            continue
        if config_dir is None:
            continue
        try:
            if _normal(config_dir) != target:
                continue
        except TypeError:
            continue
        try:
            candidate = Path(path)
            mtime = candidate.stat().st_mtime
        except (OSError, TypeError, ValueError):
            continue
        if newest is None or newest_mtime is None or mtime > newest_mtime:
            newest, newest_mtime = candidate, mtime
    if newest is None:
        return None
    try:
        with newest.open("r", encoding="utf-8", errors="replace") as stream:
            return latest_windows(stream)
    except OSError:
        return None
