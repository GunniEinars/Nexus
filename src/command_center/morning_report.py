"""Morning report: what happened overnight, assembled from content-free records only (FINISH_PLAN G8, N06).

:func:`build` produces exactly the ``MorningReport`` shape the app declares in
``apps/desktop/src/api/bridge.ts``:

* ``done`` -- tasks whose latest history entry after ``since_utc`` leaves them merged or accepted; the title is the
  task branch humanised, and the evidence is the test result named in that last history note when there is one
  (``tests 12 passed``, ``pytest -q: 26 passed``), else ``"merged"``;
* ``rejected`` -- tasks whose latest entry leaves them rejected or needing a fix, with the note as the reason;
* ``parked`` -- tasks whose latest entry leaves them on hold, parked or failed to dispatch, with the note as the
  reason;
* ``usage`` -- :func:`usage_report.summarize` over ``<state_dir>/dcc.sqlite3`` for the same window;
* ``hours_unattended`` -- hours between ``since_utc`` and the newest event in the store, or ``None`` when the store
  is missing, empty or unreadable;
* ``autopilot`` -- optional (plan section 7.2, D188): ``None`` when no run record is given, otherwise the run from
  ``orch.autopilot_view`` summarised in one plain-English line. It is omitted when the caller does not pass the
  optional input at all, so the existing report shape and behaviour are unchanged for callers that never use it.

Read-only and content-free. This module reads ``tasks.json`` (the supervisor's own export) and one number from the
event store (the newest ``observed_at_utc``); the store is opened through a read-only URI (``mode=ro``) so nothing
here can change it. It never reads message content, transcripts, ``event_content``, ``logs`` or any other file.
Standard library only.

Decisions taken alone (the assignment left them open):

* A task is in the report only when its **latest** history entry comes after ``since_utc`` and that entry leaves it in
  one of the three outcome categories. A task rejected and then fixed and merged overnight therefore appears once, as
  done; a task rejected and set back to work (``READY``/``CONTINUE``) is still in progress and is not listed.
* The category comes from the entry's explicit ``actor -> STATE`` target when it has one, else from the task's current
  state. Direct state assignments (``HOLD`` on a refused provider, ``DISPATCH_FAILED``) write a plain note without an
  arrow, so the current state is the only honest signal for them.
* "Humanised" replaces ``-``, ``_``, ``/``, ``.`` and whitespace runs with single spaces and upper-cases the first
  character only, so identifiers stay intact: ``n06-morning-report`` becomes ``N06 morning report``. A task with no
  branch uses its id the same way.
* A reason or evidence is the last history note with the ``actor -> STATE`` prefix removed; ``"merged"`` is the
  evidence when the note names no test result. An empty note falls back to the state name rather than an invented
  sentence.
* Malformed or missing ``tasks.json``, a history that is not a list, unparseable history lines, an unparseable
  ``since_utc`` and a missing/malformed store all yield empty lists, zeroed usage and ``None`` -- ``build`` never
  raises. ``usage_report.summarize`` itself raises on a file that is not a database, so its call is guarded here (the
  module itself is not changed).
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import usage_report

DONE_STATES = frozenset({"MERGED", "ACCEPTED"})
REJECTED_STATES = frozenset({"REJECTED", "NEEDS_FIX"})
PARKED_STATES = frozenset({"HOLD", "PARKED", "DISPATCH_FAILED"})

_TRANSITION_RE = re.compile(r"^([\w.-]+)\s+->\s*([A-Z][A-Z0-9_]*)\s*(.*)$")
_TEST_WORD_RE = re.compile(r"\b(?:pytest|vitest|tests?)\b", re.IGNORECASE)
_TEST_COUNT_RE = re.compile(r"\b\d+\s+(?:passed|failed|skipped|errors?)\b", re.IGNORECASE)
_TEST_OK_RE = re.compile(r"\b(?:pass(?:ed)?|green)\b", re.IGNORECASE)
_SEPARATOR_RE = re.compile(r"[-_/.\s]+")

_MAX_NOTE = 300
_UNSET = object()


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


def _readonly_uri(path: Path) -> str:
    return "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"


def _humanise(value: object) -> str:
    """Branch or task id to words for the owner; ``None``/blank becomes ``""``."""
    if not isinstance(value, str):
        return ""
    words = [word for word in _SEPARATOR_RE.split(value.strip()) if word]
    if not words:
        return ""
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def _history_entries(task: dict) -> list[tuple[datetime, str]]:
    """Parse the leading ISO timestamp of each history line, dropping lines that carry none."""
    raw = task.get("history")
    if not isinstance(raw, list):
        return []
    entries: list[tuple[datetime, str]] = []
    for line in raw:
        if not isinstance(line, str):
            continue
        stamp, _sep, text = line.partition(" ")
        moment = _parse_instant(stamp)
        if moment is not None:
            entries.append((moment, text.strip()))
    return entries


def _transition_target(text: str) -> str | None:
    """The state a ``set_task_state`` history line names (``architect -> MERGED ...``), if any."""
    match = _TRANSITION_RE.match(text)
    return match.group(2) if match else None


def _note(text: str) -> str:
    """The human part of a history line, without the ``actor -> STATE`` prefix."""
    match = _TRANSITION_RE.match(text)
    note = (match.group(3) if match else text).strip()
    return note[:_MAX_NOTE]


def _test_evidence(note: str) -> str:
    """The test-result fragment of a note, or ``"merged"`` when the note names no test result."""
    count = _TEST_COUNT_RE.search(note)
    word = _TEST_WORD_RE.search(note)
    if count is not None:
        start = word.start() if word is not None and word.start() <= count.start() else count.start()
        return note[start:start + _MAX_NOTE].strip()
    if word is not None and _TEST_OK_RE.search(note):
        return note[word.start():word.start() + _MAX_NOTE].strip()
    return "merged"


def _state(task: dict) -> str:
    value = task.get("state")
    return value.strip().upper() if isinstance(value, str) else ""


def _category(state: str) -> str | None:
    if state in DONE_STATES:
        return "done"
    if state in REJECTED_STATES:
        return "rejected"
    if state in PARKED_STATES:
        return "parked"
    return None


def _load_tasks(state_dir: Path) -> dict:
    """``tasks.json`` as a dict; a missing, unreadable or malformed file is an empty registry (never raises)."""
    try:
        raw = (state_dir / "tasks.json").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _empty_usage(note: str) -> dict:
    """A zeroed usage report in the ``UsageReport`` shape for a store that cannot be read at all."""
    group = {
        "steps": 0,
        **{key: 0 for key in usage_report.TOKEN_KEYS},
        "tokens_label": usage_report.TOKENS_LABEL,
        "cost": None,
        "cost_label": usage_report.COST_LABEL_UNMEASURED,
    }
    return {"totals": dict(group), "by_role": {}, "by_model": {}, "by_task": {}, "notes": [note]}


def _usage_report(db_path: Path, since_utc: str) -> dict:
    """The usage window through the existing module; a store that cannot be read yields zeros plus a note."""
    try:
        return usage_report.summarize(db_path, since_utc=since_utc)
    except (sqlite3.Error, OSError, ValueError):
        return _empty_usage("the store could not be read; usage is not available")


def _hours_unattended(db_path: Path, since: datetime | None) -> float | None:
    """Hours from ``since`` to the newest stored event, read-only; ``None`` when there is no usable answer."""
    if since is None or not db_path.exists():
        return None
    try:
        conn = sqlite3.connect(_readonly_uri(db_path), uri=True)
    except (sqlite3.Error, OSError):
        return None
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone() is None:
            return None
        row = conn.execute("SELECT MAX(observed_at_utc) FROM events").fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    latest = _parse_instant(row[0]) if row else None
    if latest is None:
        return None
    return round(max(0.0, (latest - since).total_seconds() / 3600.0), 3)


def _optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _autopilot_section(run: object) -> dict | None:
    """The report's Autopilot section: ``None`` for no run, else the view fields plus one plain-English summary."""
    if run is None:
        return None
    if not isinstance(run, dict):
        return None
    active = bool(run.get("active"))
    limit = _optional_text(run.get("limit")) or ""
    started_utc = _optional_text(run.get("started_utc"))
    ended_utc = _optional_text(run.get("ended_utc"))
    end_reason = _optional_text(run.get("end_reason"))
    if active:
        summary = (f"Autopilot is still running until {limit}." if limit
                   else "Autopilot is still running (run limit not recorded).")
    elif end_reason:
        summary = (f"Autopilot ran until {end_reason} ({limit})." if limit
                   else f"Autopilot ran until {end_reason} (run limit not recorded).")
    else:
        summary = (f"Autopilot ended (reason not recorded; limit: {limit})." if limit
                   else "Autopilot ended (reason and run limit not recorded).")
    return {
        "active": active,
        "limit": limit,
        "started_utc": started_utc,
        "ended_utc": ended_utc,
        "end_reason": end_reason,
        "summary": summary,
    }


