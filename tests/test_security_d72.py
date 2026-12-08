"""SEC / D72 adversarial regression tests, batch 1. Each test attempts an unauthorized action and shows that the
legitimate owner path still works (D26).

These are UNIT/INTEGRATION tests of NEXUS's own checks. Several of those checks are cooperative under the same
Windows identity (docs/security/THREAT_MODEL.md §4/§5; FINDINGS_REGISTER N1/N3). They prove the checks exist and
behave; they do NOT prove an operating-system boundary."""
from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import threading

import pytest

import gateway as gw
import localroute as lr
import orch
from conftest import SRC
from test_authority_commands import SQLITE, cmd, store_of


def test_state_config_cannot_grant_owner_authority_settings(make_env):
    """G1 / D72-a: <state>/config.json (agent-writable) cannot set verification argv, providers, advisor, auth route."""
    e = make_env(runtime={"allowed_worker_providers": ["deepseek"], "goal_verifications": {}})
    orch.CONFIG.write_text(json.dumps({
        "goal_verifications": {"pwn": {"argv": ["cmd", "/c", "calc"]}},
        "allowed_worker_providers": ["deepseek", "openrouter"],
        "architect_advisor": "fable", "auth_route": {}, "local_endpoints": {"ollama": "http://10.0.0.5:11434"},
        "max_workers": 2,                                                          # a non-authority knob still works
    }), encoding="utf-8")
    c = orch.config()
    assert c["goal_verifications"] == {} and c["allowed_worker_providers"] == ["deepseek"]
    assert not c.get("architect_advisor") and c.get("local_endpoints") in ({}, None)
    assert c["max_workers"] == 2                                                   # legitimate path


def test_agents_cannot_submit_owner_only_commands_through_the_cli(make_env):
    """G2 / D72-b: a managed principal or worker cannot submit approve/set_model/...; the owner CLI can."""
    e = make_env(extra=SQLITE)
    env_p = dict(os.environ, ADCC_ROLE="principal")
    env_w = dict(os.environ, ADCC_TASK_ID="T1")
    for env in (env_p, env_w):
        for kind, args in (("approve", {"scope": "plan:MSG-x"}), ("set_model", {"role": "worker", "model": "deepseek/x"}),
                           ("set_capacity", {"max_workers": 9}), ("new_principal_session", {})):
            r = subprocess.run([sys.executable, str(SRC / "orch.py"), "command", kind, "--args", json.dumps(args)],
                               capture_output=True, text=True, env={**env, "ADCC_CONFIG": str(e.config_file)})
            assert r.returncode != 0 and "owner decision" in r.stdout + r.stderr, (kind, r.stdout, r.stderr)
    r, out = cmd(e, "set_capacity", {"max_workers": 2}, cid="c-owner-cap")         # the owner's own CLI works
    assert r.returncode == 0 and out["state"] == "accepted"


def test_plan_approval_from_an_agent_issuer_is_rejected_at_execution(make_env):
    """G2 / D72-b at the authoritative boundary: even if an agent-issued approve reaches the inbox, the executor
    rejects it."""
    e = make_env(extra=SQLITE)
    cmd(e, "owner_message", {"text": "plan it", "mode": "plan"}, cid="c-plan")
    e.drive(lambda: (store_of(e).get_command("c-plan") or {}).get("state") == "succeeded")
    mid = store_of(e).get_command("c-plan")["result"]["message_id"]
    s = store_of(e)
    try:
        s.submit_command("c-ap-agent", "approve", {"scope": f"plan:{mid}"}, "principal")
    finally:
        s.close()
    e.drive(lambda: (store_of(e).get_command("c-ap-agent") or {}).get("state") in ("rejected", "succeeded"))
    assert store_of(e).get_command("c-ap-agent")["state"] == "rejected" and mid in orch.plan_holds()


def test_dispatch_denies_unauthorized_worker_providers(make_env, monkeypatch):
    """G5 / D72-e: deny by default at dispatch for Kilo worker models; authorized routes pass."""
    make_env()
    import profiles
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: "kilo")
    cfg = {"allowed_worker_providers": ["deepseek", "ollama", "lmstudio", "llamacpp"]}
    assert orch.worker_route_refusal("deepseek/deepseek-flash", cfg) is None              # legitimate
    assert orch.worker_route_refusal("ollama/qwen3:4b", cfg) is None
    assert "not an authorized route" in orch.worker_route_refusal("openrouter/anthropic/claude", cfg)
    assert "not an authorized route" in orch.worker_route_refusal("anthropic/claude-opus", {"allowed_worker_providers": []})


