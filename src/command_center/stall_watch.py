"""Stall watch (FINISH_PLAN item 1): who must act when work is waiting.

Pure decision logic only: nothing here reads files, processes, the clock or the network. The supervisor feeds the
task table, worker list, gate, principal state, limit park and last-progress time in and acts on the answer; the
module exists so the decision can be tested exhaustively (D26: every refusal rule and the legitimate path).

:func:`blockers` reports one blocker per waiting task plus one for a running gate and one for a parked principal
limit, ordered by who has to act (owner, canonical, principal, gate, supervisor), and says whether work is stuck:
waiting work exists while no worker and no gate are running, the principal is inactive and nothing has progressed
for ``quiet_after_s``. A parked principal still counts as stuck when work waits: the owner must know.

Decisions taken alone (the assignment left these open):

* **HOLD precedence.** A task in HOLD with a reason is reported as a hold blocker (owner or canonical) before any
  dependency or write-scope cause, because the hold itself is why it is not dispatchable. A HOLD without a reason
  is not waiting work and produces no blocker.
* **One blocker per task.** A waiting task reports only its first applicable cause, in the order dependency,
  write-scope overlap, review/merge, free worker slot. If several dependencies are unmerged or several tasks hold
  overlapping files, the first in task-id order is named.
* **Write-scope overlap** compares the literal prefixes before the first ``*``: patterns without a wildcard
  overlap only when equal, and patterns with a wildcard overlap when their literal prefixes are prefix-compatible
  (so it is conservative, never missing an overlap). Dates/Windows separators are normalised to ``/`` and matched
  case-insensitively.
* **Principal active** excludes review/merge blockers: an active principal is already reviewing or merging, so
  those waiting tasks produce no blocker. They still count as waiting work for the summary.
* **Free slot.** The signature carries no capacity, so any unblocked READY or CONTINUE task is reported as waiting
  for a free worker slot, to be dispatched by the supervisor; ``running_workers`` only gates the stuck decision.
* **Limit.** The principal limit is reported whenever a limit is supplied (a reserve or allowance type names the
  owner; any other type resets by itself and is reported as "nobody (resumes at <resume_utc>)"). Its reason is the
  detail, with a plain-English fallback when no reason is given.
* **Times** in the gate detail are ``m:ss`` (truncated whole seconds, never negative).

D202 (owner report 17 Dec: 65 "Stuck" notifications for a paused, finished AndroidControl, one every ~10 minutes):

* **Paused is not stuck.** A paused project (its PAUSE, the global autonomy pause, the principal paused) waits by the
  owner's choice; its Resume names the action. Its blockers are still reported.
* **Holds alone are not stuck.** A task on hold is parked on purpose; a project whose only waiting work is held
  (a finished mission with a parked task) is not stuck. Holds are still reported as blockers.
* **The check's own events are not progress** (:data:`OWN_EVENT_KINDS`): counting them cleared the alert one tick
  after it was raised, and ten quiet minutes later it was raised again, with a new desktop notification each time.
* **One alert per episode** (:func:`alert_step`): raised once, re-raised (one new notification) only after the
  re-alert interval while the same episode lasts, cleared when the episode ends.
"""
from __future__ import annotations

import re

#: Task states whose work is waiting for someone to act.
WAITING_STATES = frozenset({"READY", "CONTINUE", "ACCEPTED", "WORKER_DONE"})

#: States whose branch still holds its write scope (the assignment names these five).
HOLDING_STATES = frozenset({"RUNNING", "WORKER_DONE", "REVIEWING", "ACCEPTED", "NEEDS_FIX"})

#: Order in which blockers are reported; unknown actors sort last.
_ACTOR_ORDER = {"owner": 0, "canonical": 1, "principal": 2, "gate": 3, "supervisor": 4}

#: A hold reason that needs the owner: the owner, an owner decision, approval, or an issue/decision number.
_HOLD_OWNER_RE = re.compile(r"\bowner\b|\bapprov|#\s*\d+", re.IGNORECASE)


#: D202: events the stall check writes itself; they are never progress.
OWN_EVENT_KINDS = frozenset({"stall_detected", "stall_cleared", "worker_stalled"})


def event_kind(filename: str) -> str:
    """The kind of an event file named ``<stamp>-<task>-<kind>-<seq>.json`` (task ids may contain ``-``; kinds do
    not). Returns "" for a name that does not have that shape."""
    name = filename[:-5] if filename.endswith(".json") else filename
    parts = name.rsplit("-", 2)
    return parts[1] if len(parts) == 3 else ""


