"""Execution profiles (D46; roadmap F1–F3): capability manifests, layered resolution and the applied-configuration
record of every run.

* A **capability manifest** (`config/adapters/<harness>.json`) declares, per harness and model, which execution
  controls exist, their exact provider tokens, how they are applied (CLI flag) and what the provider confirms.
* **Resolution** merges explicit overrides from ordered layers (later wins): global → project → team preset → role →
  agent → mission → task → turn. Each layer stores only explicit values; `None` means inherit. The result keeps the
  origin of every value.
* **Application** validates the resolved value against the manifest. An unsupported value is refused
  (`Unsupported`), never translated to a "nearest" value. With nothing requested, nothing is applied, so the harness
  default is used exactly as before this feature existed (owner mandate A7).
* The **record** keeps requested / applied / confirmed separate. NEXUS never claims a confirmed effective value the
  provider did not report.

Standard library only.
"""
from __future__ import annotations

import json
from pathlib import Path

LEVELS = ("global", "project", "preset", "role", "agent", "mission", "task", "turn")
CONTROLS = ("reasoning_effort",)
ADAPTER_DIR = Path(__file__).resolve().parents[2] / "config" / "adapters"


class Unsupported(ValueError):
    """A requested execution value the harness/model does not declare. The run must not start with it."""


INTERPRETERS = {"python", "python3", "py", "pythonw", "node", "cmd", "powershell", "pwsh"}


def harness_id(command: list[str] | tuple[str, ...]) -> str | None:
    """Identify the harness from the executable's FILE NAME (for an interpreter, the script's file name) — never from
    directory names: a checkout path containing "claude" or "kilo" must not change attribution (found 2026-12-05)."""
    from pathlib import PureWindowsPath
    parts = [str(c) for c in command if str(c).strip()]
    if not parts:
        return None
    name = PureWindowsPath(parts[0]).stem.lower()
    if name in INTERPRETERS and len(parts) > 1:
        name = PureWindowsPath(parts[1]).stem.lower()
    if name == "claude" or name.startswith("claude-") or name.startswith("claude."):
        return "claude-code"
    if name == "kilo" or name.startswith("kilo-") or name.startswith("kilocode"):
        return "kilo"
    if name == "codex" or name.startswith("codex-") or name.startswith("codex."):
        return "codex"
    # The Antigravity CLI executable is ``agy``; its manifest and harness id are ``antigravity`` (research draft
    # and the R4E manifest filename), so attribution points at the manifest rather than the executable name.
    if name == "agy" or name.startswith("agy-") or name.startswith("agy."):
        return "antigravity"
    if name == "antigravity" or name.startswith("antigravity-") or name.startswith("antigravity."):
        return "antigravity"
    return None


def load_manifest(harness: str, adapter_dir: Path | None = None) -> dict | None:
    p = (adapter_dir or ADAPTER_DIR) / f"{harness}.json"
    if not p.is_file():
        return None
    m = json.loads(p.read_text(encoding="utf-8"))
    if m.get("schema") != "nexus.exec-capabilities/1":
        raise ValueError(f"{p.name}: unsupported manifest schema {m.get('schema')!r}")
    return m


def resolve(layers: list[tuple[str, str, dict | None]]) -> dict:
    """`layers` = [(level, origin_id, {control: value|None})] in any order; returns
    {control: {"value", "level", "origin"}} for every control with an explicit value (later level wins)."""
    order = {lvl: i for i, lvl in enumerate(LEVELS)}
    for level, _, _ in layers:
        if level not in order:
            raise ValueError(f"unknown configuration level {level!r}")
    out: dict = {}
    for level, origin, values in sorted(layers, key=lambda x: order[x[0]]):
        for control, value in (values or {}).items():
            if control not in CONTROLS:
                raise ValueError(f"unknown execution control {control!r}")
            if value is not None:
                out[control] = {"value": value, "level": level, "origin": origin}
    return out