def build(state_dir: Path, since_utc: str, autopilot: object = _UNSET) -> dict:
    """Assemble the morning report for one project state folder and one window start (see the module docstring)."""
    state_dir = Path(state_dir)
    label = since_utc if isinstance(since_utc, str) else ""
    since = _parse_instant(since_utc)

    done: list[dict] = []
    rejected: list[dict] = []
    parked: list[dict] = []

    if since is not None:
        tasks = _load_tasks(state_dir)
        for task_id in sorted(tasks):
            task = tasks[task_id]
            if not isinstance(task, dict):
                continue
            entries = _history_entries(task)
            if not entries or entries[-1][0] <= since:
                continue
            last_text = entries[-1][1]
            target = _transition_target(last_text) or _state(task)
            category = _category(target)
            if category is None:
                continue
            if category == "done":
                done.append({
                    "task": task_id,
                    "title": _humanise(task.get("branch")) or _humanise(task_id),
                    "evidence": _test_evidence(_note(last_text)),
                })
            else:
                reason = _note(last_text) or target
                (rejected if category == "rejected" else parked).append({"task": task_id, "reason": reason})

    usage = _usage_report(state_dir / "dcc.sqlite3", since_utc)
    report = {
        "since_utc": label,
        "done": done,
        "rejected": rejected,
        "parked": parked,
        "usage": usage,
        "hours_unattended": _hours_unattended(state_dir / "dcc.sqlite3", since),
    }
    if autopilot is not _UNSET:
        report["autopilot"] = _autopilot_section(autopilot)
    return report
