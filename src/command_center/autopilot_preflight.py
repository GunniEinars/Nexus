"""Autopilot preflight checklist (plan APP_VISION_GAP 7.1: "Start shows a preflight first").

Pure function over caller-supplied facts: standard library only, no I/O, no clock, no environment. The caller gathers
every fact and passes it in; :func:`check` turns them into an ordered list of plain-English items for the owner.

``check(facts)`` returns::

    {"ok": bool, "items": [{"key": str, "label": str, "state": "ok"|"warn"|"fail", "detail": str}]}

``ok`` is true only when no item fails; warnings are allowed. Missing or malformed facts never raise: they become a
``warn`` with detail ``"not reported"`` (or a ``fail`` for a malformed ``run_until``). Key values are never read or
printed; only provider names leave this module.
"""
from __future__ import annotations

_ORDER = ("principal_wakes", "keys_present", "toolchain", "preconditions", "budget", "run_until")
_LABELS = {
    "principal_wakes": "Principal wake-ups",
    "keys_present": "Provider keys",
    "toolchain": "Required tools",
    "preconditions": "Task preconditions",
    "budget": "Spending budget",
    "run_until": "Run-until setting",
}
_VALID_RUN_UNTIL = ("back", "hours", "budget", "done")
_NOT_REPORTED = "not reported"


def _item(key: str, state: str, detail: str) -> dict:
    return {"key": key, "label": _LABELS[key], "state": state, "detail": detail}


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _principal_wakes(facts: dict) -> dict:
    principal = facts.get("principal")
    if not isinstance(principal, dict):
        return _item("principal_wakes", "warn", _NOT_REPORTED)
    if principal.get("paused") is True:
        return _item("principal_wakes", "fail", "The principal's wake-ups are paused.")
    parked_until = principal.get("limit_parked_until")
    if parked_until is not None and parked_until != "":
        if isinstance(parked_until, str):
            return _item("principal_wakes", "fail", f"The wake-up limit holds the principal parked until {parked_until}.")
        return _item("principal_wakes", "fail", "The wake-up limit holds the principal parked.")
    left = principal.get("activations_left_today")
    if left is None:
        return _item("principal_wakes", "warn", _NOT_REPORTED)
    if not _is_int(left):
        return _item("principal_wakes", "warn", _NOT_REPORTED)
    if left < 0 or 0 <= left <= 2:
        if left < 0:
            return _item("principal_wakes", "warn", "The remaining activations today were reported as a negative number.")
        unit = "activation" if left == 1 else "activations"
        return _item("principal_wakes", "warn", f"Only {left} {unit} left today.")
    return _item("principal_wakes", "ok", f"{left} activations left today.")


def _keys_present(facts: dict) -> dict:
    keys = facts.get("keys")
    providers = facts.get("providers")
    if not isinstance(keys, dict) or not isinstance(providers, (list, tuple)):
        return _item("keys_present", "warn", _NOT_REPORTED)
    wanted = [name for name in providers if isinstance(name, str) and name]
    if len(wanted) != len(providers):
        return _item("keys_present", "warn", _NOT_REPORTED)
    missing = [name for name in wanted if keys.get(name) is not True]
    if missing:
        names = ", ".join(missing)
        return _item("keys_present", "fail", f"Missing keys for: {names}.")
    if not wanted:
        return _item("keys_present", "ok", "No provider keys are needed for this run.")
    return _item("keys_present", "ok", "All needed provider keys are present.")


def _toolchain(facts: dict) -> dict:
    toolchain = facts.get("toolchain")
    needs = facts.get("needs")
    if not isinstance(toolchain, dict) or not isinstance(needs, (list, tuple)):
        return _item("toolchain", "warn", _NOT_REPORTED)
    wanted = [name for name in needs if isinstance(name, str) and name]
    if len(wanted) != len(needs):
        return _item("toolchain", "warn", _NOT_REPORTED)
    missing = [name for name in wanted if toolchain.get(name) is not True]
    if missing:
        names = ", ".join(missing)
        return _item("toolchain", "fail", f"Missing required tools: {names}.")
    if not wanted:
        return _item("toolchain", "ok", "No extra tools are needed for this run.")
    return _item("toolchain", "ok", "All required tools are available.")


