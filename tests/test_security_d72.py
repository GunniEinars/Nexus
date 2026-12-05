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