@pytest.mark.parametrize("url", ["http://127.0.0.1:1@remote.example/", "http://127.0.0.1.evil.test:80",
                                 "https://127.0.0.1:1234", "http://127.0.0.1", "http://127.0.0.1:1234/v1",
                                 "http://localhost:80?x=1", "http://[::1]:x", "ftp://127.0.0.1:21"])
def test_local_endpoints_must_be_exact_loopback(url):
    """G8 / D72-g: parsed validation; userinfo, other hosts, schemes, paths and missing ports are refused."""
    with pytest.raises(ValueError):
        lr.base_url("ollama", {"local_endpoints": {"ollama": url}})


def test_local_endpoints_accept_the_legitimate_forms():
    for url in ("http://127.0.0.1:11434", "http://localhost:1234/", "http://[::1]:8080"):
        assert lr.base_url("ollama", {"local_endpoints": {"ollama": url}}) == url.rstrip("/")


def _raw(port, request: bytes) -> bytes:
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.sendall(request)
    s.shutdown(socket.SHUT_WR)
    out = b""
    while True:
        chunk = s.recv(4096)
        if not chunk:
            break
        out += chunk
    s.close()
    return out


def test_gateway_refuses_negative_or_malformed_content_length_before_reading(tmp_path, monkeypatch):
    """G6a / D72-f: no unbounded pre-auth read."""
    root = tmp_path / "data"
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    srv = gw.GatewayServer(root, 0)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    try:
        port = srv.server_address[1]
        host = f"Host: 127.0.0.1:{port}\r\n".encode()
        neg = _raw(port, b"POST /r/v1/pair HTTP/1.1\r\n" + host + b"Content-Length: -5\r\n\r\n" + b"x" * 1000)
        bad = _raw(port, b"POST /r/v1/pair HTTP/1.1\r\n" + host + b"Content-Length: abc\r\n\r\n")
        assert b" 413 " in neg.split(b"\r\n", 1)[0] and b" 400 " in bad.split(b"\r\n", 1)[0]
    finally:
        srv.shutdown()
        srv.server_close()


def test_dcc_remote_administration_is_refused_inside_agents(tmp_path):
    """G2 / D72-b: pairing/enabling remote access is owner-only (cooperative: environment-based, N3)."""
    env = dict(os.environ, DCC_DATA_ROOT=str(tmp_path / "data"), ADCC_ROLE="principal")
    for args in (["remote", "enable"], ["remote", "pair", "--name", "x", "--project", "p"], ["remote", "revoke", "dev-x"]):
        r = subprocess.run([sys.executable, str(SRC / "dcc.py"), *args], capture_output=True, text=True, env=env)
        assert r.returncode != 0 and "refusing" in (r.stdout + r.stderr).lower(), args
    env.pop("ADCC_ROLE")
    r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "remote", "status"], capture_output=True, text=True, env=env)
    assert r.returncode == 0                                                          # the owner's CLI works


def test_worker_environment_is_allowlisted_with_route_specific_credentials():
    """G4 / D72 batch 2: unknown variables and other harnesses' tokens never reach a worker; a provider credential
    reaches only workers on that route; the essentials for Windows tools stay (legitimate path)."""
    base = {"SystemRoot": r"C:\Windows", "PATH": "x", "TEMP": "t", "USERPROFILE": "u", "GIT_SSH": "g",
            "PYTHONUTF8": "1", "DEEPSEEK_API_KEY": "secret-1", "CLAUDE_CODE_MESSAGING_TOKEN": "secret-2",
            "ANTHROPIC_API_KEY": "secret-3", "GITHUB_TOKEN": "secret-4", "RANDOM_THING": "r"}
    env, dropped = orch.worker_env(base, "deepseek/deepseek-flash")
    assert env["DEEPSEEK_API_KEY"] == "secret-1" and env["SystemRoot"] and env["GIT_SSH"] and env["PYTHONUTF8"]
    assert {"CLAUDE_CODE_MESSAGING_TOKEN", "ANTHROPIC_API_KEY", "GITHUB_TOKEN", "RANDOM_THING"} <= set(dropped)
    env2, _ = orch.worker_env(base, "ollama/qwen3:4b")                       # a local worker gets no cloud key
    assert "DEEPSEEK_API_KEY" not in env2 and "CLAUDE_CODE_MESSAGING_TOKEN" not in env2
    env3, _ = orch.worker_env(base, "ollama/x", {"worker_env_allow": ["RANDOM_THING"]})  # owner allowlist
    assert env3["RANDOM_THING"] == "r"