def _describe_missing(entry) -> str:
    if isinstance(entry, dict):
        reason = entry.get("reason")
        if isinstance(reason, str) and reason.strip():
            return reason.strip()
        requires = entry.get("requires")
        if isinstance(requires, str) and requires.strip():
            return requires.strip()
        if requires is not None:
            return str(requires)
        return "an item could not be checked"
    if isinstance(entry, str) and entry.strip():
        return entry.strip()
    return str(entry)


def _preconditions(facts: dict) -> dict:
    result = facts.get("preconditions")
    if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
        return _item("preconditions", "warn", _NOT_REPORTED)
    if result["ok"] is True:
        return _item("preconditions", "ok", "All task preconditions are met.")
    missing = result.get("missing")
    if not isinstance(missing, (list, tuple)):
        missing = []
    if not missing:
        return _item("preconditions", "fail", "Task preconditions are not met.")
    shown = [_describe_missing(entry) for entry in list(missing)[:5]]
    detail = "Missing preconditions: " + "; ".join(shown)
    extra = len(missing) - len(shown)
    if extra > 0:
        detail += f" (and {extra} more)"
    return _item("preconditions", "fail", detail + ".")


def _budget(facts: dict) -> dict:
    budget = facts.get("budget")
    if not isinstance(budget, dict):
        return _item("budget", "warn", _NOT_REPORTED)
    left = budget.get("deepseek_usd_left")
    if not _is_number(left):
        return _item("budget", "warn", _NOT_REPORTED)
    if left <= 0:
        return _item("budget", "fail", f"No spending budget is left (${left:.2f} remaining).")
    cap = budget.get("deepseek_usd_cap")
    if _is_number(cap) and cap > 0 and left < 0.10 * cap:
        return _item("budget", "warn", f"Spending budget is low: ${left:.2f} of ${cap:.2f} left.")
    if _is_number(cap) and cap > 0:
        return _item("budget", "ok", f"${left:.2f} of ${cap:.2f} left.")
    return _item("budget", "ok", f"${left:.2f} left.")


def _run_until(facts: dict) -> dict:
    setting = facts.get("run_until")
    if not isinstance(setting, dict):
        return _item("run_until", "fail", "The run-until setting is missing or malformed.")
    kind = setting.get("kind")
    if not isinstance(kind, str) or kind not in _VALID_RUN_UNTIL:
        return _item("run_until", "fail", "The run-until mode is unknown.")
    if kind == "hours":
        hours = setting.get("hours")
        if not _is_number(hours) or hours <= 0:
            return _item("run_until", "fail", "The run-until hours are missing or not a positive number.")
        return _item("run_until", "ok", f"Run until {hours:g} hour(s) have passed.")
    if kind == "back":
        return _item("run_until", "ok", "Run until the current task is finished.")
    if kind == "budget":
        return _item("run_until", "ok", "Run until the spending budget is used.")
    return _item("run_until", "ok", "Run until the queued work is done.")


_CHECKS = {
    "principal_wakes": _principal_wakes,
    "keys_present": _keys_present,
    "toolchain": _toolchain,
    "preconditions": _preconditions,
    "budget": _budget,
    "run_until": _run_until,
}


def check(facts: dict) -> dict:
    """Build the ordered preflight checklist from ``facts``; never raises."""
    if not isinstance(facts, dict):
        facts = {}
    items = []
    for key in _ORDER:
        try:
            items.append(_CHECKS[key](facts))
        except Exception:
            state = "fail" if key == "run_until" else "warn"
            items.append(_item(key, state, _NOT_REPORTED))
    return {"ok": all(item["state"] != "fail" for item in items), "items": items}
