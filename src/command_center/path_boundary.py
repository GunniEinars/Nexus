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
