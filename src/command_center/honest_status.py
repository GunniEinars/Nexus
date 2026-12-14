"""One honest status for the owner (FINISH_PLAN 2026-12-10, plan item 2).

:func:`status` turns the facts the supervisor already holds into exactly one state, a plain-English headline that
never claims a paused, parked, stuck or waiting system is "ready", the identities that are working, and what the
Start mission control should say. It is pure: standard library only, no file, process, clock or network access; the
caller passes ``now_epoch`` and the facts in.

    {"state": "stuck" | "parked" | "working" | "waiting" | "idle",
     "headline": str,
     "who": {"principal": {"model", "kind", "account"} | None,
             "workers": [{"task", "model", "provider"}, ...]},
     "start_mission": {"state": "ok" | "warn" | "queue", "text": str}}

State priority (exactly one state):

1. ``stuck`` -- ``stall["stuck"]`` is true;
2. ``parked`` -- a principal limit (``limit``) or an owner/project pause (``paused``) is present;
3. ``working`` -- the principal is active, any worker is listed, or a gate is running;
4. ``waiting`` -- ``stall["blockers"]`` is non-empty;
5. ``idle`` -- otherwise.

Decisions made alone (the assignment left them open):

* **A pause outranks a limit park** when both are present: the owner or project stopped autonomy, which a resume
  time cannot override. Both still yield the single state ``parked``; ``start_mission`` warns for a pause.
* **A limit park without a usable resume time** is still parked, with the headline "Parked until an unknown time
  (...)" and a warning from ``start_mission`` (no start time can honestly be promised). The resume time accepts an
  epoch number or an ISO-8601 instant.
* **A gate, limit or pause is present when it is a non-empty dict**; ``None`` and ``{}`` mean absent. Workers are
  the dict entries of the list; malformed entries are ignored rather than crashing.
* **The gate's elapsed time** is whole seconds, truncated (``m:ss``), and clock skew (a start later than now) reads
  as ``0:00``. Stuck minutes are whole elapsed minutes, rounded down, from ``stall["quiet_s"]``.
* **The word "ready" is never shown outside a truthful idle**: any whole word ``ready`` in an input reason or
  blocker detail used in the headline is replaced with ``waiting``, so a READY task named by a blocker cannot make
  a parked or stuck headline claim readiness. An idle headline never uses the word either.
* **The working headline names the principal only when the principal is active.** With workers or a gate only,
  the principal is omitted instead of printing empty fields. A missing principal model or kind reads ``unknown``.
* **``who`` is structured** (the principal's model, kind and account; each worker's task, model and provider) so
  the caller can render it without parsing prose; a missing principal yields ``None``. Missing values are ``None``.
* **``start_mission`` is a state plus its plain words**: ``queue`` with exactly "Will start at HH:MM UTC" when
  parked with a resume time, ``warn`` when paused or stuck (or parked without a resume time), and ``ok`` otherwise.
* **Unusable numbers never raise**: a missing or non-finite ``now_epoch`` reads as ``0.0``; missing times or
  reasons use plain-English fallbacks.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

_READY_RE = re.compile(r"\bready\b", re.IGNORECASE)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _present(value: object) -> bool:
    return isinstance(value, dict) and bool(value)


def _epoch(value: object) -> float | None:
    number = _number(value)
    if number is not None:
        return number
    text = _text(value)
    if text is None:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def _clock(epoch: float | None) -> str | None:
    if epoch is None:
        return None
    try:
        return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%H:%M")
    except (OverflowError, OSError, ValueError):
        return None


def _mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60}:{total % 60:02d}"


def _no_ready(text: str) -> str:
    return _READY_RE.sub("waiting", text)


def _principal(principal: object) -> dict | None:
    if not isinstance(principal, dict):
        return None
    return {"model": _text(principal.get("model")), "kind": _text(principal.get("kind")),
            "account": _text(principal.get("account"))}


def _workers(workers: object) -> list[dict]:
    if not isinstance(workers, (list, tuple)):
        return []
    out: list[dict] = []
    for worker in workers:
        if not isinstance(worker, dict):
            continue
        out.append({"task": _text(worker.get("task")), "model": _text(worker.get("model")),
                    "provider": _text(worker.get("provider"))})
    return out


def _blockers(stall: object) -> list[dict]:
    if not isinstance(stall, dict):
        return []
    raw = stall.get("blockers")
    if not isinstance(raw, (list, tuple)):
        return []
    return [item for item in raw if isinstance(item, dict)]


def _first_detail(blockers: list[dict]) -> str:
    if blockers:
        first = blockers[0]
        detail = _text(first.get("detail")) or _text(first.get("waits_for"))
        if detail is not None:
            return detail
    return "work is waiting"


def _first_actor(blockers: list[dict]) -> str:
    if blockers:
        actor = _text(blockers[0].get("who_must_act"))
        if actor is not None:
            return actor
    return "someone"


def _parked_headline(limit: dict, paused: dict) -> tuple[str, bool, str | None]:
    if _present(paused):
        reason = _text(paused.get("reason")) or "no reason given"
        by = paused.get("by")
        if by == "owner":
            return f"Paused by you ({reason})", False, None
        if by == "project":
            return f"Paused by the project ({reason})", False, None
        if by == "principal":
            return f"Principal paused by you ({reason})", False, None
        return f"Paused ({reason})", False, None
    resume_epoch = _epoch(limit.get("resume_utc"))
    clock = _clock(resume_epoch)
    reason = _text(limit.get("reason"))
    if reason is None:
        kind = _text(limit.get("type"))
        reason = (kind.replace("_", " ") + " limit") if kind else "usage limit"
    if clock is None:
        return f"Parked until an unknown time ({reason})", False, None
    return f"Parked until {clock} UTC ({reason})", True, clock


def _working_headline(now: float, principal: dict | None, active: bool, workers: list[dict],
                      gate: dict) -> str:
    parts: list[str] = []
    if active:
        model = (principal or {}).get("model") or "unknown"
        kind = (principal or {}).get("kind") or "unknown"
        parts.append(f"the principal ({model}, {kind}) and {len(workers)} worker(s)")
    elif workers:
        parts.append(f"{len(workers)} worker(s)")
    if _present(gate):
        task = _text(gate.get("task")) or "a task"
        started = _number(gate.get("started_epoch"))
        elapsed = 0.0 if started is None else max(0.0, now - started)
        parts.append(f"gate for {task} running {_mmss(elapsed)}")
    return "Working: " + "; ".join(parts) if parts else "Working:"


RESUME_TARGETS = ("autonomy", "project", "principal_paused", "principal_limit")


def resume_action(paused: dict | None, limit: dict | None) -> dict | None:
    """D178: what a Resume press must act on, from the cause of the state, broadest first: all autonomy paused, this
    project paused, the principal paused by its owner setting, then a limit park. `None` when nothing is stopped.
    A Resume never acts on a different cause than the one shown (14 Dec real check: "Paused by you" showed a Resume
    that only lifted a limit park)."""
    p = paused if isinstance(paused, dict) and paused else None
    if p:
        by = p.get("by")
        if by == "owner":
            return {"target": "autonomy", "label": "Resume all autonomy"}
        if by == "project":
            return {"target": "project", "label": "Resume this project"}
        if by == "principal":
            return {"target": "principal_paused", "label": "Resume the principal"}
    if isinstance(limit, dict) and limit:
        return {"target": "principal_limit", "label": "Lift the limit park now"}
    return None


def status(now_epoch: float, *, principal: dict | None, workers: list[dict], gate: dict | None,
           limit: dict | None, paused: dict | None, stall: dict | None) -> dict:
    now = _number(now_epoch)
    if now is None:
        now = 0.0
    principal_info = _principal(principal)
    active = bool(isinstance(principal, dict) and principal.get("active"))
    worker_list = _workers(workers)
    gate_info = gate if isinstance(gate, dict) else {}
    limit_info = limit if isinstance(limit, dict) else {}
    paused_info = paused if isinstance(paused, dict) else {}
    stall_info = stall if isinstance(stall, dict) else {}
    stuck = bool(stall_info.get("stuck"))
    blockers = _blockers(stall_info)

    if stuck:
        state = "stuck"
    elif _present(limit_info) or _present(paused_info):
        state = "parked"
    elif active or worker_list or _present(gate_info):
        state = "working"
    elif blockers:
        state = "waiting"
    else:
        state = "idle"

    start_state = "ok"
    start_text = "A mission can start now"

    if state == "stuck":
        quiet_s = _number(stall_info.get("quiet_s")) or 0.0
        minutes = max(0, int(max(0.0, quiet_s) // 60))
        actor = _first_actor(blockers)
        detail = _first_detail(blockers)
        headline = f"Stuck: nothing has moved for {minutes} min; {actor} must act ({detail})"
        start_state, start_text = "warn", "Stuck: someone must act before a mission can start"
    elif state == "parked":
        headline, has_time, clock = _parked_headline(limit_info, paused_info)
        if has_time and clock is not None and not _present(paused_info):
            start_state, start_text = "queue", f"Will start at {clock} UTC"
        elif _present(paused_info):
            start_state, start_text = "warn", "Paused: resume before starting a mission"
        else:
            start_state, start_text = "warn", "Parked: the resume time is unknown"
    elif state == "working":
        headline = _working_headline(now, principal_info, active, worker_list, gate_info)
    elif state == "waiting":
        headline = f"Waiting: {_first_detail(blockers)}"
    else:
        headline = "Idle: nothing is waiting"

    return {
        "state": state,
        "headline": _no_ready(headline),
        "who": {"principal": principal_info, "workers": worker_list},
        "start_mission": {"state": start_state, "text": start_text},
        "resume": resume_action(paused_info, limit_info),
    }
