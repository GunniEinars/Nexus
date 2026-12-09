"""D123 (owner mandate APPCTL): service keys are entered from the app and stored encrypted (piped, never echoed,
never in argv, commands or logs); a saved key reaches only the workers whose route needs it; the sign-in start of
NEXUS is created and removed from the app with paths derived from the installation. Synthetic secrets only."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
SECRET = "sk-synthetic-not-a-real-key-0123456789"


def dcc(root, *args, stdin=None):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(root)
    return subprocess.run([sys.executable, str(SRC / "dcc.py"), *args], input=stdin, capture_output=True, text=True,
                          env=env, timeout=120)


@pytest.mark.needs_medium
def test_a_key_piped_from_the_app_is_stored_and_never_echoed(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    r = dcc(root, "credentials", "set", "deepseek", "--stdin", stdin=SECRET + "\n")
    assert r.returncode == 0, r.stderr
    assert SECRET not in r.stdout + r.stderr and json.loads(r.stdout)["stored"] is True
    svc = {s["name"]: s for s in json.loads(dcc(root, "credentials", "services").stdout)["services"]}
    assert svc["deepseek"]["present"] is True and svc["groq"]["present"] is False
    assert svc["deepseek"]["env"] == "DEEPSEEK_API_KEY" and SECRET not in json.dumps(svc)
    assert SECRET.encode() not in (root / "credentials" / "deepseek.bin").read_bytes()   # encrypted at rest
    r = dcc(root, "credentials", "set", "deepseek", "--stdin", stdin="\n")              # empty input refused
    assert r.returncode == 2
    assert json.loads(dcc(root, "credentials", "remove", "deepseek").stdout)["removed"] is True


@pytest.mark.needs_medium
def test_a_saved_key_reaches_only_the_route_that_needs_it(tmp_path, monkeypatch):
    import credstore
    import orch
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    credstore.set_secret(tmp_path, "deepseek", SECRET)
    env = {"DEEPSEEK_API_KEY": "inherited-old-value"}
    assert orch.route_credentials(env, "deepseek/deepseek-flash") == ["DEEPSEEK_API_KEY"]
    assert env["DEEPSEEK_API_KEY"] == SECRET                                           # the app's key wins
    other = {}
    assert orch.route_credentials(other, "ollama/qwen3") == [] and other == {}         # never to another route
    # D146 (a catalogued mutation survived the checks above): with a second keyed route, the DeepSeek key never
    # reaches it, and that route's own key goes only into its own variable.
    monkeypatch.setattr(orch, "ROUTE_CREDENTIALS", {**orch.ROUTE_CREDENTIALS, "openrouter": ("OPENROUTER_API_KEY",)})
    other = {}
    assert orch.route_credentials(other, "openrouter/some-model") == [] and other == {}   # no key of its own: none
    credstore.set_secret(tmp_path, "openrouter", "sk-or-synthetic-0000000000000000")
    other = {}
    assert orch.route_credentials(other, "openrouter/some-model") == ["OPENROUTER_API_KEY"]
    assert other == {"OPENROUTER_API_KEY": "sk-or-synthetic-0000000000000000"}            # not DEEPSEEK_API_KEY
    monkeypatch.delenv("DCC_DATA_ROOT")
    assert orch.route_credentials({}, "deepseek/deepseek-flash") == []                 # no installation: unchanged


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sign-in start")
def test_sign_in_start_is_created_and_removed_with_installation_paths(tmp_path, monkeypatch):
    import dcc as d
    startup = tmp_path / "Startup"
    startup.mkdir()
    monkeypatch.setattr(d, "startup_folder", lambda: startup)
    monkeypatch.setattr(d, "keeper_ensure", lambda: False)                             # never start a real keeper
    monkeypatch.setattr(d, "data_root", lambda: tmp_path / "data")
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(d, "install_launcher", lambda: tmp_path / "data" / "bin" / "dcc.py")
    out = d.autostart("on")
    assert out["autostart"] is True and (startup / d.AUTOSTART_NAME).is_file()
    assert out["arguments"].endswith("keeper run") and str(tmp_path / "data" / "bin" / "dcc.py") in out["arguments"]
    assert Path(out["program"]).name.lower() in ("pythonw.exe", "python.exe")
    assert (tmp_path / "data" / "keeper" / "enabled").exists()
    assert d.autostart("status")["autostart"] is True
    assert d.autostart("off")["autostart"] is False and not (startup / d.AUTOSTART_NAME).exists()


def test_d135_a_path_like_runtime_id_is_refused(tmp_path):
    """D135: `runtime promote cc6d0ac2077c/` was accepted and written into current.json (2026-12-08)."""
    root = tmp_path / "data"
    (root / "runtime" / "abcdef012345").mkdir(parents=True)
    (root / "runtime" / "abcdef012345" / "MANIFEST.json").write_text("{}", encoding="utf-8")
    for bad in ("abcdef012345/", "abcdef012345\\", "../abcdef012345", "ABCDEF012345"):
        r = dcc(root, "runtime", "verify", bad)
        assert r.returncode != 0 and "invalid runtime id" in (r.stdout + r.stderr), bad
    r = dcc(root, "runtime", "verify", "abcdef012345")
    assert "invalid runtime id" not in (r.stdout + r.stderr)                       # a proper id gets past the check