def alert_step(stuck: bool, alert_active: bool, alerted_epoch: float | None, now_epoch: float,
               realert_s: float) -> str:
    """D202: what the supervisor does with the stuck alert this tick: "raise" (a new episode), "realert" (the same
    episode has lasted the re-alert interval since the last notification), "clear" (the episode ended), or "keep"."""
    if not stuck:
        return "clear" if alert_active else "keep"
    if not alert_active:
        return "raise"
    last = _number(alerted_epoch)
    if last is not None and float(now_epoch) - last >= float(realert_s):
        return "realert"
    return "keep"


_HISTORY_PREFIX = re.compile(r"^\d{4}-\d\d-\d\dT\S*\s+\S+\s+->\s+HOLD\b[:\s]*")


def clean_hold_reason(text: object) -> str:
    """D196: a hold reason in plain words: the task history's "<time> <who> -> HOLD" prefix is dropped (the 16 Dec
    proof showed the raw line in the app's headline)."""
    cleaned = _HISTORY_PREFIX.sub("", str(text or "")).strip()
    cleaned = re.sub(r"^\d{4}-\d\d-\d\dT\S+\s+", "", cleaned).strip()  # a bare "<time> added" history line
    return "on hold" if cleaned in ("", "added") else cleaned


def _state(task: dict) -> str:
    value = task.get("state") if isinstance(task, dict) else None
    return value.upper() if isinstance(value, str) else ""


def _hold_reason(task: dict) -> str | None:
    value = task.get("hold_reason") if isinstance(task, dict) else None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _write_scopes(task: dict) -> list[str]:
    value = task.get("write_scope") if isinstance(task, dict) else None
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _normalize_glob(pattern: str) -> str:
    text = pattern.strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.casefold()


def _glob_prefix(normalized: str) -> str:
    star = normalized.find("*")
    return normalized if star == -1 else normalized[:star]


def _globs_overlap(first: str, second: str) -> bool:
    a = _normalize_glob(first)
    b = _normalize_glob(second)
    if not a or not b:
        return False
    if "*" not in a and "*" not in b:
        return a == b
    prefix_a = _glob_prefix(a)
    prefix_b = _glob_prefix(b)
    return prefix_a.startswith(prefix_b) or prefix_b.startswith(prefix_a)


def _scopes_overlap(first: list[str], second: list[str]) -> bool:
    return any(_globs_overlap(a, b) for a in first for b in second)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60}:{total % 60:02d}"


def _task_blocker(task_id: str, task: dict, tasks: dict, principal_active: bool) -> dict | None:
    state = _state(task)
    if state == "HOLD":
        reason = _hold_reason(task)
        if reason is None:
            return None
        actor = "owner" if _HOLD_OWNER_RE.search(reason) else "canonical"
        return {"task": task_id, "waits_for": "hold", "who_must_act": actor,
                "detail": f"On hold: {reason}"}
    if state not in WAITING_STATES:
        return None

    dependencies = task.get("depends_on")
    if isinstance(dependencies, (list, tuple)):
        for dep in dependencies:
            dep_id = str(dep)
            dep_task = tasks.get(dep_id)
            dep_state = _state(dep_task) if isinstance(dep_task, dict) else ""
            if dep_state != "MERGED":
                if dep_state:
                    detail = f"Depends on {dep_id} ({dep_state}), which is not merged."
                else:
                    detail = f"Depends on {dep_id}, which is not an open task in the task list."
                return {"task": task_id, "waits_for": f"dependency {dep_id}",
                        "who_must_act": "principal", "detail": detail}

    scopes = _write_scopes(task)
    if scopes:
        for holder_id in sorted(tasks, key=str):
            if holder_id == task_id:
                continue
            holder = tasks.get(holder_id)
            if not isinstance(holder, dict):
                continue
            holder_state = _state(holder)
            if holder_state not in HOLDING_STATES:
                continue
            if _scopes_overlap(scopes, _write_scopes(holder)):
                return {"task": task_id, "waits_for": f"files held by {holder_id}",
                        "who_must_act": "principal",
                        "detail": f"Write scope overlaps {holder_id} ({holder_state}), whose branch is not merged."}

    if state in ("WORKER_DONE", "ACCEPTED"):
        if not principal_active:
            return {"task": task_id, "waits_for": "review/merge", "who_must_act": "principal",
                    "detail": f"The {state} task is waiting for the principal to review and merge it."}
        return None

    return {"task": task_id, "waits_for": "a free worker slot", "who_must_act": "supervisor",
            "detail": f"The {state} task has no blocker and is waiting for a free worker slot."}


