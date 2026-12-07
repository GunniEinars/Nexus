"""Principal activation allowance (owner mandates ACT100 and SETUI; D106). Pure functions over a configuration dict
and a project state folder, shared by the supervisor (orch) and the read-only API.

- The permanent default is `architect_max_activations_per_day` (owner config, overridable per project in
  `<state>/config.json` by the owner command `set_activation_allowance daily=N`).
- A temporary limit `principal_allowance_today = {"date", "limit"}` applies on its own local date only and expires by
  itself; it never carries into the next day.
- `principal_paused` stops autonomous principal activations.
- The report is content-free: times, counts, event kinds, breaker and network-wait flags.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

DEFAULT_DAILY = 12  # adcc_settings default (kept in step by tests)


def effective(cfg: dict, now_local: datetime | None = None) -> dict:
    d = (now_local or datetime.now()).strftime("%Y-%m-%d")
    base = int(cfg.get("architect_max_activations_per_day") or DEFAULT_DAILY)
    tmp = cfg.get("principal_allowance_today") or {}
    if isinstance(tmp, dict) and tmp.get("date") == d and isinstance(tmp.get("limit"), int) \
            and not isinstance(tmp.get("limit"), bool):
        return {"date": d, "limit": int(tmp["limit"]), "default": base, "temporary": True,
                "reason": tmp.get("reason") or ""}
    return {"date": d, "limit": base, "default": base, "temporary": False, "reason": ""}


def _read(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def project_config(project_dir: Path) -> dict:
    """The runtime view of a project for the report: install `runtime` block, then `<state>/config.json` overrides
    (the same order orch.config() applies; owner-authority keys are not involved here)."""
    install = _read(project_dir / "command_center.json") or {}
    cfg = dict(install.get("runtime") or {})
    cfg.update({k: v for k, v in (_read(project_dir / "state" / "config.json") or {}).items() if not k.startswith("_")})
    return cfg


def report(state: Path, cfg: dict, limit_history: int = 50, now_local: datetime | None = None) -> dict:
    acts = _read(state / "architect-activations.json") or []
    allow = effective(cfg, now_local)
    used = sum(1 for a in acts if str(a.get("time", "")).startswith(allow["date"]))
    tz = (now_local or datetime.now()).astimezone()
    hist = []
    for a in acts[-limit_history:]:
        kinds = set()
        for eid in (a.get("events") or [])[:20]:
            ev = _read(state / "events" / f"{eid}.json")
            if isinstance(ev, dict) and ev.get("kind"):
                kinds.add(ev["kind"])
        hist.append({"time": a.get("time"), "events": len(a.get("events") or []), "reasons": sorted(kinds)})
    return {"allowance": allow, "consumed": used, "remaining": max(0, allow["limit"] - used),
            "reset": "local midnight", "timezone": tz.tzname(), "utc_offset": tz.strftime("%z"),
            "paused": bool(cfg.get("principal_paused")),
            "breaker_open": (state / "PRINCIPAL_BREAKER").exists(),
            "network_wait": (state / "PRINCIPAL_NETWORK_WAIT").exists(),
            "history": hist}
