"""Worker statistics for the morning report: how busy the worker slots were in one window (N70).

:func:`stats` derives runs from the task registry the supervisor already exports (``tasks.json``), whose shape is
``{task_id: {"state": ..., "attempts": int, "history": ["<ISO> <text>", ...]}}``. A run begins at a history line whose
text contains ``dispatched attempt`` and ends at the **next** history line for that task (whatever it says:
``WORKER_DONE``, ``WORKER_FAILED``, ``WORKER_STOPPED``, ``CONTINUE``, ``RETRY_WAIT``, ...), or at ``until_utc`` when
that dispatch line is the task's last one -- the run is still in flight.

The returned shape::

    {"runs": n, "busy_s": total, "parallel_avg": busy_s / window_s,
     "idle_slot_s": slots * window_s - busy_s (never below 0), "max_parallel": int,
     "per_task": {id: {"runs", "busy_s", "attempts"}},
     "longest": [top 5 (id, seconds)]}

Read-only and content-free: this module only looks at the registry mapping it is handed. It never reads a file,
message content, a transcript or a ``logs`` folder. Standard library only.

Decisions taken alone (the assignment left them open):

* A run interval is clipped to ``[since_utc, until_utc]``; only the clipped portion counts toward ``busy_s``,
  ``per_task``, ``longest`` and ``max_parallel``. A run that touches the window boundary with zero duration is not a
  run in the window and is not counted.
* ``runs`` counts runs whose clipped length is positive (a run that started before the window and finished inside it,
  or crosses either edge, still counts once).
* ``max_parallel`` is the peak number of clipped intervals alive at one instant. Intervals are half-open
  ``[start, end)``, so a run that ends exactly when another starts does not count as overlapping; ties are resolved by
  processing ends before starts.
* ``per_task`` lists only tasks with at least one run in the window, sorted by task id. Its ``attempts`` is the
  registry's own ``attempts`` counter (the total ever recorded for the task, not just in the window); a missing or
  non-numeric value reads as 0.
* ``longest`` is the five longest individual runs in the window (not per-task totals), as ``(task_id, seconds)`` tuples,
  highest first, ties broken by task id then start time so the order is deterministic.
* Seconds and the average are rounded to 3 and 6 decimal places respectively; history timestamps are second-granular,
  so this only removes floating-point noise. ``slots`` is coerced to a non-negative integer.
* Unparseable timestamps are dropped, so "the next line" means the next *parseable* history line. A dispatched line
  with no parseable timestamp cannot start a run. An unparseable, missing or reversed window (``until <= since``)
  yields the zeroed result and never raises.
"""
from __future__ import annotations

from datetime import datetime, timezone

_DISPATCH_MARK = "dispatched attempt"
_LONGEST_LIMIT = 5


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


def _attempts(task: dict) -> int:
    """The registry's attempt counter, or 0 when it is absent or not a number."""
    value = task.get("attempts")
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _runs_for_task(entries: list[tuple[datetime, str]], until: datetime) -> list[tuple[datetime, datetime]]:
    """Every run interval (``[start, end]``, unclipped) for one task, in history order."""
    runs: list[tuple[datetime, datetime]] = []
    for index, (moment, text) in enumerate(entries):
        if _DISPATCH_MARK not in text.lower():
            continue
        end = entries[index + 1][0] if index + 1 < len(entries) else until
        runs.append((moment, end))
    return runs


def _empty() -> dict:
    """The zeroed result for an empty or unusable window."""
    return {"runs": 0, "busy_s": 0.0, "parallel_avg": 0.0, "idle_slot_s": 0.0,
            "max_parallel": 0, "per_task": {}, "longest": []}


def _max_parallel(intervals: list[tuple[datetime, datetime]]) -> int:
    """Peak number of half-open intervals alive at once (ends processed before starts at the same instant)."""
    events: list[tuple[datetime, int]] = []
    for start, end in intervals:
        events.append((start, 1))
        events.append((end, -1))
    events.sort(key=lambda item: (item[0], item[1]))
    active = 0
    peak = 0
    for _moment, delta in events:
        active += delta
        if active > peak:
            peak = active
    return peak


def stats(tasks: dict, since_utc: str, until_utc: str, slots: int) -> dict:
    """Worker-slot statistics for ``[since_utc, until_utc]`` from a task registry (see the module docstring)."""
    since = _parse_instant(since_utc)
    until = _parse_instant(until_utc)
    if since is None or until is None or until <= since:
        return _empty()

    try:
        slot_count = max(0, int(slots))
    except (TypeError, ValueError):
        slot_count = 0

    window_s = (until - since).total_seconds()
    if window_s <= 0:
        return _empty()

    if not isinstance(tasks, dict):
        tasks = {}

    clipped: list[tuple[str, datetime, datetime]] = []
    per_task: dict[str, dict] = {}

    for task_id in sorted(tasks):
        task = tasks[task_id]
        if not isinstance(task, dict):
            continue
        task_runs: list[tuple[datetime, datetime]] = []
        for start, end in _runs_for_task(_history_entries(task), until):
            lo = start if start > since else since
            hi = end if end < until else until
            if hi <= lo:
                continue
            task_runs.append((lo, hi))
            clipped.append((task_id, lo, hi))
        if not task_runs:
            continue
        task_busy = sum((hi - lo).total_seconds() for lo, hi in task_runs)
        per_task[task_id] = {"runs": len(task_runs), "busy_s": round(task_busy, 3), "attempts": _attempts(task)}

    busy_s = sum((hi - lo).total_seconds() for _tid, lo, hi in clipped)
    idle_slot_s = max(0.0, slot_count * window_s - busy_s)
    intervals = [(lo, hi) for _tid, lo, hi in clipped]
    longest = sorted(((tid, (hi - lo).total_seconds(), lo) for tid, lo, hi in clipped),
                     key=lambda item: (-item[1], item[0], item[2]))

    return {
        "runs": len(clipped),
        "busy_s": round(busy_s, 3),
        "parallel_avg": round(busy_s / window_s, 6),
        "idle_slot_s": round(idle_slot_s, 3),
        "max_parallel": _max_parallel(intervals),
        "per_task": per_task,
        "longest": [(tid, round(seconds, 3)) for tid, seconds, _start in longest[:_LONGEST_LIMIT]],
    }