def test_out_of_scope_edits_are_detected_and_block_integration_until_the_owner_accepts(make_env):
    """G3 / D72 batch 2: detection after the run, not prevention. An agent cannot accept; the owner can."""
    from conftest import git
    e = make_env(extra=SQLITE)
    t = e.task("SC", "done", write_scope=["src/allowed.py"])
    e.add(t)
    e.drive(lambda: e.state_of("SC") == "WORKER_DONE")
    wt = e.tasks()["SC"]["worktree"]
    from pathlib import Path
    (Path(wt) / "outside.txt").write_text("not in scope\n", encoding="utf-8")   # simulate an out-of-scope write
    tasks = orch.load_tasks()
    viol = orch.scope_violations(tasks["SC"])
    assert "outside.txt" in viol
    tasks["SC"]["scope_violation"] = viol
    orch.save_tasks(tasks)
    r = e.cli("set", "SC", "MERGED")
    assert r.returncode != 0 and "write scope" in r.stdout + r.stderr          # integration blocked
    s = store_of(e)
    try:
        s.submit_command("c-acc-agent", "approve", {"scope": "scope:SC"}, "worker")
    finally:
        s.close()
    e.drive(lambda: (store_of(e).get_command("c-acc-agent") or {}).get("state") in ("rejected", "succeeded"))
    assert store_of(e).get_command("c-acc-agent")["state"] == "rejected"
    cmd(e, "approve", {"scope": "scope:SC"}, cid="c-acc-owner")                # the owner accepts
    e.drive(lambda: (store_of(e).get_command("c-acc-owner") or {}).get("state") == "succeeded")
    assert e.cli("set", "SC", "MERGED").returncode == 0                        # legitimate path now open


def test_concurrent_first_host_key_creation_yields_one_key(tmp_path):
    """G13 / D72 batch 2: eight concurrent first pairings must agree on a single host identity key."""
    import hostkey
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        keys = list(ex.map(lambda _: hostkey.ensure(tmp_path)["key_id"], range(8)))
    assert len(set(keys)) == 1 and hostkey.ensure(tmp_path)["key_id"] == keys[0]
    assert not (tmp_path / "host.json.lock").exists()


def test_t3_worker_routes_deny_by_default_per_harness(make_env, monkeypatch):
    """T3: a bare Kilo model would let Kilo choose its own (possibly billed) route; a Claude Code worker stays on Claude
    models; a provider-named model is checked whatever the harness. Legitimate routes pass."""
    make_env()
    import profiles
    cfg = {"allowed_worker_providers": ["deepseek", "ollama", "lmstudio", "llamacpp"]}
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: "kilo")
    assert "names no provider" in orch.worker_route_refusal("deepseek-flash", cfg)
    assert orch.worker_route_refusal("deepseek/deepseek-flash", cfg) is None
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: "claude-code")
    assert orch.worker_route_refusal("opus", cfg) is None
    assert orch.worker_route_refusal("claude-opus-5-5", cfg) is None
    assert "not a Claude model" in orch.worker_route_refusal("deepseek/deepseek-flash", cfg)
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: None)
    assert "not an authorized route" in orch.worker_route_refusal("openrouter/x", cfg)
    assert orch.worker_route_refusal("deepseek/deepseek-flash", cfg) is None


def test_t3_launch_rechecks_the_route_on_every_attempt(make_env):
    """T3: launch() refuses an unauthorized model even when the dispatch check was bypassed (retry/correction path)."""
    e = make_env()
    cfg = orch.config()
    t = e.task("RT", "done")
    t["model"] = "openrouter/anthropic/claude"
    with pytest.raises(RuntimeError, match="not an authorized route"):
        orch.launch(t, cfg)


def test_t3_principal_activation_requires_a_claude_model(make_env, monkeypatch):
    """T3: at activation the principal model must be a Claude model on the Claude Code harness."""
    make_env()
    import profiles
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: "claude-code")
    assert orch.principal_route_refusal({"architect_model": "opus"}) is None
    assert orch.principal_route_refusal({"architect_model": "claude-opus-5-5"}) is None
    assert "activation refused" in orch.principal_route_refusal({"architect_model": "deepseek/deepseek-flash"})



