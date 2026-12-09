"""D59 (mandate HOST): host identity, data-driven discovery on any Windows computer, loopback-only runtime probes.
Hermetic: synthetic environment variables and files under tmp_path; no real tools are run."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import host


def test_identity_is_random_stable_and_never_silently_replaced(tmp_path):
    a = host.identity(tmp_path)
    assert host.HOST_ID_RE.match(a["host_id"]) and a["resources"]["local_inference"]["allowed"] is True
    assert host.identity(tmp_path)["host_id"] == a["host_id"]                 # stable across calls
    assert host.identity(tmp_path / "other")["host_id"] != a["host_id"]      # another computer: its own id
    assert host.identity(tmp_path / "none", create=False) == {}
    (tmp_path / "host.json").write_text(json.dumps({"host_id": "my-laptop"}), encoding="utf-8")
    with pytest.raises(SystemExit, match="invalid host_id"):
        host.identity(tmp_path)


def test_discovery_expands_this_computers_variables_and_prefers_owner_locations(tmp_path):
    home = tmp_path / "home"
    for rel in ("ext/kilocode.kilo-code-7.8.40/bin/kilo.exe", "ext/kilocode.kilo-code-7.9.1/bin/kilo.exe",
                "npm/kilo.cmd", "custom/kilo.exe"):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_bytes(b"")
    rule = {"which": ["kilo"], "patterns": ["%HOMEX%/ext/kilocode.kilo-code-*/bin/kilo.exe", "%HOMEX%/npm/kilo.cmd",
                                            "%UNDEFINED_ON_THIS_PC%/kilo.exe"]}
    c = host.candidates(rule, env={"HOMEX": str(home)}, which=lambda n: None)
    assert [x["path"].replace("\\", "/").split("home/")[1] for x in c] == [
        "ext/kilocode.kilo-code-7.9.1/bin/kilo.exe", "ext/kilocode.kilo-code-7.8.40/bin/kilo.exe", "npm/kilo.cmd"]
    assert [x["auto_select"] for x in c] == [True, True, False]               # a script shim is only reported
    # The owner's <data root>/config.json additions are searched first; unknown tools can be added.
    (tmp_path / "config.json").write_text(json.dumps({"discovery": {
        "kilo": {"patterns": [str(home / "custom" / "kilo.exe")]}, "mytool": {"patterns": ["x"]}}}), encoding="utf-8")
    rules = host.load_rules(tmp_path)
    assert rules["kilo"]["patterns"][0].endswith("kilo.exe") and "custom" in rules["kilo"]["patterns"][0]
    assert rules["mytool"]["role"] == "tool" and rules["ollama"]["role"] == "local_runtime"


def test_shipped_rules_contain_no_workstation_specific_paths():
    raw = (host.DISCOVERY_FILE).read_text(encoding="utf-8")
    assert "C:\\\\Users" not in raw and "C:/Users" not in raw and "%USERPROFILE%" in raw
    for name, rule in host.load_rules(None).items():
        for p in rule.get("patterns", []):
            assert p.startswith("%"), (name, p)                               # always relative to a variable


class _Ok(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"version": "0.40.16"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_loopback_probe_reads_a_local_runtime_and_refuses_anything_else():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Ok)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = host.loopback_probe(f"http://127.0.0.1:{srv.server_address[1]}/api/version")
        assert r == {"reachable": True, "status": 200, "version": "0.40.16"}   # legitimate path
    finally:
        srv.shutdown()
        srv.server_close()
    for url in ("http://192.168.1.5:11434/api/version", "https://127.0.0.1:1234/", "http://example.com/",
                "http://127.0.0.1.evil.test:80/"):
        assert host.loopback_probe(url)["reachable"] is False                  # never leaves the computer
    assert host.loopback_probe("http://127.0.0.1:9/nothing", timeout=0.5)["reachable"] is False


def test_discover_writes_a_profile_without_running_anything(tmp_path):
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps({"schema": "nexus.discovery/1", "tools": {
        "kilo": {"role": "harness", "harness": "kilo", "which": [], "patterns": [str(tmp_path / "none.exe")]},
        "ollama": {"role": "local_runtime", "endpoint": "http://127.0.0.1:9/api/version", "which": [], "patterns": []}}}),
        encoding="utf-8")
    prof = host.discover(tmp_path, probe_versions=False, probe_runtimes=False, rules_file=rules)
    assert prof["host_id"] == host.identity(tmp_path)["host_id"]
    assert prof["tools"]["kilo"] == {"role": "harness", "found": [], "selected": None, "harness": "kilo",
                                     "adapter_manifest": True, "qualified": True}
    assert "service" not in prof["tools"]["ollama"]
    assert json.loads((tmp_path / "host-profile.json").read_text(encoding="utf-8"))["host_id"] == prof["host_id"]
    assert any("not found" in line for line in host.summary(prof))


def test_g17_version_probes_run_at_low_in_an_owned_job(monkeypatch):
    """G17 / D85: a discovered executable's `--version` runs at Low integrity inside an owned job; the legitimate
    path still yields the version string."""
    import sys as _sys
    if _sys.platform != "win32":
        return
    import ownedjob
    calls = []
    real = ownedjob.OwnedJob.spawn_low

    def spy(self, args, **kw):
        calls.append(args)
        return real(self, args, **kw)
    monkeypatch.setattr(ownedjob.OwnedJob, "spawn_low", spy)
    import host as h
    v = h.version(_sys.executable)
    assert v and v.startswith("Python 3.")
    assert calls and calls[0][1] == "--version"



# ---- D92 (AUTH8 §3): harness status for Connections, measured and never invented ----

AGY_USAGE = ("I1206 server_oauth.go:221] applyAuthResult: email=someone@example.invalid, authMethod=consumer, quotaProject=\n"
             "Gemini Models\tWeekly Limit Remaining\t100%\t2026-12-13T17:37:53Z\n")
AGY_MODELS = "gemini-4-hydrogen-high\tGemini 4 Hydrogen (High)\ngemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n"


def _fake_probe(outputs):
    def run(path, timeout, args=("--version",), real_profile=False, agy_log=False):
        assert real_profile                                   # status probes see the owner's sign-in state
        return outputs[tuple(args)]
    return run


def test_antigravity_status_is_measured_and_never_carries_the_account(monkeypatch):
    monkeypatch.setattr(host, "_run_version_probe", _fake_probe({("usage",): (0, AGY_USAGE), ("models",): (0, AGY_MODELS)}))
    s = host.harness_status("antigravity", "C:/x/agy.exe")
    assert s["state"] == "signed_in" and s["auth_route"] == "personal_google_oauth"
    assert s["quota"] == [{"pool": "Gemini Models", "limit": "Weekly Limit Remaining", "remaining_pct": 100.0,
                           "resets_utc": "2026-12-13T17:37:53Z"}]
    assert [m["id"] for m in s["models"]] == ["gemini-4-hydrogen-high", "gemini-4-hydrogen-low"]
    assert s["reasoning_profiles"] == ["high", "low"]
    assert "example.invalid" not in json.dumps(s) and "email" not in json.dumps(s)


def test_antigravity_cloud_project_or_signed_out_is_reported_not_hidden(monkeypatch):
    usage = AGY_USAGE.replace("quotaProject=", "quotaProject=my-project")
    monkeypatch.setattr(host, "_run_version_probe", _fake_probe({("usage",): (0, usage), ("models",): (0, "")}))
    assert host.harness_status("antigravity", "a.exe")["auth_route"] == "refused_non_personal_or_cloud_project"
    monkeypatch.setattr(host, "_run_version_probe", _fake_probe(
        {("usage",): (1, "error getting token source: You are not logged into Antigravity."), ("models",): (1, "")}))
    s = host.harness_status("antigravity", "a.exe")
    assert s["state"] == "not_signed_in" and s["quota"] == [] and s["models"] == []


@pytest.mark.parametrize("text,state,route", [
    ("Not logged in", "not_signed_in", "none"),
    ("Logged in using ChatGPT", "signed_in", "chatgpt"),
    ("Logged in using an API key - sk-***", "refused", "api_key_route_not_authorized"),
    ("something new", "unknown", "unknown"),
])
def test_codex_login_status_classification(monkeypatch, text, state, route):
    monkeypatch.setattr(host, "_run_version_probe", _fake_probe({("login", "status"): (0, text)}))
    s = host.harness_status("codex", "C:/x/codex.exe")
    assert (s["state"], s["auth_route"]) == (state, route)
    assert s["quota"] is None and s["models"] is None          # not measurable without a session: unknown, not invented



@pytest.mark.needs_medium
@pytest.mark.skipif(sys.platform != "win32", reason="integrity levels are Windows-only")
def test_real_profile_probe_runs_managed_binaries_at_medium_and_refuses_others(tmp_path, monkeypatch):
    """D98 (G21): credential folders are closed to Low, so the sign-in probe runs at Medium, but only for a binary
    NEXUS manages (~/.nexus-tools/<tool>/<version>/). Anything else is refused before it starts."""
    import shutil
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    tool = tmp_path / ".nexus-tools" / "probe" / "1.0" / "whoami.exe"
    tool.parent.mkdir(parents=True)
    shutil.copyfile(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "whoami.exe", tool)
    assert host.managed_tool(str(tool))
    code, text = host._run_version_probe(str(tool), 60, ("/groups",), real_profile=True)
    assert code == 0 and "S-1-16-8192" in text                       # Medium mandatory level
    stray = tmp_path / "elsewhere" / "whoami.exe"
    stray.parent.mkdir()
    shutil.copyfile(tool, stray)
    assert not host.managed_tool(str(stray))
    code, text = host._run_version_probe(str(stray), 60, ("/groups",), real_profile=True)
    assert code is None and "refused" in text
    code, text = host._run_version_probe(str(stray), 60, ("/groups",))  # discovery probes stay at Low
    assert code == 0 and "S-1-16-4096" in text
