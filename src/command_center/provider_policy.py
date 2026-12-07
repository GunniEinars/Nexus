"""Universal provider usage policy (owner mandate BILLMODES, permanent; D113).

Two independent facts per provider:

* **usage mode** — the owner's NEXUS authorization: ``disabled``, ``free_only``, ``paid_uncapped`` (paid, no NEXUS
  monetary cap) or ``paid_capped`` (paid with optional owner budgets). Selecting a paid mode never upgrades the
  provider account; ``account_plan`` records what the owner verified on the provider side.
* **billing mechanism** — how the provider actually charges: ``free_tier``, ``prepaid``, ``pay_as_you_go``,
  ``subscription`` or ``local``.

Limits are data, never code: each model's ``limits`` carry their ``source`` and ``as_of`` (documentation, account
configuration) and may be refreshed from response headers at runtime (``observe_headers``). Nothing here knows Groq's
or anyone's numbers.

Admission (``admit``) returns one of:
* ``ok``;
* ``never_fits`` — the request can never be served on this route (context window, maximum request size, or a
  free-only per-minute token limit smaller than the request). Fail at once, no retry, no truncation, no substitution;
* ``wait`` — a rate limit (requests or tokens per minute or day) would be crossed now; retry after ``retry_after``;
* ``budget`` — an owner budget (``paid_capped``) would be crossed, counting in-flight estimates;
* ``disabled`` — the owner disabled the provider (or no free quota is authorized in ``free_only``).

Budgets are **estimates** from configured pricing and observed usage; provider billing is authoritative. Delayed
usage reporting and concurrent in-flight requests mean a NEXUS budget is a guard rail, not an exact financial ceiling.

A provider with **no policy entry** is reported as ``legacy`` and admitted unchanged — existing routes (DeepSeek on
prepaid credits through Kilo) keep their current behaviour; the policy only adds visibility until the owner configures
it.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

MODES = ("disabled", "free_only", "paid_uncapped", "paid_capped")
MECHANISMS = ("free_tier", "prepaid", "pay_as_you_go", "subscription", "local")
BUDGET_KEYS = ("per_task", "daily", "monthly")
PAID = ("paid_uncapped", "paid_capped")


def load(root: Path) -> dict:
    p = Path(root) / "providers.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(root: Path, data: dict) -> None:
    p = Path(root) / "providers.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def validate(entry: dict) -> list[str]:
    errs = []
    if entry.get("mode") not in MODES:
        errs.append(f"mode must be one of {MODES}")
    if entry.get("mechanism") not in MECHANISMS:
        errs.append(f"mechanism must be one of {MECHANISMS}")
    if entry.get("mode") in PAID and entry.get("mechanism") == "free_tier":
        errs.append("a paid usage mode needs a paid billing mechanism on the provider account (free_tier cannot pay)")
    if entry.get("mode") == "free_only" and entry.get("mechanism") in ("pay_as_you_go",) and not entry.get(
            "free_allowance_confirmed"):
        errs.append("free_only on a pay-as-you-go account needs free_allowance_confirmed (otherwise usage bills)")
    for k, v in (entry.get("budgets") or {}).items():
        if k not in BUDGET_KEYS or not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            errs.append(f"budget {k!r} must be one of {BUDGET_KEYS} with a positive amount")
    if entry.get("budgets") and entry.get("mode") != "paid_capped":
        errs.append("budgets apply only to paid_capped")
    return errs


def effective_mode(entry: dict | None, now_local: datetime | None = None) -> str:
    """The mode in force now: a dated temporary override (owner) wins on its own date only."""
    if not entry:
        return "legacy"
    d = (now_local or datetime.now()).strftime("%Y-%m-%d")
    tmp = entry.get("temporary") or {}
    if isinstance(tmp, dict) and tmp.get("date") == d and tmp.get("mode") in MODES:
        return tmp["mode"]
    return entry.get("mode", "disabled")


@dataclass
class Usage:
    """Sliding windows of (time, tokens) and the estimated spend ledger; in-flight estimates are reserved."""
    events: list = field(default_factory=list)          # (epoch, tokens)
    spend: list = field(default_factory=list)           # (epoch, usd_estimate, task)
    in_flight: dict = field(default_factory=dict)       # request id -> (tokens, usd_estimate, task)

    def window(self, now: float, seconds: float):
        return [e for e in self.events if now - e[0] <= seconds]


def estimate_cost(pricing: dict | None, input_tokens: int, output_tokens: int) -> float | None:
    if not pricing:
        return None
    try:
        return (input_tokens * float(pricing["input_per_mtok"]) + output_tokens * float(pricing["output_per_mtok"])) / 1e6
    except (KeyError, TypeError, ValueError):
        return None


def admit(entry: dict | None, model: str, input_tokens: int, output_tokens: int, usage: Usage, *,
          task: str = "", now: float | None = None, now_local: datetime | None = None) -> tuple[str, str, float]:
    """(verdict, reason, retry_after_seconds)."""
    now = time.time() if now is None else now
    mode = effective_mode(entry, now_local)
    if mode == "legacy":
        return "ok", "no policy entry: unchanged legacy route", 0.0
    if mode == "disabled":
        return "disabled", "the owner disabled this provider", 0.0
    m = ((entry or {}).get("models") or {}).get(model)
    if m is None:
        return "disabled", f"model {model!r} is not an approved model for this provider", 0.0
    lim = m.get("limits") or {}
    total = int(input_tokens) + int(output_tokens)
    if lim.get("context") and total > int(lim["context"]):
        return "never_fits", "request exceeds the model context window", 0.0
    if lim.get("max_request_tokens") and total > int(lim["max_request_tokens"]):
        return "never_fits", "request exceeds the route's maximum request size", 0.0
    if lim.get("max_output") and int(output_tokens) > int(lim["max_output"]):
        return "never_fits", "requested output exceeds the model maximum", 0.0
    free = mode == "free_only"
    reserve = (1 - float(lim.get("reserve_pct", 10)) / 100.0) if free else 1.0
    if lim.get("tpm") and total > int(lim["tpm"]) * reserve:
        return "never_fits", "request alone exceeds the tokens-per-minute limit of this account", 0.0
    minute, day = usage.window(now, 60), usage.window(now, 86400)
    flight = sum(v[0] for v in usage.in_flight.values())
    for name, used, cap, horizon in (("rpm", len(minute) + 1, lim.get("rpm"), 60),
                                     ("tpm", sum(e[1] for e in minute) + flight + total, lim.get("tpm"), 60),
                                     ("rpd", len(day) + 1, lim.get("rpd"), 86400),
                                     ("tpd", sum(e[1] for e in day) + flight + total, lim.get("tpd"), 86400)):
        if cap and used > int(cap) * reserve:
            if free and horizon == 86400:
                return "disabled", f"free allowance reserve reached ({name}); no paid fallback", 0.0
            return "wait", f"{name} limit", float(horizon if horizon == 60 else 3600)
    if mode == "paid_capped":
        cost = estimate_cost(m.get("pricing"), input_tokens, output_tokens)
        if cost is None:
            return "budget", "no configured pricing for a capped route: cannot estimate spend, refused", 0.0
        budgets = (entry or {}).get("budgets") or {}
        flight_usd = sum(v[1] or 0 for v in usage.in_flight.values())
        dt = now_local or datetime.now()
        day_spend = sum(s[1] for s in usage.spend if datetime.fromtimestamp(s[0]).date() == dt.date())
        month_spend = sum(s[1] for s in usage.spend if datetime.fromtimestamp(s[0]).strftime("%Y-%m") ==
                          dt.strftime("%Y-%m"))
        task_spend = sum(s[1] for s in usage.spend if s[2] == task)
        for name, spent in (("per_task", task_spend), ("daily", day_spend), ("monthly", month_spend)):
            if name in budgets and spent + flight_usd + cost > float(budgets[name]):
                return "budget", f"{name} budget (estimate) would be exceeded", 0.0
    return "ok", mode, 0.0


def observe_headers(entry: dict, model: str, headers: dict) -> dict:
    """Refresh known limits from provider response headers (x-ratelimit-limit-requests/-tokens); returns what was
    learned. Header names are the common OpenAI-compatible ones; unknown headers are ignored."""
    m = (entry.get("models") or {}).setdefault(model, {})
    lim = m.setdefault("limits", {})
    learned = {}
    h = {k.lower(): v for k, v in headers.items()}
    for header, key in (("x-ratelimit-limit-requests", "rpd"), ("x-ratelimit-limit-tokens", "tpm")):
        if header in h:
            try:
                lim[key] = int(h[header])
                learned[key] = lim[key]
            except ValueError:
                pass
    if learned:
        lim["source"] = "response headers"
        lim["as_of"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return learned