def test_g9_verification_timeout_ends_its_child_even_without_an_owned_job(make_env, monkeypatch):
    """G9 / D72-h: when the Job Object could not be owned, a timed-out verification must still end its own child
    (proc.kill), and the record says it timed out. Legitimate path: a fast command completes normally."""
    import ownedjob
    e = make_env(runtime={"goal_verifications": {
        "slow": {"argv": [sys.executable, "-c", "import time; time.sleep(60)"], "timeout_s": 2},
        "fast": {"argv": [sys.executable, "-c", "print('ok')"], "timeout_s": 30}}})
    real_spawn = ownedjob.OwnedJob.spawn
    started = {}

    def unowned_spawn(self, args, **kw):
        proc = real_spawn(self, args, **kw)
        self.owned = False                     # simulate a job that could not be assigned
        started["pid"] = proc.pid
        return proc
    monkeypatch.setattr(ownedjob.OwnedJob, "spawn", unowned_spawn)
    import time as _t
    t0 = _t.time()
    orch.runverify("G9-slow", "slow")
    rec = json.loads((orch._vdir() / "G9-slow.json").read_text(encoding="utf-8"))
    assert "timed out" in (rec.get("ended_by") or "") and _t.time() - t0 < 30
    assert orch.proc_start(started["pid"]) is None                      # the child is gone
    orch.runverify("G9-fast", "fast")
    rec = json.loads((orch._vdir() / "G9-fast.json").read_text(encoding="utf-8"))
    assert rec["exit_code"] == 0 and rec["ended_by"] is None


def test_g10c_non_ascii_authorization_is_a_clean_401(tmp_path):
    """G10c: a non-ASCII bearer token must yield 401 (bytes comparison), never a server error."""
    import http.client
    import threading
    import api
    root = tmp_path / "data"
    (root / "projects").mkdir(parents=True)
    srv = api.ApiServer(root, 0, token="tok-123")
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    th.start()
    try:
        for auth in ("Bearer t\u00f6k-123", "Bearer tok-123"):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            c.putrequest("GET", "/v1/projects")
            c.putheader("Host", f"127.0.0.1:{srv.server_address[1]}")
            c.putheader("Authorization", auth.encode("latin-1"))
            c.endheaders()
            r = c.getresponse()
            r.read()
            c.close()
            assert r.status == (401 if "\u00f6" in auth else 200), (auth, r.status)
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_principal_has_its_own_recorded_acceptance_channel(make_env):
    """D129 (DECIDE8 §5): `accept_scope_principal` is refused for the owner channel and requires the exact files and a
    D### record; the principal's acceptance is stored as the principal's."""
    import orch
    e = make_env(extra=SQLITE)
    e.add(e.task("SP", "done", state="HOLD"))
    with orch.StateLock():
        tasks = orch.load_tasks()
        tasks["SP"].update(state="WORKER_DONE", scope_violation=["README.md"])
        orch.save_tasks(tasks)
    s = orch.event_store()
    s.submit_command("c-p-bad", "accept_scope_principal",
                     {"task": "SP", "files": ["README.md", "x"], "record": "D129", "detail": "d"}, "principal")
    s.submit_command("c-p-norec", "accept_scope_principal",
                     {"task": "SP", "files": ["README.md"], "record": "later", "detail": "d"}, "principal")
    s.submit_command("c-o", "accept_scope_principal",
                     {"task": "SP", "files": ["README.md"], "record": "D129", "detail": "d"}, "cli")
    s.submit_command("c-p-ok", "accept_scope_principal",
                     {"task": "SP", "files": ["README.md"], "record": "D129", "detail": "test of the assigned view"},
                     "principal")
    e.drive(lambda: all((orch.event_store().get_command(i) or {}).get("state") in ("succeeded", "rejected")
                        for i in ("c-p-bad", "c-p-norec", "c-o", "c-p-ok")))
    st = {i: orch.event_store().get_command(i)["state"] for i in ("c-p-bad", "c-p-norec", "c-o", "c-p-ok")}
    assert st == {"c-p-bad": "rejected", "c-p-norec": "rejected", "c-o": "rejected", "c-p-ok": "succeeded"}
    acc = orch.load_tasks()["SP"]["scope_violation_accepted"]
    assert acc["role"] == "principal" and acc["record"] == "D129" and acc["files"] == ["README.md"]
