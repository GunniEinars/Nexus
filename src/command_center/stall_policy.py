"""Stall alerts and cancel recommendations (CP15 / R11, FINISH_PLAN 2026-12-10).

The liveness report (:mod:`liveness_report`) says which run is ``stalled`` at this instant. This module answers the
next question the supervisor tick needs: how long has it been stalled, is the owner owed an alert, and is it time to
*recommend* cancelling it. It is pure: it reads no file, process, clock or network, and the caller persists the
history map between ticks.

:func:`decide` takes the current ``LivenessInfo`` dict, the caller's persisted history (run id -> first epoch the run
was seen stalled), the current epoch and the two thresholds. It returns::

    {"history": {...}, "alerts": [{"id", "message"}], "recommend_cancel": [{"id", "message"}]}

Rules:

* Only runs whose state is ``stalled`` are considered. A run that is no longer stalled (working, quiet,
  waiting_lane, parked_limit, ended -- or simply gone from the report) is dropped from the returned history.
* A stalled run seen for the first time is recorded at ``now_epoch``; that first sighting is never itself an alert.
* After ``alert_after_s`` seconds in the history the run gets one alert entry: "<who> has shown no output and no CPU
  activity for N minutes".
* After ``cancel_after_s`` seconds it gets one cancel-recommendation entry. **Nothing is cancelled here:** the
  message says cancelling and retrying is recommended, and the owner or principal decides (D34 owns the only
  automatic cancellation mechanism, and this module never touches processes).
* ``id`` is the run id from the liveness entry, so the caller can match an alert to its run and to the history map.
* Every message is plain words for the owner; no ids of internals, no paths.

Local decisions (the assignment left them open):

* **"One alert" is one entry per run per call.** The specified history shape is only "run id -> first stalled
  epoch", so it cannot record "already alerted". ``decide`` therefore reports each qualifying run once per tick while
  it stays stalled; raising the alert is idempotent by id at the writer (:func:`alerts.raise_alert` keeps one alert
  file per id), so the owner still sees one alert, which clears when the run recovers and is dropped from history.
  Adding an "alerted" marker to the history values would change the shape the caller persists and was rejected.
* **Both thresholds are inclusive** (``>= alert_after_s``). At or past ``cancel_after_s`` the run appears in
  ``alerts`` as well as ``recommend_cancel``: it has indeed shown no output for that long, and the recommendation is
  the additional, more urgent fact. A caller that shows only the recommendation is free to ignore the alert entry.
* **Minutes are whole elapsed minutes, rounded down**, matching how long the run has been *observed* stalled
  (never the earlier last-event time). A 900 s silence reads "15 minutes"; 959 s also reads "15 minutes".
* **History values that are not finite numbers are forgotten** and the run is treated as newly seen, so one bad
  persisted value cannot suppress an alert forever or make one fire from a bogus time.
* **Non-finite or non-numeric inputs never raise.** A missing/unusable ``now_epoch`` is treated as ``0.0``; an
  unusable threshold falls back to its default. A negative threshold is clamped to zero (so every stalled run
  qualifies immediately, which is the honest reading of "zero seconds"). Clock skew (a stored epoch later than
  ``now``) gives an age of zero, never a negative one.
* **A stalled run with no usable id is skipped.** Without an id it cannot be remembered, so it cannot accumulate the
  time an alert needs; guessing an identity was rejected.
* **Duplicate ids in one report are counted once** (first occurrence), so one run can never produce two alerts.
* **Threshold order is not enforced.** If a caller passes ``cancel_after_s`` below ``alert_after_s`` each rule is
  still applied on its own; both are just durations.

Standard library only.
"""
from __future__ import annotations

import math

#: Time observed stalled after which an owner alert is raised; 15 minutes (CP15).
ALERT_AFTER_S = 900.0
#: Time observed stalled after which cancelling and retrying is recommended; 45 minutes (CP15).
CANCEL_AFTER_S = 2700.0

_KIND_WORDS = {"worker": "worker", "principal": "principal"}


def _number(value: object) -> float | None:
    """A finite real number as a float, excluding booleans (``bool`` is an ``int`` subclass in Python)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _threshold(value: object, default: float) -> float:
    """A usable non-negative threshold, or ``default`` when the value is missing or not a finite number."""
    number = _number(value)
    if number is None:
        return default
    return max(0.0, number)


def _minutes(seconds: float) -> str:
    """Whole elapsed minutes in plain words, pluralised."""
    total = max(0, int(seconds // 60))
    return "1 minute" if total == 1 else f"{total} minutes"


def _who(run: dict) -> str:
    """The run named in plain words: "worker N63", "principal", or "the run"."""
    kind = run.get("kind")
    word = _KIND_WORDS.get(kind, "run") if isinstance(kind, str) else "run"
    run_id = run.get("id")
    if isinstance(run_id, str) and run_id.strip():
        return f"{word} {run_id.strip()}"
    return f"the {word}"


def _sentence(text: str) -> str:
    """Capitalise the first letter of an owner-facing sentence."""
    return text[:1].upper() + text[1:] if text else text


def _entry(run_id: str, message: str) -> dict:
    return {"id": run_id, "message": message}


def decide(liveness: dict, history: dict, now_epoch: float,
           alert_after_s: float = ALERT_AFTER_S, cancel_after_s: float = CANCEL_AFTER_S) -> dict:
    """Decide the alerts and cancel recommendations for the runs stalled in ``liveness`` (see the module docstring).

    ``liveness`` is the ``LivenessInfo`` shape (``{"runs": [{"kind", "id", "state", ...}]}``); ``history`` maps a run
    id to the first epoch it was seen stalled and is returned updated. The caller's dicts are never mutated.
    """
    now = _number(now_epoch)
    if now is None:
        now = 0.0
    alert_after = _threshold(alert_after_s, ALERT_AFTER_S)
    cancel_after = _threshold(cancel_after_s, CANCEL_AFTER_S)
    remembered = history if isinstance(history, dict) else {}

    runs = liveness.get("runs") if isinstance(liveness, dict) else None
    if not isinstance(runs, (list, tuple)):
        runs = []

    updated: dict = {}
    alerts: list[dict] = []
    recommend_cancel: list[dict] = []
    seen: set[str] = set()

    for run in runs:
        if not isinstance(run, dict) or run.get("state") != "stalled":
            continue
        run_id = run.get("id")
        if not isinstance(run_id, str) or not run_id.strip() or run_id in seen:
            continue
        seen.add(run_id)

        first = _number(remembered.get(run_id))
        if first is None:
            first = now
        updated[run_id] = first
        stalled_for = max(0.0, now - first)
        tail = f"has shown no output and no CPU activity for {_minutes(stalled_for)}"
        who = _sentence(_who(run))

        if stalled_for >= alert_after:
            alerts.append(_entry(run_id, f"{who} {tail}"))
        if stalled_for >= cancel_after:
            recommend_cancel.append(_entry(
                run_id,
                f"{who} {tail}; cancelling it and starting it again is recommended "
                f"(nothing is cancelled automatically)"))

    return {"history": updated, "alerts": alerts, "recommend_cancel": recommend_cancel}