def _gate_blocker(gate: dict, now_epoch: float) -> dict:
    started = _number(gate.get("started_epoch"))
    elapsed = 0.0 if started is None else max(0.0, float(now_epoch) - started)
    eta = _number(gate.get("eta_s"))
    eta_text = _mmss(eta) if eta is not None else "unknown"
    return {"task": gate.get("task"), "waits_for": "gate", "who_must_act": "gate",
            "detail": f"running for {_mmss(elapsed)}, ETA {eta_text}"}


def _limit_blocker(limit: dict) -> dict:
    limit_type = str(limit.get("type") or "")
    lowered = limit_type.casefold()
    if "reserve" in lowered or "allowance" in lowered:
        actor = "owner"
    else:
        resume = limit.get("resume_utc")
        resume_text = str(resume) if resume not in (None, "") else "unknown"
        actor = f"nobody (resumes at {resume_text})"
    reason = limit.get("reason")
    detail = reason if isinstance(reason, str) and reason else "principal parked"
    return {"task": None, "waits_for": "principal parked", "who_must_act": actor, "detail": detail}


def _summary(waiting: list[str], running: list[str], gate_running: bool, gate_task: object,
             principal_active: bool, stuck: bool, quiet_s: float, quiet_after_s: float, paused: bool = False) -> str:
    if not waiting:
        return "Nothing is waiting for action."
    if paused:
        return f"Paused: {len(waiting)} waiting task(s); nothing moves until the project is resumed."
    if stuck:
        return (f"Stuck: {len(waiting)} waiting task(s) and nobody is acting; "
                f"no progress for {int(quiet_s)}s, the owner needs to look.")
    if running:
        return f"{len(waiting)} waiting task(s) while {len(running)} worker(s) are running."
    if gate_running:
        label = gate_task if gate_task else "a task"
        return f"{len(waiting)} waiting task(s) while the gate for {label} is running."
    if principal_active:
        return f"{len(waiting)} waiting task(s) while the principal is active."
    if quiet_s < quiet_after_s:
        return f"{len(waiting)} waiting task(s); last progress was {int(quiet_s)}s ago."
    return f"{len(waiting)} waiting task(s)."


def blockers(tasks: dict, now_epoch: float, *, running_workers: list[str], gate: dict | None,
             principal: dict | None, limit: dict | None, last_progress_epoch: float,
             quiet_after_s: float = 600, paused: bool = False) -> dict:
    """Report who must act for waiting work and whether the system is stuck (never while paused, never for holds
    alone: D202)."""
    task_table = tasks if isinstance(tasks, dict) else {}
    running = list(running_workers) if isinstance(running_workers, (list, tuple)) else []
    principal_state = principal if isinstance(principal, dict) else {}
    principal_active = bool(principal_state.get("active"))
    gate_running = isinstance(gate, dict) and bool(gate)
    limit_present = isinstance(limit, dict) and bool(limit)

    waiting: list[str] = []
    found: list[dict] = []
    for task_id, task in task_table.items():
        if not isinstance(task, dict):
            continue
        state = _state(task)
        if state == "HOLD":
            if _hold_reason(task) is None:
                continue
        elif state not in WAITING_STATES:
            continue
        waiting.append(task_id)
        blocker = _task_blocker(task_id, task, task_table, principal_active)
        if blocker is not None:
            found.append(blocker)

    if gate_running:
        found.append(_gate_blocker(gate, now_epoch))
    if limit_present:
        found.append(_limit_blocker(limit))

    found.sort(key=lambda entry: _ACTOR_ORDER.get(entry["who_must_act"], 5))

    quiet_s = float(now_epoch) - float(last_progress_epoch)
    movable = [tid for tid in waiting if _state(task_table[tid]) != "HOLD"]
    stuck = bool(movable) and not paused and not running and not gate_running and not principal_active \
        and quiet_s >= quiet_after_s
    gate_task = gate.get("task") if gate_running else None
    summary = _summary(waiting, running, gate_running, gate_task, principal_active, stuck,
                       quiet_s, quiet_after_s, paused)
    return {"stuck": stuck, "quiet_s": quiet_s, "blockers": found, "summary": summary}
