"""D166 (owner A1 + ACCOUNTS): an isolated Claude Code config folder for NEXUS's headless principal.

The owner's global `~/.claude` carries third-party hooks (Orca's, since 2026-12-09) that would otherwise run inside
every principal activation, and one Claude account. A NEXUS principal folder:
- starts from the owner's global `settings.json` **without** third-party hooks and status line (Orca's), but keeps the
  owner's own guards (e.g. a project's privacy hook), so nothing protective is lost;
- carries its own account sign-in (the owner signs in once, interactively, with `CLAUDE_CONFIG_DIR` set to it);
- is labelled no-read-up for Low, so no worker can read the sign-in;
- is named in `<data root>/config.json` `principal_claude_config_dir`, which the supervisor passes to the principal.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

THIRD_PARTY_HOOK = re.compile(r"orca-agent-hook|[\\/]\.orca[\\/]", re.I)


def strip_third_party(settings: dict) -> dict:
    """Owner settings minus third-party hooks (Orca) and a third-party status line; everything else kept."""
    out = json.loads(json.dumps(settings))
    hooks = out.get("hooks") or {}
    for event in list(hooks):
        kept = []
        for group in hooks[event]:
            inner = [h for h in group.get("hooks", [])
                     if not THIRD_PARTY_HOOK.search(json.dumps(h))]
            if inner:
                kept.append({**group, "hooks": inner})
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if hooks:
        out["hooks"] = hooks
    else:
        out.pop("hooks", None)
    if THIRD_PARTY_HOOK.search(json.dumps(out.get("statusLine", ""))):
        out.pop("statusLine", None)
    return out


def prepare(data_root: Path, name: str, owner_settings: Path | None = None) -> dict:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name):
        raise ValueError("account folder name: lowercase letters, digits and dashes")
    folder = Path(data_root) / "claude" / name
    folder.mkdir(parents=True, exist_ok=True)
    src = owner_settings or Path(os.environ.get("USERPROFILE") or Path.home()) / ".claude" / "settings.json"
    base = json.loads(src.read_text(encoding="utf-8")) if src.is_file() else {}
    clean = strip_third_party(base)
    (folder / "settings.json").write_text(json.dumps(clean, indent=2), encoding="utf-8")
    labelled = False
    if os.name == "nt":
        import lowil
        lowil.set_label(folder, "ME", no_read_up=True, no_write_up=True)
        labelled = True
    cfg_path = Path(data_root) / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
    cfg["principal_claude_config_dir"] = str(folder)
    tmp = cfg_path.with_name(".config.json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.replace(tmp, cfg_path)
    removed = sum(len(g.get("hooks", [])) for gs in (base.get("hooks") or {}).values() for g in gs) - \
        sum(len(g.get("hooks", [])) for gs in (clean.get("hooks") or {}).values() for g in gs)
    return {"folder": str(folder), "hooks_kept": sorted((clean.get("hooks") or {}).keys()),
            "third_party_hooks_removed": removed, "status_line_removed": "statusLine" in base and "statusLine" not in clean,
            "labelled_no_read_up": labelled, "signed_in": (folder / ".credentials.json").is_file()}
