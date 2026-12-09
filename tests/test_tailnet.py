"""D133 (DECIDE9 §6): the approved Tailscale route is verified, never configured, by NEXUS. Drift (Funnel, Serve to the
local API or another port, raw TCP forwards, lock off, key expiry off) disables the mobile path with an owner alert
until acknowledged; agents may not run the tailscale CLI, while NEXUS's own check still works (D26). Stub CLI only."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import tailnet

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
HOST = "desk.tail1234.ts.net:443"
OK_SERVE = {"TCP": {"443": {"HTTPS": True}}, "Web": {HOST: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8443"}}}}}
OK_LOCK = {"Enabled": True}
OK_STATUS = {"Self": {"KeyExpiry": "2027-06-01T00:00:00Z"}}


def runner(serve=OK_SERVE, lock=OK_LOCK, status=OK_STATUS, rc=0):
    def run(*args):
        if args[:2] == ("serve", "status"):
            return rc, json.dumps(serve)
        if args[:2] == ("lock", "status"):
            return 0, json.dumps(lock)
        return 0, json.dumps(status)
    return run


def test_the_approved_configuration_is_ok_and_each_drift_is_named():
    assert tailnet.check(8443, runner()) == {"state": "ok", "problems": []}
    cases = [
        (dict(OK_SERVE, AllowFunnel={HOST: True}), OK_LOCK, OK_STATUS, "Funnel"),
        ({**OK_SERVE, "Web": {HOST: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:51800"}}}}}, OK_LOCK, OK_STATUS,
         "local API"),
        ({**OK_SERVE, "Web": {HOST: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:3000"}}}}}, OK_LOCK, OK_STATUS,
         "not the mobile gateway"),
        ({**OK_SERVE, "TCP": {"443": {"HTTPS": True}, "22": {"TCPForward": "127.0.0.1:22"}}}, OK_LOCK, OK_STATUS,
         "port 22"),
        ({**OK_SERVE, "Web": {HOST: {"Handlers": {"/files": {"Path": "C:/"}}}}}, OK_LOCK, OK_STATUS, "not a proxy"),
        (OK_SERVE, {"Enabled": False}, OK_STATUS, "tailnet lock"),
        (OK_SERVE, OK_LOCK, {"Self": {"KeyExpiry": None}}, "key expiry"),
    ]
    for serve, lock, status, word in cases:
        res = tailnet.check(8443, runner(serve, lock, status))
        assert res["state"] == "drift" and any(word in p for p in res["problems"]), (word, res)
    assert tailnet.check(8443, runner(rc=1))["state"] == "error"


def test_not_installed_is_simply_unavailable(monkeypatch):
    monkeypatch.setattr(tailnet, "find_cli", lambda: None)
    assert tailnet.check(8443) == {"state": "not_configured", "problems": [],
                                   "message": "remote: not configured, local-only"}


def test_drift_disables_the_mobile_path_until_the_owner_acknowledges(tmp_path):
    import gateway
    rs = gateway.RemoteState(tmp_path)
    rs.set_enabled(True)
    bad = tailnet.check(8443, runner(serve=dict(OK_SERVE, AllowFunnel={HOST: True})))
    act = tailnet.enforce(tmp_path, bad, rs)
    assert act["action"] == "disabled_and_alerted" and act["was_enabled"] is True
    assert rs.load().get("enabled") is False and "Funnel" in json.dumps(tailnet.alert(tmp_path))
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(tmp_path)
    r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "remote", "enable"], capture_output=True, text=True,
                       env=env, timeout=120)
    assert r.returncode != 0 and "drift alert" in (r.stdout + r.stderr)             # refused while the alert is open
    assert tailnet.acknowledge(tmp_path) is True and tailnet.alert(tmp_path) is None
    r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "remote", "enable"], capture_output=True, text=True,
                       env=env, timeout=120)
    assert r.returncode == 0 and json.loads(r.stdout)["enabled"] is True              # the legitimate path
    assert tailnet.enforce(tmp_path, {"state": "ok", "problems": []}, rs)["action"] == "none"
    with pytest.raises(ValueError):
        tailnet.set_expected_port(tmp_path, 51800)                                     # never the local API port


def test_agents_cannot_run_the_cli_but_the_keepers_own_check_still_works(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "privacy"))
    import content_free as cf
    for cmd in ("tailscale serve status", '"C:\\Program Files\\Tailscale\\tailscale.exe" funnel 443 on',
                "git log && tailscale up --accept-routes"):
        ok, why = cf.guard("Bash", {"command": cmd})
        assert not ok and "tailscale CLI" in why, cmd
    assert cf.guard("Bash", {"command": "git status"})[0]                               # unrelated commands pass
    import orch
    import fnmatch
    denied = lambda c: any(fnmatch.fnmatchcase(c, p) for p in orch.LOW_BASH_DENY)
    for c in ("tailscale up", "npm test && tailscale up", "C:/tools/tailscale.exe funnel 443 on"):
        assert denied(c), c                                               # D146: each form is denied by a pattern
    assert not denied("git status") and not denied("cat docs/tailscale.md")   # legitimate commands run
    # The keeper's own check runs the CLI directly (no agent guard in the path): a stub tailscale answers.
    stub = tmp_path / "stub.py"
    stub.write_text("import sys, json\na = sys.argv[1:3]\n"
                    f"print(json.dumps({OK_SERVE!r} if a == ['serve','status'] else {OK_LOCK!r} if a == ['lock','status'] "
                    f"else {OK_STATUS!r}))\n", encoding="utf-8")
    cmdf = tmp_path / "tailscale.cmd"
    cmdf.write_text(f'@"{sys.executable}" "{stub}" %*\n', encoding="utf-8")
    monkeypatch.setattr(tailnet, "find_cli", lambda: str(cmdf))
    assert tailnet.check(8443) == {"state": "ok", "problems": []}
