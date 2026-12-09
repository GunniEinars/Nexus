"""KILOSCOPE / KILOSCOPE2 (D151): NEXUS's Kilo settings are scoped to NEXUS.

* NEXUS Kilo workers never load the owner's global Kilo config (~/.config/kilo, shared by every project of this
  Windows user): each run gets an empty NEXUS-owned config home and a complete NEXUS-owned config.
* NEXUS never writes to the global Kilo config: no plugin, no permission change (2026-12-09: a globally installed
  NEXUS plugin and a global `external_directory: ask` interfered with another project's sessions).
Each check has its legitimate path (D26)."""
import json
import os
import re
from pathlib import Path

import orch

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"


def test_a_medium_worker_gets_a_complete_nexus_config(make_env):
    make_env()
    cfg = orch.mode0_kilo_config("deepseek/deepseek-flash")
    perm = cfg["permission"]
    assert cfg["enabled_providers"] == ["deepseek"] and cfg["mcp"] == {}
    assert perm["edit"] == "allow" and perm["external_directory"] == "allow"      # nothing left implicit
    assert all(perm["bash"][p] == "deny" for p in orch.LOW_BASH_DENY) and perm["bash"]["*"] == "allow"
    assert len(cfg["plugin"]) == 1 and cfg["plugin"][0].endswith("nexus-path-boundary.js")
    ext = {"*": "deny", "C:/x/*": "allow"}
    assert orch.mode0_kilo_config("deepseek/deepseek-flash", ext)["permission"]["external_directory"] == ext


def test_a_nexus_kilo_run_gets_an_isolated_config_home_and_a_low_worker_keeps_its_own(make_env, tmp_path):
    make_env()
    env = {"USERPROFILE": os.environ.get("USERPROFILE", ""), "PATH": "x"}
    orch.isolate_kilo_config_home(env, "T1-1")
    home = Path(env["XDG_CONFIG_HOME"])
    assert home == orch.STATE / "kilo-xdg" / "T1-1" and (home / "kilo").is_dir()
    assert not any((home / "kilo").iterdir())                                # empty: no global plugin or permission
    env2 = {"USERPROFILE": os.environ.get("USERPROFILE", ""), "XDG_CONFIG_HOME": r"C:\Users\x\.config"}
    orch.isolate_kilo_config_home(env2, "T2-1")                              # the owner's own value is replaced
    assert Path(env2["XDG_CONFIG_HOME"]) == orch.STATE / "kilo-xdg" / "T2-1"
    low = {"USERPROFILE": str(tmp_path / "agents" / "a" / "home"), "XDG_CONFIG_HOME": str(tmp_path / "agents" / "a")}
    orch.isolate_kilo_config_home(low, "T3-1")
    assert low["XDG_CONFIG_HOME"] == str(tmp_path / "agents" / "a")           # legitimate path: kept


def test_nexus_never_writes_to_the_global_kilo_config(make_env, tmp_path):
    """Every NEXUS code path that builds or applies a Kilo config runs here with a per-test home; nothing may appear
    under <home>/.config/kilo. The source may only read the guard-loaded marker there."""
    make_env()
    gk = Path.home() / ".config" / "kilo"
    assert not gk.exists()
    import localroute
    import path_boundary
    orch.mode0_kilo_config("deepseek/deepseek-flash", {"*": "deny"})
    orch.mode1_kilo_config("deepseek/deepseek-flash")
    orch.acp_kilo_config("deepseek/deepseek-flash")
    localroute.kilo_config("ollama/m", {})
    path_boundary.write_overlay_with(tmp_path / "overlay.json", {"*": "deny"})
    orch.isolate_kilo_config_home({"USERPROFILE": os.environ.get("USERPROFILE", "")}, "G-1")
    assert not gk.exists(), sorted(p.relative_to(Path.home()).as_posix() for p in gk.rglob("*"))
    allowed = {("adcc_settings.py", "guard_loaded_marker"), ("credlabels.py", "TARGETS"), ("orch.py", "CODEX_MXC_DENY"),
               ("orch.py", "XDG_CONFIG_HOME, else ~/.config/kilo"),
               ("orch.py", '"kilo" / "AGENTS.md"'), ("orch.py", "(~/.config/kilo/AGENTS.md")}                 # read-only: the owner's general rules (RESUME C)
    hits = []
    for f in list(SRC.glob("*.py")) + list((SRC / "kilo_plugins").glob("*.js")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if re.search(r"\.config.{0,8}kilo|\"\.config\", \"kilo\"", line):
                if not any(f.name == n and k in line for n, k in allowed):
                    hits.append(f"{f.name}: {line.strip()[:120]}")
    assert not hits, hits                       # a new reference to the global Kilo folder needs a reviewed reason
