"""Merge-gate summary (N69): the evidence behind the morning report's gate rows.

The supervisor records every merge gate under ``<state>/verify/`` as ``GATE-<head[:12]>.json`` (``orch.py``) and
writes the gate's own pytest output beside it as ``GATE-<head[:12]>.out``. :func:`summarize` reads those files for one
window and returns one entry per gate that **started** at or after ``since_utc``, in time order:

    {"gate": "GATE-...", "started_utc": "2026-12-11T04:00:00Z", "duration_s": 812.4,
     "verdict": "passed" | "failed" | "invalidated" | "running", "head": "<sha>",
     "counts": {"passed": 1956, "failed": 0, "skipped": 59, "xfailed": 0} | None,
     "mode": "targeted" | "full"}

:func:`totals` reduces a list of entries to the count per verdict and the median and maximum duration.

Read-only and standard-library only. It reads nothing but ``GATE-*.json`` and their sibling ``.out`` files; it never
opens a message, a transcript, a ``logs`` folder or any other state file.

Decisions taken alone (the assignment left them open):

* **Verdict**: ``running`` while ``state`` is ``running``. A finished gate is ``invalidated`` when ``ended_by`` is set
  (DCC ended the run: cancelled, timed out, runner lost), when a recorded ``head_after`` differs from ``head_before``
  (the base moved during the run) or when a recorded tree state is not ``clean``; otherwise it is ``failed`` when
  ``exit_code`` is not 0 (a missing exit code is never a pass) and ``passed`` when it is 0. An explicit record
  ``state`` of ``invalidated``/``stale`` is honoured too. ``ended_by`` is the invalidation signal the task names;
  the extra head/tree fields are read when present because real records carry them.
* **Counts** come from pytest's last summary line in the ``.out`` file through the existing
  :func:`receipt_check.parse_pytest_summary` (the same parser the receipt checker uses), projected to the four keys
  the contract names. A missing/unreadable ``.out``, no pytest summary line (for example a gate that failed before
  running the suite), or a summary whose kinds do not map to those four yields ``None`` rather than zeros.
* **Mode** is ``targeted`` when the ``.out`` text contains ``[targeted-gate]`` (the marker ``targeted_gate.py`` prints
  before its first step), otherwise ``full``. A running gate whose ``.out`` is not written yet is therefore reported
  as ``full`` until the marker appears; the absence of evidence is reported as the full suite, never guessed.
* **Time** is parsed for ordering and for the window, then written back as an ISO-8601 UTC instant with a ``Z``
  suffix at second precision (the precision the supervisor writes). A gate at exactly ``since_utc`` is included.
* **Malformed** filenames/records (invalid JSON, not an object, a missing or unparseable ``started``, a missing
  ``state``) are skipped one by one. A missing verify folder, an unparseable ``since_utc``, an unreadable ``.out`` or
  any unexpected value yields an empty/partial result instead of an exception: neither function raises.
* **Durations** in the totals are the entries' numeric ``duration_s`` values (a running gate has none); the median
  of an even number of values is the mean of the middle two, and both are ``None`` when no entry has a duration.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

import receipt_check

#: The verdicts a summary entry may carry, in the order the totals report them.
VERDICTS = ("passed", "failed", "invalidated", "running")

#: The record states that mean a finished gate was invalidated rather than passed or failed.
_INVALID_STATES = frozenset({"invalidated", "stale"})

#: The counts the contract asks for; pytest kinds outside this set are not reported.
_COUNT_KEYS = ("passed", "failed", "skipped", "xfailed")

#: The marker `targeted_gate.py` prints before its first step.
_TARGETED_MARKER = "[targeted-gate]"


def _parse_instant(value: object) -> datetime | None:
    """An ISO-8601 instant as an aware UTC datetime; ``None`` for anything unparseable (never a guessed time)."""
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


def _iso_utc(moment: datetime) -> str:
    """An aware datetime as an ISO-8601 UTC instant with a ``Z`` suffix, at second precision."""
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _number(value: object) -> int | float | None:
    """A non-boolean number as-is, else ``None`` (a JSON ``null`` or a string is not a measured duration)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _verdict(rec: dict) -> str:
    """The verdict for a finished record, mirroring the supervisor's rule (see the module docstring)."""
    state = rec.get("state")
    if isinstance(state, str):
        state = state.strip().lower()
        if state in _INVALID_STATES:
            return "invalidated"
    if rec.get("ended_by") not in (None, ""):
        return "invalidated"
    before, after = rec.get("head_before"), rec.get("head_after")
    if isinstance(after, str) and isinstance(before, str) and after != before:
        return "invalidated"
    for key in ("tree_before", "tree_after"):
        tree = rec.get(key)
        if isinstance(tree, str) and tree.strip() and tree.strip().lower() != "clean":
            return "invalidated"
    if rec.get("exit_code") != 0:
        return "failed"
    return "passed"


