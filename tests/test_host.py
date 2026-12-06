"""D59 (mandate HOST): host identity, data-driven discovery on any Windows computer, loopback-only runtime probes.
Hermetic: synthetic environment variables and files under tmp_path; no real tools are run."""
from __future__ import annotations

import json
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
                                     "adapter_manifest": True}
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

