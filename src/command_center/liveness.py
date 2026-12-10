"""Liveness classification and Claude limit parking (CP15, long-run reliability).

Pure decision logic only: nothing here reads files, processes, the clock or the network. The supervisor feeds the
numbers in and acts on the answer; this module exists so the decision can be tested exhaustively (D26: every refusal
rule has a test, including the legitimate path).

Three functions:

* :func:`classify` answers, for one running worker or principal session, whether it is ``working``, ``quiet``,
  ``stalled``, ``waiting_lane``, ``parked_limit`` or ``ended``, with a plain-English reason and the time it will
  resume. A process that is gone is ``ended``. A rejected Claude limit is always ``parked_limit`` and a lane wait is
  always ``waiting_lane``; neither is ever reported as ``stalled`` (a parked principal or a queued worker is healthy,
  not hung). Only the remaining case is judged by time since the last event (or since start when no event exists).
* :func:`limit_state` reduces a principal session's normalized events to the latest Claude limit state. It reads the
  ``resource.observed`` / ``resource: rate_limit`` events produced by :mod:`normalize_claude` and the session result,
  and treats a ``result`` with ``is_error: true`` as a failure even when its subtype says ``success`` (a known Claude
  Code bug): that is exactly how a usage-limit stop can look.
* :func:`should_resume` is the reset-plus-jitter test the supervisor uses to wake a parked principal once the window
  has actually rolled over.

Local decisions (the assignment left them open):

* An unrecognised ``rateLimitType`` is passed through as-is; ``five_hour``/``seven_day`` get the friendlier labels
  used in the reason text.
* An unrecognised or missing ``status`` on a rate-limit observation is treated as ``allowed`` (fail safe: an odd
  status never parks a healthy run). ``rejected`` is the only value that parks.
* A result subtype that names another error explicitly (``error_*`` without a limit word) is not turned into a limit
  error; the success-subtype bug case and limit-named categories are.
* ``resetsAt`` is accepted as an ISO-8601 string (naive values are read as UTC) or as an epoch number. An
  unparseable reset time leaves ``resets_at_epoch`` ``None``, never a guessed time.
* ``since_epoch`` is when the reported state began as best the inputs know it: the lane lock's own ``since_epoch``
  when present, the last event (or start) otherwise; it is never ``now`` when a real reference exists.
* Reasons quote UTC clock times (``03:10 UTC``) because every other timestamp in the event store is UTC.
"""
from __future__ import annotations

from datetime import datetime, timezone

STATES = ("working", "quiet", "stalled", "waiting_lane", "parked_limit", "ended")
STATUSES = ("allowed", "allowed_warning", "rejected")

#: ``rateLimitType`` values get a human label in the reason text; anything else is shown unchanged.
_LIMIT_LABELS = {"five_hour": "5-hour", "seven_day": "7-day", "seven_day_opus": "7-day Opus"}

_LIMIT_WORDS = ("limit", "rate", "usage", "quota", "credit")


