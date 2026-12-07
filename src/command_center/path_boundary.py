"""The NEXUS filesystem boundary for Kilo workers (D114, owner mandate RGSEARCH).

`kilo_plugins/nexus-path-boundary.js` refuses, before a tool runs, recursive searches of broad roots (drive roots,
X:/Users, profile roots), any call from an incorrect working directory and any access inside protected user trees
(OneDrive, Documents, Desktop, Downloads, ...). It is pure JavaScript, so it still works when the content-free guard's
Python is unavailable (the 2026-12-07 incident).

Every NEXUS-launched Kilo worker gets it through its NEXUS-owned config: mode0 cloud workers through a per-run
`KILO_CONFIG` overlay (Kilo merges it over the owner's global config; verified with `kilo debug config` 7.8.40), local
routes, restricted workers and ACP runs through the config NEXUS already writes for them. The plugin runs from the
immutable runtime snapshot, so a worker cannot edit it."""
from __future__ import annotations

import json
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent / "kilo_plugins" / "nexus-path-boundary.js"


def plugin_url() -> str:
    return "file:///" + PLUGIN.as_posix().lstrip("/")


def with_boundary(cfg: dict) -> dict:
    """The config with the boundary plugin added (once) to its plugin list."""
    out = dict(cfg)
    plugins = [p for p in (out.get("plugin") or []) if p != plugin_url()]
    out["plugin"] = [plugin_url(), *plugins]
    return out


def write_overlay(path: Path) -> Path:
    """A minimal KILO_CONFIG overlay that only adds the boundary (the owner's global config stays in force)."""
    path.write_text(json.dumps(with_boundary({"$schema": "https://app.kilo.ai/config.json"}), indent=2),
                    encoding="utf-8")
    return path


def _pat(p) -> str:
    return Path(p).as_posix()


def external_allowlist(done_file: Path, lock_files: list[Path], module_dir: Path, privacy_dir: Path | None,
                       python_dir: Path | None, temp_dir: str | None) -> dict:
    """D119 (R18A R2): Kilo's `external_directory` permission as a per-run allowlist instead of `allow`: everything
    outside the worktree is denied except what NEXUS itself puts in front of the worker (its done file, the lane locks,
    the NEXUS entry points it runs, the privacy guard, the dedicated Python and temp). Enabled per project by the
    owner setting `kilo_external_allowlist` after a live qualification; the path-boundary plugin stays the second,
    independent control."""
    # Kilo matches external_directory against the FOLDER of a file (QEXT1, 2026-12-07: an exact-file rule for the done
    # file did not match and the write tool was denied), so the done file needs its folder's glob. That folder holds
    # only done files; the supervisor accepts a done file only for the task and attempt it dispatched.
    rules = {"*": "deny", _pat(done_file): "allow", _pat(Path(done_file).parent) + "/*": "allow"}
    for f in lock_files:
        rules[_pat(f)] = "allow"
        rules[_pat(Path(f).parent / (Path(f).stem + ".queue")) + "/*"] = "allow"  # orch.heavy_* queue folder
    rules[_pat(module_dir) + "/*"] = "allow"
    for d in (privacy_dir, python_dir):
        if d:
            rules[_pat(d) + "/*"] = "allow"
    if temp_dir:
        rules[_pat(temp_dir) + "/*"] = "allow"
    return rules


def write_overlay_with(path: Path, external: dict | None) -> Path:
    """The mode0 overlay with the boundary plugin and, when enabled, the external-directory allowlist."""
    cfg = with_boundary({"$schema": "https://app.kilo.ai/config.json"})
    if external:
        cfg["permission"] = {"external_directory": external}
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return path
