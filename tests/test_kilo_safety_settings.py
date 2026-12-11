"""D163 (owner, KILOSETTINGS): every NEXUS worker's Kilo runs with continue_loop_on_deny off (a refusal ends that
line of work, the D152 stop-on-refusal rule), web search off (queries would leave the machine), OpenTelemetry off,
and Kilo's default plugins disabled (kilo-indexing would send file chunks to an embedding API). Checked in the configs
NEXUS writes, in the environments it gives workers, and in Kilo's own effective configuration."""
import glob
import json
import os
import subprocess
from pathlib import Path

import pytest

import localroute
import orch


def _assert_safe(cfg: dict):
    assert cfg["experimental"]["continue_loop_on_deny"] is False
    assert cfg["experimental"].get("openTelemetry") is False
    assert cfg["web_search"] is False


def test_every_nexus_kilo_config_has_the_three_settings_off():
    _assert_safe(orch.mode1_kilo_config("deepseek/deepseek-flash"))      # Low workers
    _assert_safe(orch.mode0_kilo_config("deepseek/deepseek-flash"))      # Medium (mode0) workers
    _assert_safe(orch.acp_kilo_config("deepseek/deepseek-flash"))        # ACP runs
    _assert_safe(localroute.kilo_config("ollama/qwen", {}))              # local models


def test_worker_environments_disable_kilos_default_plugins(make_env, tmp_path):
    make_env()
    assert orch.low_worker_env({}, tmp_path)["KILO_DISABLE_DEFAULT_PLUGINS"] == "1"
    env = {"USERPROFILE": str(tmp_path / "x"), "XDG_CONFIG_HOME": str(tmp_path / "y")}  # the Low shape returns early
    orch.isolate_kilo_config_home(env, "T1-1")
    assert env["KILO_DISABLE_DEFAULT_PLUGINS"] == "1"


def test_the_standing_rules_tell_workers_a_refusal_ends_that_line_of_work():
    text = " ".join(orch.STANDING_RULES) if isinstance(orch.STANDING_RULES, (list, tuple)) else str(orch.STANDING_RULES)
    assert "refus" in text.lower()


def _kilo() -> str | None:
    hits = sorted(glob.glob(os.path.join(os.environ.get("USERPROFILE", ""), ".trae", "extensions",
                                         "kilocode.kilo-code-*", "bin", "kilo.exe")))
    return hits[-1] if hits else None


@pytest.mark.real_home("Kilo is installed in the owner's profile (Trae extension)")
@pytest.mark.needs_medium  # D158: a Low merge gate cannot see the owner's Trae extension; the canonical gate runs it
@pytest.mark.skipif(os.name != "nt", reason="Windows Kilo")
def test_kilos_effective_config_for_a_worker_has_all_three_off_and_no_indexing(make_env, tmp_path):
    make_env()
    kilo = _kilo()
    assert kilo, "Kilo is required on the canonical gate's host (a skip would hide the D163 check)"
    ad = tmp_path / "agent"
    (ad / "repo").mkdir(parents=True)
    kdir = ad / "xdg" / "config" / "kilo"
    kdir.mkdir(parents=True)
    (kdir / "kilo.jsonc").write_text(json.dumps(orch.mode1_kilo_config("deepseek/deepseek-flash")), encoding="utf-8")
    env = orch.low_worker_env({k: v for k, v in os.environ.items() if not k.startswith(("ADCC_", "KILO_CONFIG"))}, ad)
    r = subprocess.run([kilo, "debug", "config"], cwd=str(ad / "repo"), env=env, capture_output=True, text=True,
                       timeout=180, creationflags=0x08000000)
    eff = json.loads(r.stdout[r.stdout.find("{"):])
    _assert_safe(eff)
    assert not any("indexing" in str(p) for p in eff.get("plugin", [])), eff.get("plugin")