def _number(value: object) -> float | None:
    """A real number as a float, excluding booleans (``bool`` is an ``int`` subclass in Python)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _first_number(*values: object) -> float | None:
    for value in values:
        number = _number(value)
        if number is not None:
            return number
    return None


def _fmt_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    if total < 60:
        return f"{total} s"
    if total < 3600:
        return f"{total // 60} min"
    return f"{total // 3600} h {total % 3600 // 60} min"


def _clock(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%H:%M")


def _limit_label(limit_type: object) -> str:
    if isinstance(limit_type, str) and limit_type:
        return _LIMIT_LABELS.get(limit_type, limit_type)
    return "usage"


def _result(state: str, since_epoch: float | None, reason: str, resume_epoch: float | None) -> dict:
    return {"state": state, "since_epoch": since_epoch, "reason": reason, "resume_epoch": resume_epoch}


def classify(now_epoch: float, run: dict, *, quiet_after_s: float = 300,
             stalled_after_s: float = 1200) -> dict:
    """Classify one run. See the module docstring for the precedence rules."""
    run = run if isinstance(run, dict) else {}
    now = _number(now_epoch)
    if now is None:
        now = 0.0
    last = _number(run.get("last_event_epoch"))
    started = _number(run.get("started_epoch"))
    reference = last if last is not None else (started if started is not None else now)
    elapsed = max(0.0, now - reference)

    if not run.get("process_alive"):
        return _result("ended", reference, "process is no longer running", None)

    limit = run.get("limit")
    if isinstance(limit, dict) and (limit.get("status") == "rejected"
                                    or limit.get("usage_limit_error") is True):
        reset = _number(limit.get("resets_at_epoch"))
        label = _limit_label(limit.get("type"))
        if reset is not None:
            reason = f"Claude {label} limit reached; resumes at {_clock(reset)} UTC"
        else:
            reason = f"Claude {label} limit reached; reset time unknown"
        since = _first_number(limit.get("observed_epoch"), last, started, now)
        return _result("parked_limit", since, reason, reset)

    lane = run.get("lane_wait")
    if lane:
        holder, summary, lane_since = "another job", None, None
        if isinstance(lane, dict):
            value = lane.get("holder")
            if isinstance(value, str) and value:
                holder = value
            value = lane.get("summary")
            if isinstance(value, str) and value:
                summary = value
            lane_since = _number(lane.get("since_epoch"))
        reason = f"waiting for the host lane held by {holder}"
        if summary:
            reason = f"{reason} ({summary})"
        since = _first_number(lane_since, last, started, now)
        return _result("waiting_lane", since, reason, None)

    if elapsed >= stalled_after_s:
        return _result("stalled", reference,
                       f"no output for {_fmt_duration(elapsed)} "
                       f"(stalled threshold {_fmt_duration(stalled_after_s)})", None)
    if elapsed >= quiet_after_s:
        return _result("quiet", reference, f"no output for {_fmt_duration(elapsed)}", None)
    if last is not None:
        reason = f"active; last output {_fmt_duration(elapsed)} ago"
    else:
        reason = f"active; no output yet ({_fmt_duration(elapsed)} since start)"
    return _result("working", reference, reason, None)


def _epoch(value: object) -> float | None:
    """``resetsAt`` as an epoch: a number, or an ISO-8601 string (naive strings are read as UTC)."""
    number = _number(value)
    if number is not None:
        return number
    if not isinstance(value, str):
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        moment = datetime.fromisoformat(text)
    except (ValueError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def _limit_from_payload(payload: dict) -> dict:
    raw_status = payload.get("status")
    status = raw_status if isinstance(raw_status, str) and raw_status in STATUSES else "allowed"
    limit_type = payload.get("rateLimitType")
    if not isinstance(limit_type, str) or not limit_type:
        limit_type = None
    return {"status": status, "type": limit_type, "resets_at_epoch": _epoch(payload.get("resetsAt"))}


def _is_limit_named(reason: str) -> bool:
    lowered = reason.lower()
    return any(word in lowered for word in _LIMIT_WORDS)


def _is_other_error(reason: str) -> bool:
    """A result subtype that names a different failure, so it is not evidence of a usage limit."""
    return reason.lower().startswith("error_") and not _is_limit_named(reason)


def limit_state(events: list[dict]) -> dict | None:
    """The latest Claude limit state from a principal session's normalized events (oldest first), or ``None``.

    Result: ``{"status", "type", "resets_at_epoch", "result_error", "usage_limit_error"}``. ``result_error`` is true
    when the latest result carried ``is_error: true`` (whatever its subtype); ``usage_limit_error`` is true when that
    failure is a usage limit. A success-subtype result error and a result error while a limit observation is the
    latest signal are both read as usage limits; an explicit other error (``error_max_turns``) is not.
    """
    if not isinstance(events, (list, tuple)):
        return None
    limit: dict | None = None
    limit_index: int | None = None
    result_error = False
    result_reason: str | None = None
    result_index: int | None = None

    for index, event in enumerate(events):
        if not isinstance(event, dict):
            continue
        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue
        kind = event.get("kind")
        if kind == "resource.observed" and payload.get("resource") == "rate_limit":
            limit = _limit_from_payload(payload)
            limit_index = index
        elif kind == "session.ended":
            result_error = payload.get("is_error") is True
            reason = payload.get("reason")
            result_reason = reason if isinstance(reason, str) and reason else None
            result_index = index
        elif kind == "error.provider":
            result_error = True
            category = payload.get("category")
            if isinstance(category, str) and category:
                result_reason = category
            result_index = index

    reason_text = result_reason or ""
    newest_signal_is_result = result_index is not None and (limit_index is None or result_index > limit_index)
    effective_result_error = result_error and newest_signal_is_result
    usage_limit_error = effective_result_error and (
        _is_limit_named(reason_text)
        or result_reason == "success"  # the known bug: is_error true with subtype success
        or (limit is not None and not _is_other_error(reason_text))
    )

    if limit is None and not usage_limit_error:
        return None

    state = limit if limit is not None else {"status": "allowed", "type": None, "resets_at_epoch": None}
    return {
        "status": "rejected" if usage_limit_error else state["status"],
        "type": state["type"],
        "resets_at_epoch": state["resets_at_epoch"],
        "result_error": result_error,
        "usage_limit_error": usage_limit_error,
    }


def should_resume(now_epoch: float, limit: dict | None, jitter_s: float = 120) -> bool:
    """True once ``now`` has reached the recorded reset time plus a small jitter."""
    now = _number(now_epoch)
    reset = _number(limit.get("resets_at_epoch")) if isinstance(limit, dict) else None
    jitter = _number(jitter_s)
    if jitter is None:
        jitter = 0.0
    if now is None or reset is None:
        return False
    return now >= reset + jitter