def _control_spec(manifest: dict, control: str, model: str | None) -> tuple[dict | None, dict]:
    spec = (manifest.get("controls") or {}).get(control)
    if not spec:
        return None, {}
    if "models" in spec:  # per-model value sets (exact provider tokens)
        return spec, (spec["models"].get(model or "") or {})
    return spec, spec


def apply(harness: str | None, model: str | None, resolved: dict,
          adapter_dir: Path | None = None) -> tuple[list[str], list[dict]]:
    """Validate `resolved` for this harness/model. Returns (extra argv, per-control records). Raises Unsupported.
    Call `adjust_env` on the child environment before launch."""
    manifest = load_manifest(harness, adapter_dir) if harness else None
    argv: list[str] = []
    records: list[dict] = []
    for control in CONTROLS:
        req = resolved.get(control)
        spec, model_spec = _control_spec(manifest, control, model) if manifest else (None, {})
        oob = ((spec or {}).get("out_of_band_overrides") or {}).get("env")
        rec: dict = {"control": control, "harness": harness, "model": model,
                     "requested": req["value"] if req else None,
                     "requested_from": f"{req['level']}:{req['origin']}" if req else None}
        if oob:
            rec["out_of_band_env"] = oob
        if req is None:
            note = (model_spec.get("default") or (spec or {}).get("default") or {}).get("meaning") if spec else None
            rec["applied"] = {"value": None, "via": None, "state": "not_set",
                              "meaning": note or "nothing requested: the harness/provider default applies"}
        else:
            values = model_spec.get("values") if spec else None
            if not spec or not values:
                raise Unsupported(f"{control} is not supported for {harness or 'unknown harness'} / {model or 'unknown model'}")
            if req["value"] not in values:
                raise Unsupported(f"{control}={req['value']!r} is not supported for {harness} / {model}; "
                                  f"supported: {', '.join(values)}")
            argv += [spec["cli"], str(req["value"])]
            rec["applied"] = {"value": req["value"], "via": f"{spec['cli']} {req['value']}", "state": "applied"}
            eff = (model_spec.get("provider_effective") or {}).get(req["value"])
            if eff and eff != req["value"]:
                rec["provider_effective_documented"] = eff
            warn = (model_spec.get("warnings") or {}).get(req["value"])
            if warn:
                rec["warning"] = warn
        conf = (spec or {}).get("confirmation") or {}
        rec["confirmed"] = {"value": None, "state": "unknown" if conf.get("effective_value", "none") == "none" else "pending",
                            "evidence": conf.get("evidence")}
        records.append(rec)
    return argv, records


def adjust_env(env: dict, records: list[dict]) -> dict:
    """Make the child environment consistent with the records: an applied value must not be outranked by an
    out-of-band variable (removed and noted); when nothing is applied, an out-of-band value is recorded because it,
    not NEXUS, determines the effective setting. Mutates and returns `env`."""
    for rec in records:
        oob = rec.get("out_of_band_env")
        if not oob:
            continue
        if rec["applied"]["state"] == "applied" and oob in env:
            env.pop(oob)
            rec["out_of_band_removed"] = oob
        elif rec["applied"]["state"] == "not_set" and env.get(oob):
            rec["out_of_band"] = {"env": oob, "value": env[oob], "note": "set outside NEXUS; it determines the effective value"}
    return env


def layers_for(role: str, cfg: dict, global_cfg: dict | None = None, task: dict | None = None,
               turn: dict | None = None) -> list[tuple[str, str, dict | None]]:
    """Collect the explicit overrides that exist today: global (`<data root>/config.json` execution.<role>),
    project (runtime `execution.<role>`), task (`execution` on the task record), turn (one owner message)."""
    out: list[tuple[str, str, dict | None]] = []
    g = ((global_cfg or {}).get("execution") or {}).get(role)
    if g:
        out.append(("global", "data-root config", g))
    p = (cfg.get("execution") or {}).get(role)
    if p:
        out.append(("project", cfg.get("project_id") or "project", p))
    if task and task.get("execution"):
        out.append(("task", task.get("id") or "task", task["execution"]))
    if turn:
        out.append(("turn", turn.get("origin", "owner message"), turn.get("values")))
    return out
