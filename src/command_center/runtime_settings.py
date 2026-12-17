"""Owner-adjustable runtime settings (D117, owner mandate SETUI, permanent).

One registry describes every project runtime setting the owner may change from the desktop or mobile app: its type,
bounds, group and meaning. The owner command `set_runtime_settings` (commands.py, owner-only) validates against it and
the supervisor writes the values to `<state>/config.json`, which orch.config() re-reads every tick, so a change applies
without a restart. Every change is audited through the durable command store and a `runtime_settings_changed` event
with the previous and new values. `GET /v1/projects/{id}/settings` returns the registry with the effective values, so
the apps render the controls from data instead of hard-coding them.

Owner-authority keys (provider permissions, security profile, Codex/agy allow-lists) are deliberately NOT here: they
stay in the installation file and are changed through their own audited flows (D72).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

try:
    from adcc_settings import DEFAULT_RUNTIME
except ImportError:  # pragma: no cover - defensive: the registry still validates without defaults
    DEFAULT_RUNTIME = {}

HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}:\d{1,5}$")

#: key -> spec. type: int | float | bool | int_list | host_map. Bounds are inclusive.
REGISTRY: dict[str, dict] = {
    # Recovery: failures, retries, timeouts and stalls (SETTINGS_AUDIT #8)
    "max_auto_retries": {"group": "recovery", "type": "int", "min": 0, "max": 10,
                         "label": "Automatic retries after a fast failure"},
    "fast_fail_seconds": {"group": "recovery", "type": "int", "min": 10, "max": 3600,
                          "label": "A worker exiting with an error sooner than this counts as a fast failure (s)"},
    "retry_backoff_seconds": {"group": "recovery", "type": "int_list", "min": 10, "max": 86400, "max_len": 10,
                              "label": "Wait before each automatic retry (s)"},
    "network_wait_max_seconds": {"group": "recovery", "type": "int", "min": 60, "max": 86400,
                                 "label": "Longest wait for the network before a task fails (s)"},
    "network_probe_hosts": {"group": "recovery", "type": "host_map", "max_len": 12,
                            "label": "Host probed per provider when a worker fails fast (host:port)"},
    "task_timeout_seconds": {"group": "recovery", "type": "int", "min": 0, "max": 172800,
                             "label": "Wall-clock limit per worker run (s; 0 = none)"},
    "stall_seconds": {"group": "recovery", "type": "int", "min": 0, "max": 86400,
                      "label": "A run with no log growth and little CPU for this long is stalled (s; 0 = off)"},
    "stall_cpu_seconds": {"group": "recovery", "type": "float", "min": 0, "max": 3600,
                          "label": "CPU seconds below which a silent run counts as stalled"},
    "lease_stale_seconds": {"group": "recovery", "type": "int", "min": 300, "max": 86400,
                            "label": "A principal lease without a heartbeat for this long is stale (s)"},
    "worker_overrun_hours": {"group": "recovery", "type": "int", "min": 1, "max": 72,
                             "label": "Report a worker still running after this many hours"},
    "principal_breaker_repeats": {"group": "recovery", "type": "int", "min": 2, "max": 20,
                                  "label": "Principal activations on an unchanged event set before the breaker opens"},
    "housekeeping_every_ticks": {"group": "recovery", "type": "int", "min": 1, "max": 1000,
                                 "label": "Housekeeping runs every N supervisor ticks"},
    # Autonomy (SETTINGS_AUDIT #9)
    "auto_architect": {"group": "autonomy", "type": "bool",
                       "label": "Wake the principal automatically when events wait"},
    "principal_weekly_reserve": {"group": "autonomy", "type": "float", "min": 0.5, "max": 1.0,
                                 "label": "Park the principal when weekly Claude usage reaches this share (0.9 = 90 %)"},
    "stall_alert_minutes": {"group": "autonomy", "type": "int", "min": 2, "max": 240,
                            "label": "Alert when work waits and nothing has moved for this many minutes"},
    "stall_realert_minutes": {"group": "autonomy", "type": "int", "min": 30, "max": 1440,
                              "label": "Repeat the stuck notification this often while the project stays stuck"},
    "max_workers": {"group": "autonomy", "type": "int", "min": 1, "max": 8,
                    "label": "Workers running at the same time in this project (the computer-wide cap still applies)"},
    "worker_stall_minutes": {"group": "autonomy", "type": "int", "min": 5, "max": 480,
                             "label": "Report a worker as stalled after this many minutes with no output and no CPU"},
    "goal_continuation": {"group": "autonomy", "type": "bool",
                          "label": "Wake the principal for active goals with unmet criteria"},
    "goal_continue_cooldown_s": {"group": "autonomy", "type": "int", "min": 0, "max": 86400,
                                 "label": "Minimum time between continuations of one goal (s)"},
    "goal_max_continuations": {"group": "autonomy", "type": "int", "min": 0, "max": 100,
                               "label": "Default continuation limit per goal"},
    "goal_no_progress_limit": {"group": "autonomy", "type": "int", "min": 1, "max": 50,
                               "label": "Continuations without measurable progress before a goal is blocked"},
    "enforce_write_scopes": {"group": "autonomy", "type": "bool",
                             "label": "Serialize tasks whose write scopes overlap"},
    # Security (D119): Kilo's external_directory as a per-run allowlist (R18A R2); off until qualified per project
    "kilo_external_allowlist": {"group": "security", "type": "bool",
                                "label": "Deny Kilo workers every path outside the worktree except NEXUS's own"},
    # Resources (SETTINGS_AUDIT #6 and the local route)
    "local_min_free_ram_gb": {"group": "resources", "type": "int", "min": 0, "max": 512,
                              "label": "Do not start a local-model worker below this much free RAM (GB)"},
    "visual_max_mb": {"group": "resources", "type": "int", "min": 64, "max": 65536,
                      "label": "Refuse new visual captures above this much stored capture data (MB)"},
    "worktree_retention_days": {"group": "resources", "type": "int", "min": 0, "max": 365,
                                "label": "Remove a finished, merged, clean task worktree after this many days (0 = keep)"},
}


def _check(key: str, value, spec: dict) -> str | None:
    t = spec["type"]
    if t == "bool":
        return None if isinstance(value, bool) else f"{key} must be true or false"
    if t in ("int", "float"):
        ok_type = (isinstance(value, int) or (t == "float" and isinstance(value, float))) and not isinstance(value, bool)
        if not ok_type or not spec["min"] <= value <= spec["max"]:
            return f"{key} must be a {'whole ' if t == 'int' else ''}number from {spec['min']} to {spec['max']}"
        return None
    if t == "int_list":
        if not isinstance(value, list) or not 1 <= len(value) <= spec["max_len"] or not all(
                isinstance(v, int) and not isinstance(v, bool) and spec["min"] <= v <= spec["max"] for v in value):
            return f"{key} must be 1..{spec['max_len']} whole numbers from {spec['min']} to {spec['max']}"
        return None
    if t == "host_map":
        if not isinstance(value, dict) or not 1 <= len(value) <= spec["max_len"] or not all(
                isinstance(k, str) and re.fullmatch(r"[a-z0-9_-]{1,32}", k) and isinstance(v, str) and HOST_RE.match(v)
                for k, v in value.items()):
            return f"{key} must map provider names to host:port"
        return None
    return f"{key}: unsupported type"


def _is_expiring(value) -> bool:
    return (isinstance(value, dict) and set(value) <= {"value", "expires_utc", "revert_to"}
            and "value" in value and "expires_utc" in value)


def _parse_utc(text) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None or moment.utcoffset() is None:
        return None
    return moment.astimezone(timezone.utc)


def split_expiring(values: dict) -> tuple[dict, dict]:
    """Split settings into (plain, expiring). Plain values pass through unchanged; an expiring envelope
    `{"value": v, "expires_utc": iso, "revert_to": v?}` yields its bare `value` in plain and
    `{"expires_utc", "revert_to"}` (revert_to None when absent) in expiring."""
    plain, expiring = {}, {}
    for k, v in values.items():
        if _is_expiring(v):
            plain[k] = v["value"]
            expiring[k] = {"expires_utc": v["expires_utc"], "revert_to": v.get("revert_to")}
        else:
            plain[k] = v
    return plain, expiring


def due_reverts(expiring: dict, now: datetime) -> dict:
    """Keys whose `expires_utc` <= now, mapped to their `revert_to` (None means the default)."""
    now = now if now.tzinfo is not None and now.utcoffset() is not None else now.replace(tzinfo=timezone.utc)
    out = {}
    for k, entry in (expiring or {}).items():
        moment = _parse_utc(entry.get("expires_utc")) if isinstance(entry, dict) else None
        if moment is not None and moment <= now.astimezone(timezone.utc):
            out[k] = entry.get("revert_to")
    return out


def validate(settings, now: datetime | None = None, *, allow_expiring: bool = False) -> list[str]:
    if not isinstance(settings, dict) or not settings:
        return ["settings must be a non-empty object of setting -> value"]
    if len(settings) > len(REGISTRY):
        return ["too many settings in one command"]
    if now is None:
        now = datetime.now(timezone.utc)
    errs = []
    for k, v in settings.items():
        spec = REGISTRY.get(k)
        if spec is None:
            errs.append(f"{k!r} is not an owner-adjustable runtime setting")
            continue
        if allow_expiring and _is_expiring(v):
            why = _check(k, v["value"], spec)
            if why:
                errs.append(why)
                continue
            if "revert_to" in v:
                why = _check(k, v["revert_to"], spec)
                if why:
                    errs.append(why)
                    continue
            moment = _parse_utc(v["expires_utc"])
            if moment is None:
                errs.append(f"{k}: expires_utc must be an aware UTC ISO-8601 datetime")
                continue
            if moment <= (now if now.tzinfo is not None and now.utcoffset() is not None
                          else now.replace(tzinfo=timezone.utc)).astimezone(timezone.utc):
                errs.append(f"{k}: expires_utc must be in the future")
            continue
        why = _check(k, v, spec)
        if why:
            errs.append(why)
    return errs


def effective(cfg: dict) -> dict:
    """The registry with each setting's effective value and default (for the API and the apps)."""
    out = []
    for k, spec in REGISTRY.items():
        out.append({"key": k, **spec, "value": cfg.get(k, DEFAULT_RUNTIME.get(k)), "default": DEFAULT_RUNTIME.get(k)})
    return {"settings": out, "groups": ["recovery", "autonomy", "security", "resources"],
            "applies": "next supervisor tick"}


def apply(config_file: Path, settings: dict, current: dict | None = None) -> tuple[dict, dict]:
    """Merge validated settings into <state>/config.json atomically; returns (before, after) for the changed keys.
    `current` is the effective configuration before the change (for the audit record)."""
    import os
    data = {}
    if config_file.exists():
        data = json.loads(config_file.read_text(encoding="utf-8"))
    eff = current if current is not None else {**DEFAULT_RUNTIME, **data}
    before = {k: eff.get(k) for k in settings}
    data.update(settings)
    tmp = config_file.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, config_file)
    return before, dict(settings)
