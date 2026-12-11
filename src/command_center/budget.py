"""Per-goal budgets that bind (FINISH_PLAN CP15, N12).

A goal may carry a ``budget`` record with any of four limits:

* ``principal_activations`` - how many times the principal may be activated for the goal;
* ``worker_hours`` - worker wall-clock hours the goal may spend;
* ``deepseek_usd`` - DeepSeek spend in US dollars the goal may reach;
* ``until_utc`` - the ISO-8601 UTC deadline for the goal.

``usage`` reports what the goal has used so far (``principal_activations``, ``worker_seconds``, ``deepseek_cost``).
``check`` returns ``{"ok": bool, "exceeded": [...], "reason": "..."}``. ``ok`` is false when at least one limit is
reached; ``exceeded`` lists every reached limit in the fixed order above and ``reason`` states the first one in plain
words for the owner. A goal without a ``budget`` (or with an empty one) is always ok.

A numeric limit counts as reached at the limit itself (usage ``>=`` limit), so a goal is stopped before it spends
more. A present but malformed budget or usage is refused (``ok`` false) instead of being ignored, so a typo can never
silently lift a cap; a missing usage value means nothing recorded yet (zero). Only the usage counters a configured
limit needs are read. Standard library only; no I/O.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

LIMITS = ("principal_activations", "worker_hours", "deepseek_usd", "until_utc")

_USAGE_KEY = {"principal_activations": "principal_activations", "worker_hours": "worker_seconds",
              "deepseek_usd": "deepseek_cost"}


def _result(ok: bool, exceeded: tuple[str, ...] | list[str] = (), reason: str = "") -> dict:
    return {"ok": ok, "exceeded": list(exceeded), "reason": reason}


def _number(value: object) -> int | float | None:
    """A finite, non-boolean JSON number, or None when the value is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return value


def _parse_utc(value: object) -> datetime | None:
    """Parse an ISO-8601 time to an aware UTC datetime; a naive time is taken as UTC. None when unparseable."""
    if isinstance(value, datetime):
        moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _fmt(value: int | float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def _fmt_time(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def _limit_reason(key: str, limit: int | float | datetime) -> str:
    """The plain-words reason for the first reached limit (the kind an owner reads in the app)."""
    if key == "principal_activations":
        return f"Principal activations for this goal reached its budget of {_fmt(limit)}"
    if key == "worker_hours":
        hours = _fmt(limit)
        return f"Worker time for this goal reached its budget of {hours} hour{'' if limit == 1 else 's'}"
    if key == "deepseek_usd":
        return f"DeepSeek spend for this goal reached ${float(limit):.2f}"
    return f"This goal's deadline of {_fmt_time(limit)} has passed"


def check(goal: dict, usage: dict, now_utc: str) -> dict:
    """Whether ``goal`` may continue under its budget, given ``usage`` so far and the current UTC time."""
    if not isinstance(goal, dict):
        return _result(False, reason="The goal is malformed: it is not a record, so its budget cannot be read.")
    budget = goal.get("budget")
    if budget is None:
        return _result(True)
    if not isinstance(budget, dict):
        return _result(False, reason="The goal's budget is malformed: it is not a record of limits.")

    limits: dict[str, int | float | datetime] = {}
    for key in LIMITS:
        if key not in budget:
            continue
        raw = budget[key]
        if key == "until_utc":
            moment = _parse_utc(raw)
            if moment is None:
                return _result(False, reason="The goal's budget is malformed: until_utc is not a valid ISO-8601 time.")
            limits[key] = moment
            continue
        number = _number(raw)
        if number is None or number < 0:
            return _result(False, reason=f"The goal's budget is malformed: {key} is not a non-negative number.")
        limits[key] = number

    if not limits:
        return _result(True)

    if usage is None:
        usage = {}
    if not isinstance(usage, dict):
        return _result(False, reason="The goal's usage is malformed: it is not a record of counts.")

    measured: dict[str, int | float] = {}
    for key, usage_key in _USAGE_KEY.items():
        if key not in limits:
            continue
        raw = usage.get(usage_key, 0)
        if raw is None:
            raw = 0
        number = _number(raw)
        if number is None or number < 0:
            return _result(False, reason=f"The goal's usage is malformed: {usage_key} is not a non-negative number.")
        measured[key] = number

    if "until_utc" in limits:
        now = _parse_utc(now_utc)
        if now is None:
            return _result(False, reason="The goal's budget cannot be checked: the current time is not a valid "
                                        "ISO-8601 time.")

    reached: list[str] = []
    if "principal_activations" in limits and measured["principal_activations"] >= limits["principal_activations"]:
        reached.append("principal_activations")
    if "worker_hours" in limits and measured["worker_hours"] >= float(limits["worker_hours"]) * 3600:
        reached.append("worker_hours")
    if "deepseek_usd" in limits and measured["deepseek_usd"] >= limits["deepseek_usd"]:
        reached.append("deepseek_usd")
    if "until_utc" in limits and now >= limits["until_utc"]:
        reached.append("until_utc")

    if reached:
        return _result(False, reached, _limit_reason(reached[0], limits[reached[0]]))
    return _result(True)