def _read_out(path: Path) -> str | None:
    """The gate's output text, or ``None`` when it is missing or cannot be read (a directory, an I/O error)."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return None


def _counts(text: str | None) -> dict | None:
    """The four contract counts from pytest's last summary line, or ``None`` when the text has no such line."""
    if text is None:
        return None
    parsed = receipt_check.parse_pytest_summary(text)
    if parsed is None:
        return None
    return {key: int(parsed.get(key, 0)) for key in _COUNT_KEYS}


def _mode(text: str | None) -> str:
    """``targeted`` when the output carries the targeted gate's marker, else ``full``."""
    return "targeted" if text is not None and _TARGETED_MARKER in text else "full"


def _entry(path: Path, since: datetime) -> tuple[datetime, dict] | None:
    """One summary entry and its instant, or ``None`` for a malformed/out-of-window record (never raises)."""
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(rec, dict):
        return None
    state = rec.get("state")
    if not isinstance(state, str) or not state.strip():
        return None
    moment = _parse_instant(rec.get("started"))
    if moment is None or moment < since:
        return None
    text = _read_out(path.with_suffix(".out"))
    head = rec.get("head_before")
    entry = {
        "gate": path.stem,
        "started_utc": _iso_utc(moment),
        "duration_s": _number(rec.get("duration_s")),
        "verdict": "running" if state.strip().lower() == "running" else _verdict(rec),
        "head": head if isinstance(head, str) else None,
        "counts": _counts(text),
        "mode": _mode(text),
    }
    return moment, entry


def summarize(verify_dir: Path, since_utc: str) -> list[dict]:
    """One entry per ``GATE-*.json`` gate started at or after ``since_utc``, in time order (see the docstring)."""
    since = _parse_instant(since_utc)
    if since is None:
        return []
    try:
        paths = sorted(Path(verify_dir).glob("GATE-*.json"))
    except (OSError, TypeError, ValueError):
        return []
    found: list[tuple[datetime, dict]] = []
    for path in paths:
        try:
            item = _entry(path, since)
        except Exception:  # noqa: BLE001 - a summary of records must never raise on one bad record
            item = None
        if item is not None:
            found.append(item)
    found.sort(key=lambda pair: (pair[0], pair[1]["gate"]))
    return [entry for _moment, entry in found]


def totals(entries: list[dict]) -> dict:
    """Count per verdict plus the median and maximum duration across ``entries``; never raises."""
    counts = {verdict: 0 for verdict in VERDICTS}
    durations: list[float] = []
    try:
        items = list(entries or [])
    except TypeError:
        items = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        verdict = entry.get("verdict")
        if verdict in counts:
            counts[verdict] += 1
        duration = _number(entry.get("duration_s"))
        if duration is not None:
            durations.append(duration)
    median = statistics.median(durations) if durations else None
    maximum = max(durations) if durations else None
    return {**counts, "median_duration_s": median, "max_duration_s": maximum}
