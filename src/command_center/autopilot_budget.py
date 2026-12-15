"""When has an Autopilot run spent its budget? (plan APP_VISION_GAP 7.2; D188 records the run).

Pure function over caller-supplied facts: standard library only, no I/O, no clock. ``should_end`` decides whether an
active Autopilot run whose run limit is "budget" must end now.

``run`` is the AUTOPILOT record (``{"active": bool, "kind": "back"|"hours"|"budget"|"done", ...}``). Only an active
run of kind ``"budget"`` can end here; any other run returns ``{"end": False, "reason": ""}``.

``spent`` is what the run has used since it started: ``{"deepseek_usd": float, "principal_activations": int}``.
``limits`` is ``{"deepseek_usd": float|None, "principal_activations": int|None}`` (``None`` means no limit). A limit
is reached at the limit itself (spent ``>=`` limit). ``end`` is true with a plain-words reason naming the first
reached limit in the fixed order ``deepseek_usd`` then ``principal_activations``. A budget run with no limit set is
not ended and its reason says so.

A present but malformed number (boolean, NaN/infinity, negative, wrong type) fails closed: the budget cannot be
read, so the run ends instead of spending without limit. A spent counter that is missing for a configured limit also
fails closed (an unmeasured counter must not let a run spend without limit); only the counters for configured limits
are read, and a missing counter for an unconfigured limit is ignored.
"""
from __future__ import annotations

import math

_ORDER = ("deepseek_usd", "principal_activations")
_END = {"end": True, "reason": "the run's budget could not be read"}
_NO_BUDGET = "no budget is set for this run"


def _result(end: bool, reason: str = "") -> dict:
    return {"end": end, "reason": reason}


def _number(value: object) -> int | float | None:
    """A finite, non-boolean JSON number, or None when the value is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return value


def _parse_limits(limits: object) -> dict[str, int | float | None] | None:
    """The validated limits by key; None when a present limit is malformed."""
    if not isinstance(limits, dict):
        return None
    parsed: dict[str, int | float | None] = {}
    for key in _ORDER:
        raw = limits.get(key)
        if raw is None:
            parsed[key] = None
            continue
        number = _number(raw)
        if number is None or number < 0:
            return None
        if key == "principal_activations" and not isinstance(raw, int):
            return None
        parsed[key] = number
    return parsed


def _parse_spent(key: str, raw: object) -> int | float | None:
    """The validated spent counter; None when it is malformed."""
    if raw is None:
        return None
    number = _number(raw)
    if number is None or number < 0:
        return None
    if key == "principal_activations" and not isinstance(raw, int):
        return None
    return number


def _reason(key: str, limit: int | float) -> str:
    if key == "deepseek_usd":
        return f"the DeepSeek budget of ${float(limit):.2f} is spent"
    count = int(limit)
    if count == 1:
        return "the 1 principal activation is used"
    return f"the {count} principal activations are used"


def should_end(run: dict, spent: dict, limits: dict) -> dict:
    """Whether an active ``"budget"`` Autopilot run has reached one of its limits."""
    if not isinstance(run, dict) or run.get("active") is not True or run.get("kind") != "budget":
        return _result(False)

    parsed = _parse_limits(limits)
    if parsed is None:
        return _result(**_END)
    if parsed["deepseek_usd"] is None and parsed["principal_activations"] is None:
        return _result(False, _NO_BUDGET)

    if not isinstance(spent, dict):
        return _result(**_END)

    measured: dict[str, int | float] = {}
    for key in _ORDER:
        if parsed[key] is None:
            continue
        if key not in spent:
            return _result(**_END)
        number = _parse_spent(key, spent[key])
        if number is None:
            return _result(**_END)
        measured[key] = number

    for key in _ORDER:
        limit = parsed[key]
        if limit is not None and measured[key] >= limit:
            return _result(True, _reason(key, limit))
    return _result(False)
