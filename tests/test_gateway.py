"""D52: NEXUS Mobile remote gateway (R1) — positive path and adversarial cases from the threat model. Loopback only,
stub data, no network beyond 127.0.0.1, no provider calls."""
from __future__ import annotations

import http.client
import hashlib
import json
import secrets
import threading
import time

import pytest

import dcc
import gateway as gw
import store as st
from test_dcc import make_repo


@pytest.fixture
def remote(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    monkeypatch.delenv("ADCC_TASK_ID", raising=False)
    monkeypatch.delenv("ADCC_ROLE", raising=False)
    for pid in ("alpha", "beta"):
        dcc.main(["project", "init", "--id", pid, "--repo", str(make_repo(tmp_path / pid)), "--worker-model", "m/x",
                  "--architect-model", "a", "--worker-command", "w.exe", "--architect-command", "a.exe"])
        s = st.Store(root / "projects" / pid / "state" / "dcc.sqlite3", pid)
        s.close()
    srv = gw.GatewayServer(root, 0)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    th.start()
    yield srv, gw.RemoteState(root), root
    srv.shutdown()
    srv.server_close()


class Device:
    def __init__(self, srv, device_id=None, key=None):
        self.srv, self.id, self.key = srv, device_id, key

    def call(self, method, path, body=None, *, ts=None, nonce=None, sig=None, host=None, device=None, xff=None):
        raw = json.dumps(body).encode() if body is not None else b""
        ts = ts if ts is not None else int(time.time() * 1000)
        nonce = nonce or secrets.token_urlsafe(18)
        sig = sig or (gw.sign(gw._unb64(self.key), method, path, ts, nonce, raw) if self.key else "x")
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        h = {"Host": host or f"127.0.0.1:{self.srv.server_address[1]}", "Content-Type": "application/json",
             "X-Nexus-Device": device or self.id or "", "X-Nexus-Timestamp": str(ts), "X-Nexus-Nonce": nonce,
             "X-Nexus-Signature": sig}
        if xff is not None:
            h["X-Forwarded-For"] = xff
        c.request(method, path, body=raw or None, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        self.last = (r.status, data, dict(r.getheaders()), nonce)
        return r.status, (json.loads(data) if data else None), nonce, ts


def pair(srv, state, projects=("alpha",)):
    p = state.start_pairing("Owner phone", list(projects))
    code, body, *_ = Device(srv).call("POST", "/r/v1/pair", {"pairing_secret": p["pairing_secret"]})
    assert code == 200, body
    assert "confirmation_code" not in p and body["status"] == "pending"           # G6f: bound to the device, not the QR
    assert body["confirmation_code"] == state.load()["devices"][body["device_id"]]["confirmation_code"]
    p = dict(p, confirmation_code=body["confirmation_code"])
    assert body["host"]["host_id"].startswith("h-")  # D59: the device learns which host it paired with
    return p, Device(srv, body["device_id"], body["device_key"])


def test_dpapi_roundtrip():
    assert gw.unprotect(gw.protect(b"secret-bytes")) == b"secret-bytes"


def test_disabled_by_default_and_kill_switch(remote):
    srv, state, _ = remote
    assert Device(srv).call("GET", "/r/v1/projects")[0] == 503
    state.set_enabled(True)
    _, dev = pair(srv, state)
    state.confirm_device(dev.id, state.load()["devices"][dev.id]["confirmation_code"])
    assert dev.call("GET", "/r/v1/projects")[0] == 200
    state.set_enabled(False)                                                     # kill switch: immediate
    assert dev.call("GET", "/r/v1/projects")[0] == 503


def test_pairing_is_single_use_confirmed_and_scoped(remote):
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state, ("alpha",))
    assert Device(srv).call("POST", "/r/v1/pair", {"pairing_secret": p["pairing_secret"]})[0] == 403   # reuse
    assert dev.call("GET", "/r/v1/projects")[0] == 401                             # pending until confirmed
    with pytest.raises(ValueError):
        state.confirm_device(dev.id, "000000" if p["confirmation_code"] != "000000" else "111111")
    state.confirm_device(dev.id, p["confirmation_code"])
    code, body, *_ = dev.call("GET", "/r/v1/projects")
    assert code == 200 and [x["id"] for x in body["projects"]] == ["alpha"]      # beta is not visible
    assert dev.call("GET", "/r/v1/projects/alpha/snapshot")[0] == 200
    assert dev.call("GET", "/r/v1/projects/beta/snapshot")[0] == 403
    assert dev.call("GET", "/r/v1/projects/alpha/execution")[0] == 200
    exp = state.start_pairing("Later", ["alpha"])
    s = state.load()
    for v in s["pairings"].values():
        v["expires"] = time.time() - 1
    state.save(s)
    assert Device(srv).call("POST", "/r/v1/pair", {"pairing_secret": exp["pairing_secret"]})[0] == 403  # expired


def test_signature_replay_clock_and_host(remote):
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    code, _, nonce, ts = dev.call("GET", "/r/v1/projects")
    assert code == 200
    assert dev.call("GET", "/r/v1/projects", nonce=nonce)[0] == 401              # replayed nonce
    assert dev.call("GET", "/r/v1/projects", sig="A" * 43)[0] == 401              # forged signature
    code, body, *_ = dev.call("GET", "/r/v1/projects", ts=int(time.time() * 1000) - 120_000)  # stale clock
    assert code == 401 and body["error"] == "clock" and "server_time_ms" in body   # D63: not a revocation
    other = Device(srv, dev.id, gw._b64(secrets.token_bytes(32)))
    assert other.call("GET", "/r/v1/projects")[0] == 401                          # wrong key for this device
    assert dev.call("GET", "/r/v1/projects", host="evil.example")[0] == 421


def test_commands_are_tiered_scoped_and_issued_as_the_device(remote):
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    cid = lambda n: f"{dev.id}-{n}"
    code, body, *_ = dev.call("POST", "/r/v1/projects/alpha/commands", {"command_id": cid("pause-01"), "kind": "pause"})
    assert code == 202 and body["state"] == "accepted"                            # emergency tier: no extra friction
    s = st.Store(root / "projects" / "alpha" / "state" / "dcc.sqlite3", "alpha")
    try:
        assert s.get_command(cid("pause-01"))["issued_by"] == f"device:{dev.id}"
    finally:
        s.close()
    msg = {"command_id": cid("msg-0001"), "kind": "owner_message", "args": {"text": "status?"}}
    assert dev.call("POST", "/r/v1/projects/alpha/commands", msg)[0] == 428       # standard tier needs confirmation
    assert dev.call("POST", "/r/v1/projects/alpha/commands", {**msg, "confirmed": True})[0] == 202
    assert dev.call("POST", "/r/v1/projects/alpha/commands",
                    {"command_id": cid("nps-0001"), "kind": "new_principal_session", "confirmed": True})[0] == 403
    assert dev.call("POST", "/r/v1/projects/alpha/commands", {"command_id": "desktop-cmd-1", "kind": "pause"})[0] == 400
    assert dev.call("POST", "/r/v1/projects/beta/commands", {"command_id": cid("pause-02"), "kind": "pause"})[0] == 403
    assert dev.call("POST", "/r/v1/projects/alpha/commands", {"command_id": cid("x-000001"), "kind": "rm_rf"})[0] == 400


def test_revocation_destroys_the_key_and_audit_has_no_secrets(remote):
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    assert dev.call("GET", "/r/v1/projects")[0] == 200
    state.revoke(dev.id)
    assert dev.call("GET", "/r/v1/projects")[0] == 401
    assert "secret_dpapi" not in state.load()["devices"][dev.id]
    audit = (root / "remote" / "audit.jsonl").read_text(encoding="utf-8")
    assert "device_revoked" in audit and "request_refused" in audit
    assert dev.key not in audit and p["pairing_secret"] not in audit
    raw_state = (root / "remote" / "state.json").read_text(encoding="utf-8")
    assert p["pairing_secret"] not in raw_state                                   # only hashes are stored


def test_owner_cli_pairs_confirms_and_revokes(remote, capsys):
    srv, state, _ = remote
    assert dcc.main(["remote", "enable"]) in (None, 0)
    assert dcc.main(["remote", "pair", "--name", "Phone", "--project", "alpha"]) in (None, 0)
    out = state.load()
    assert out["enabled"] is True and len(out["pairings"]) == 1
    with pytest.raises(SystemExit, match="unknown project"):
        dcc.main(["remote", "pair", "--name", "Phone", "--project", "nope"])
    capsys.readouterr()
    assert dcc.main(["remote", "status"]) in (None, 0)
    assert json.loads(capsys.readouterr().out)["pending_pairings"] == 1


def test_static_app_is_served_with_csp_and_never_escapes_its_directory(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    app = tmp_path / "app"
    (app / "assets").mkdir(parents=True)
    (app / "index.html").write_text("<!doctype html><title>NEXUS</title>", encoding="utf-8")
    (app / "assets" / "main.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("do not serve", encoding="utf-8")
    srv = gw.GatewayServer(root, 0, static_dir=app)
    th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    th.start()
    try:
        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            c.request("GET", path, headers={"Host": f"127.0.0.1:{srv.server_address[1]}"})
            r = c.getresponse()
            body = r.read()
            c.close()
            return r.status, r.getheader("Content-Security-Policy"), body
        assert get("/app/")[0] == 503                                            # disabled: nothing, not even the app
        gw.RemoteState(root).set_enabled(True)
        code, csp, body = get("/app/")
        assert code == 200 and b"NEXUS" in body and "default-src 'self'" in csp and "connect-src 'self'" in csp
        assert get("/app/assets/main.js")[2] == b"console.log(1)"
        for evil in ("/app/../secret.txt", "/app/%2e%2e/secret.txt", "/app/..%5csecret.txt", "/app/assets/../../secret.txt"):
            assert b"do not serve" not in get(evil)[2], evil                     # falls back to the app shell
        assert b"NEXUS" in get("/app/projects/alpha")[2]                          # client-side route -> shell
    finally:
        srv.shutdown()
        srv.server_close()


def test_tailscale_serve_host_is_accepted_only_when_configured(tmp_path, monkeypatch):
    """D56: Tailscale Serve forwards Host=<device>.<tailnet>.ts.net; it is accepted only when the owner passes it."""
    root = tmp_path / "data"
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    gw.RemoteState(root).set_enabled(True)
    for extra, expect in (((), 421), (("nx1.example-tailnet.ts.net",), 401)):
        srv = gw.GatewayServer(root, 0, extra_hosts=extra)
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        th.start()
        try:
            code = Device(srv).call("GET", "/r/v1/projects", host="nx1.example-tailnet.ts.net")[0]
            assert code == expect, (extra, code)                  # 401 = host accepted, request still unauthenticated
        finally:
            srv.shutdown()
            srv.server_close()


def test_host_identity_is_proven_at_pairing_and_every_response_is_signed(remote):
    """D59 multi-host stage 1: the device can tell WHICH host answered and detect an impersonating or replaced host."""
    srv, state, root = remote
    state.set_enabled(True)
    p = state.start_pairing("Owner phone", ["alpha"])
    code, red, *_ = Device(srv).call("POST", "/r/v1/pair", {"pairing_secret": p["pairing_secret"]})
    hid = red["host"]["host_id"]
    assert code == 200 and hid == p["host_id"]
    assert red["host_proof"] == gw.host_proof(p["pairing_secret"], hid, red["device_id"])         # legitimate host
    assert red["host_proof"] != gw.host_proof("guessed-secret", hid, red["device_id"])            # impostor cannot
    state.confirm_device(red["device_id"], red["confirmation_code"])
    d = Device(srv, red["device_id"], red["device_key"])
    code, body, nonce, _ = d.call("GET", "/r/v1/host")
    status, raw, headers, _ = d.last
    assert code == 200 and body["host_id"] == hid and headers["X-Nexus-Host"] == hid
    key = gw._unb64(red["device_key"])
    assert headers["X-Nexus-Response-Signature"] == gw.response_signature(key, hid, nonce, status, raw)  # verifies
    assert headers["X-Nexus-Response-Signature"] != gw.response_signature(key, hid, "other-nonce", status, raw)  # no replay
    assert headers["X-Nexus-Response-Signature"] != gw.response_signature(key, "h-" + "0" * 20, nonce, status, raw)
    code, body, nonce, _ = d.call("GET", "/r/v1/projects")
    status, raw, headers, _ = d.last
    assert body["host"]["host_id"] == hid
    assert headers["X-Nexus-Response-Signature"] == gw.response_signature(key, hid, nonce, status, raw)


def test_manifest_carries_a_per_host_install_identity(tmp_path, monkeypatch):
    import host
    root = tmp_path / "data"
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    app = tmp_path / "app"
    app.mkdir()
    (app / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (app / "manifest.webmanifest").write_text(json.dumps({"name": "NEXUS", "start_url": "/app/"}), encoding="utf-8")
    ident = host.identity(root)
    data = json.loads((root / "host.json").read_text(encoding="utf-8"))
    data["name"] = "Personal PC"
    (root / "host.json").write_text(json.dumps(data), encoding="utf-8")
    srv = gw.GatewayServer(root, 0, static_dir=app)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    try:
        gw.RemoteState(root).set_enabled(True)
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        c.request("GET", "/app/manifest.webmanifest", headers={"Host": f"127.0.0.1:{srv.server_address[1]}"})
        m = json.loads(c.getresponse().read())
        c.close()
        assert m["id"] == f"/app/?host={ident['host_id']}" and m["name"] == "NEXUS · Personal PC"
        assert m["start_url"] == "/app/"
    finally:
        srv.shutdown()
        srv.server_close()


def test_host_identity_key_is_pinned_at_pairing_and_provable_on_demand(remote):
    """D59 stage 2: the pairing reply carries the host's ES256 key and a signature binding it to this pairing;
    GET /r/v1/host proves possession of the same key for a fresh nonce. A wrong key or message never verifies."""
    import hostkey
    srv, state, root = remote
    state.set_enabled(True)
    p = state.start_pairing("Owner phone", ["alpha"])
    code, red, *_ = Device(srv).call("POST", "/r/v1/pair", {"pairing_secret": p["pairing_secret"]})
    hk, hid = red["host_key"], red["host"]["host_id"]
    assert code == 200 and hk["alg"] == "ES256" and hk["key_id"] == hostkey.key_id(hostkey._unb64(hk["public_raw"]))
    msg = hostkey.pairing_message(hid, red["device_id"], red["host_proof"], hk["key_id"])
    assert hostkey.verify(hk["public_raw"], msg, red["host_key_signature"])                     # legitimate
    assert not hostkey.verify(hk["public_raw"], msg + b"x", red["host_key_signature"])
    state.confirm_device(red["device_id"], red["confirmation_code"])
    d = Device(srv, red["device_id"], red["device_key"])
    code, body, nonce, _ = d.call("GET", "/r/v1/host")
    assert body["host_key"] == hk                                                               # same pinned key
    check = "\n".join(["nexus-host-key-check/1", hid, nonce]).encode()
    assert hostkey.verify(hk["public_raw"], check, body["key_check"])
    other = hostkey.ensure(root / "elsewhere")                                                 # another host's key
    assert other["key_id"] != hk["key_id"] and not hostkey.verify(other["public_raw"], check, body["key_check"])
    assert "private" not in json.dumps(body) and "private" not in json.dumps(red)              # never leaves the host


def test_rate_limit_is_429_not_a_revocation_and_the_device_recovers(remote, monkeypatch):
    """D63 (owner-decisions #7): rate limiting answers 429 with Retry-After; the device stays paired and works again."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    monkeypatch.setattr(gw, "RATE_PER_MIN", 2)
    assert [dev.call("GET", "/r/v1/projects")[0] for _ in range(2)] == [200, 200]   # legitimate path
    code, body, *_ = dev.call("GET", "/r/v1/projects")
    assert code == 429 and body["error"] == "too many requests" and dev.last[2].get("Retry-After") == "30"
    assert gw.RemoteState(state.dir.parent).load()["devices"][dev.id]["status"] == "active"
    monkeypatch.setattr(gw, "RATE_PER_MIN", 100)
    assert dev.call("GET", "/r/v1/projects")[0] == 200


# ------------------------------------------------------------------------------------------------ G6b
def _serve(root, **kwargs):
    srv = gw.GatewayServer(root, 0, **kwargs)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    return srv


def test_g6b_unauthenticated_bucket_refuses_the_31st_without_a_state_read(remote, monkeypatch):
    """G6b: 30 unauthenticated requests/min per client address; the 31st is 429 with Retry-After and never causes
    a state-file read (the bucket is consulted before RemoteState.load)."""
    srv, state, _ = remote
    state.set_enabled(True)
    srv.request_limiter.rate = 0.0  # deterministic burst: no refill mid-test (refill is covered below)
    loads = {"n": 0}
    real_load = gw.RemoteState.load

    def counting_load(self):
        loads["n"] += 1
        return real_load(self)

    monkeypatch.setattr(gw.RemoteState, "load", counting_load)
    for _ in range(30):
        assert Device(srv).call("GET", "/r/v1/projects")[0] == 401   # unauthenticated: refused, charged
    before = loads["n"]
    d = Device(srv)
    code, body, *_ = d.call("GET", "/r/v1/projects")
    assert code == 429 and body["error"] == "too many requests"
    assert int(d.last[2]["Retry-After"]) >= 1
    assert loads["n"] == before                                     # refused before any state read


def test_g6b_bucket_is_address_scoped_bounded_and_refills():
    """G6b: the bucket is per client address, evicts idle addresses (bounded table), and refills over time."""
    lim = gw.UnauthenticatedLimiter(rate_per_min=3, max_entries=2)
    t = 1000.0
    for _ in range(3):
        lim.charge("a", now=t)
    assert lim.check("a", now=t) is not None                         # 'a' is exhausted
    assert lim.check("b", now=t) is None                             # a different address is unaffected
    lim.charge("c", now=t)
    lim.charge("d", now=t)
    assert len(lim._buckets) <= 2                                    # table stays bounded
    # Real rate: 30/min means a token back within ~2 s and the bucket full after a minute.
    refill = gw.UnauthenticatedLimiter(rate_per_min=30)
    for _ in range(30):
        refill.charge("z", now=t)
    retry = refill.check("z", now=t)
    assert retry is not None and 1 <= retry <= 3
    assert refill.check("z", now=t + 61) is None


def test_g6b_authenticated_traffic_neither_consumes_nor_is_limited(remote):
    """G6b/D26: successful authenticated requests never consume the unauthenticated bucket, and the owner can still
    pair while the bucket is full."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    for _ in range(35):                                             # more than the 30/min bucket
        assert dev.call("GET", "/r/v1/projects")[0] == 200
    # The authenticated burst consumed nothing: an unauthenticated request still has a token (401, not 429).
    assert Device(srv).call("GET", "/r/v1/projects")[0] == 401
    pair(srv, state, ("alpha",))                                    # pairing still works for the owner (D26)


def test_g6b_forwarded_for_keys_independent_buckets(remote):
    """G6b: behind Tailscale Serve every request has the same loopback peer, so the last X-Forwarded-For entry
    (the proxy-appended real peer) keys the bucket; two peers have independent buckets."""
    srv, state, _ = remote
    state.set_enabled(True)
    srv.request_limiter.rate = 0.0                                 # deterministic burst
    for _ in range(30):
        assert Device(srv).call("GET", "/r/v1/projects", xff="100.64.0.1")[0] == 401
    assert Device(srv).call("GET", "/r/v1/projects", xff="100.64.0.1")[0] == 429
    assert Device(srv).call("GET", "/r/v1/projects", xff="100.64.0.2")[0] == 401   # other peer unaffected


def test_g6b_forwarded_for_does_not_lock_out_the_owner(remote):
    """G6b/D26: an attacker keyed by its forwarded address cannot 429 the owner's phone (different forwarded
    address): the signed GET is 200 and the signed emergency_stop is accepted."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    srv.request_limiter.rate = 0.0
    for _ in range(30):
        assert Device(srv).call("GET", "/r/v1/projects", xff="100.64.9.9")[0] == 401
    assert Device(srv).call("GET", "/r/v1/projects", xff="100.64.9.9")[0] == 429   # attacker exhausted
    assert dev.call("GET", "/r/v1/projects", xff="100.64.0.7")[0] == 200             # owner still allowed
    code, body, *_ = dev.call("POST", "/r/v1/projects/alpha/commands",
                              {"command_id": f"{dev.id}-stop-f1", "kind": "emergency_stop"}, xff="100.64.0.7")
    assert code == 202 and body["state"] == "accepted"                              # emergency stop accepted


def test_g6b_spoofed_forwarded_first_entry_does_not_escape(remote):
    """G6b: only the proxy-appended (last) X-Forwarded-For entry is trusted; a client-supplied first entry cannot
    move an attacker to a fresh bucket."""
    srv, state, _ = remote
    state.set_enabled(True)
    srv.request_limiter.rate = 0.0
    for _ in range(30):
        assert Device(srv).call("GET", "/r/v1/projects", xff="1.2.3.4, 100.64.5.5")[0] == 401
    # A different spoofed first entry but the same last (proxy-appended) address is the same, exhausted bucket.
    assert Device(srv).call("GET", "/r/v1/projects", xff="9.9.9.9, 100.64.5.5")[0] == 429


def test_g6b_unparsable_forwarded_for_falls_back_to_the_direct_peer(remote):
    """G6b: an unparsable last X-Forwarded-For entry falls back to the direct peer address (unchanged behaviour)."""
    srv, state, _ = remote
    state.set_enabled(True)
    srv.request_limiter.rate = 0.0
    for _ in range(30):
        assert Device(srv).call("GET", "/r/v1/projects", xff="not-an-ip")[0] == 401
    assert Device(srv).call("GET", "/r/v1/projects", xff="still-not-an-ip")[0] == 429  # same direct-peer bucket
    assert Device(srv).call("GET", "/r/v1/projects", xff="100.64.7.7")[0] == 401       # valid entry = new bucket


# ------------------------------------------------------------------------------------------------ G6c
def test_g6c_nonce_replay_is_refused_across_a_restart_and_a_fresh_request_is_accepted(remote):
    """G6c: a valid signed command captured before a restart is refused by a fresh RemoteState/gateway on the same
    data root (persisted nonces); a fresh request afterwards is accepted."""
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    captured = {"command_id": f"{dev.id}-cap-01", "kind": "pause"}
    code, body, nonce, ts = dev.call("POST", "/r/v1/projects/alpha/commands", captured)
    assert code == 202 and body["state"] == "accepted"
    sig = gw.sign(gw._unb64(dev.key), "POST", "/r/v1/projects/alpha/commands", ts, nonce, json.dumps(captured).encode())

    srv2 = _serve(root)                                             # simulated restart: same data root, new instance
    try:
        replayed = Device(srv2, dev.id, dev.key).call(
            "POST", "/r/v1/projects/alpha/commands", captured, nonce=nonce, ts=ts, sig=sig)
        assert replayed[0] == 401                                   # replay: 401 before any route/submit
        fresh = {"command_id": f"{dev.id}-fresh-01", "kind": "pause"}
        code, body, *_ = Device(srv2, dev.id, dev.key).call("POST", "/r/v1/projects/alpha/commands", fresh)
        assert code == 202 and body["state"] == "accepted"
        s = st.Store(root / "projects" / "alpha" / "state" / "dcc.sqlite3", "alpha")
        try:
            ids = {c["command_id"] for c in s.commands()}
        finally:
            s.close()
        assert {captured["command_id"], fresh["command_id"]} <= ids  # the replay submitted no new command
    finally:
        srv2.shutdown()
        srv2.server_close()


def test_g6c_nonce_file_is_bounded(tmp_path):
    """G6c: persisted nonces are pruned by age and per-device cap before being written, so the file stays bounded."""
    rs = gw.RemoteState(tmp_path / "data")
    now = time.time()
    cap = gw.RATE_PER_MIN * 3
    seen = {f"n{i}": now for i in range(cap + 200)}
    seen["stale"] = now - gw.NONCE_TTL_S - 5
    rs._nonces = {"dev-bounded": seen}
    rs._prune_nonces(rs._nonces["dev-bounded"], now)
    rs._save_nonces()
    stored = json.loads((tmp_path / "data" / "remote" / "nonces.json").read_text(encoding="utf-8"))
    assert len(stored["dev-bounded"]) <= cap
    assert "stale" not in stored["dev-bounded"]


def test_g6c_corrupt_nonce_file_fails_closed_then_recovers_after_the_window(remote):
    """G6c: a corrupt nonce file is unknown replay history, so requests are refused (clock) for one clock window and
    an honest request is accepted once the window has passed."""
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    (root / "remote" / "nonces.json").write_text("{not json", encoding="utf-8")
    rs = gw.RemoteState(root)
    assert rs._nonce_history_ok is False
    secret, path = gw._unb64(dev.key), "/r/v1/projects"
    nonce = secrets.token_urlsafe(18)
    ts = int(time.time() * 1000)
    sig = gw.sign(secret, "GET", path, ts, nonce, b"")
    with pytest.raises(PermissionError, match="clock"):
        rs.verify(dev.id, "GET", path, str(ts), nonce, sig, b"")
    # After start + CLOCK_WINDOW_MS an honest request is accepted (simulated by moving the recorded start back).
    rs.start_ms = (time.time() - gw.CLOCK_WINDOW_MS / 1000 - 5) * 1000
    nonce2 = secrets.token_urlsafe(18)
    ts2 = int(time.time() * 1000)
    sig2 = gw.sign(secret, "GET", path, ts2, nonce2, b"")
    assert rs.verify(dev.id, "GET", path, str(ts2), nonce2, sig2, b"")["device_id"] == dev.id
    assert "nonce_history_unreadable" in (root / "remote" / "audit.jsonl").read_text(encoding="utf-8")


def test_g6c_revoke_drops_the_devices_nonces(remote):
    """G6c: revoking a device removes its persisted replay history."""
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    for _ in range(3):
        assert dev.call("GET", "/r/v1/projects")[0] == 200
    before = json.loads((root / "remote" / "nonces.json").read_text(encoding="utf-8"))
    assert dev.id in before and len(before[dev.id]) >= 3
    state.revoke(dev.id)
    after = json.loads((root / "remote" / "nonces.json").read_text(encoding="utf-8"))
    assert dev.id not in after


# ------------------------------------------------------------------------------------------------ G6d
def test_g6d_emergency_command_bypasses_an_exhausted_general_limit(remote, monkeypatch):
    """G6d: once the general 120/min budget is exhausted a GET is 429, but an authenticated emergency command uses
    its own budget and is accepted."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    monkeypatch.setattr(gw, "RATE_PER_MIN", 1)
    assert dev.call("GET", "/r/v1/projects/alpha/snapshot")[0] == 200
    assert dev.call("GET", "/r/v1/projects/alpha/snapshot")[0] == 429       # general limit exhausted
    code, body, *_ = dev.call("POST", "/r/v1/projects/alpha/commands",
                              {"command_id": f"{dev.id}-stop-01", "kind": "emergency_stop"})
    assert code == 202 and body["state"] == "accepted"                      # emergency budget, authenticated
    assert dev.call("GET", "/r/v1/projects/alpha/snapshot")[0] == 429       # general limit unchanged


def test_g6d_emergency_commands_still_require_full_authentication(remote):
    """G6d: choosing the emergency budget never bypasses signature, clock or nonce checks."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    path = "/r/v1/projects/alpha/commands"
    body = {"command_id": f"{dev.id}-stop-02", "kind": "emergency_stop"}
    assert dev.call("POST", path, body, sig="A" * 43)[0] == 401                        # bad signature
    assert dev.call("POST", path, body, ts=int(time.time() * 1000) - 120_000)[0] == 401  # skewed clock
    code, out, nonce, ts = dev.call("POST", path, body)
    assert code == 202 and out["state"] == "accepted"
    assert dev.call("POST", path, body, nonce=nonce, ts=ts)[0] == 401                  # replayed nonce


def test_g6d_emergency_budget_exhaustion_returns_429_and_general_is_unaffected(remote, monkeypatch):
    """G6d: emergency commands have their own small budget; exceeding it is 429, while the general limit still works."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    monkeypatch.setattr(gw, "EMERGENCY_RATE_PER_MIN", 1)
    assert dev.call("POST", "/r/v1/projects/alpha/commands",
                    {"command_id": f"{dev.id}-stop-03", "kind": "emergency_stop"})[0] == 202
    code, body, *_ = dev.call("POST", "/r/v1/projects/alpha/commands",
                              {"command_id": f"{dev.id}-stop-04", "kind": "emergency_stop"})
    assert code == 429 and body["error"] == "too many requests"
    assert dev.call("GET", "/r/v1/projects")[0] == 200                       # general budget unaffected


def test_g6d_standard_commands_stay_on_the_general_limit(remote, monkeypatch):
    """G6d: a standard command (resume, confirmed) is still subject to the general per-device limit (D26 path)."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    monkeypatch.setattr(gw, "RATE_PER_MIN", 1)
    assert dev.call("POST", "/r/v1/projects/alpha/commands",
                    {"command_id": f"{dev.id}-resume-01", "kind": "resume", "confirmed": True})[0] == 202
    assert dev.call("POST", "/r/v1/projects/alpha/commands",
                    {"command_id": f"{dev.id}-resume-02", "kind": "resume", "confirmed": True})[0] == 429
    assert dev.call("POST", "/r/v1/projects/alpha/commands",
                    {"command_id": f"{dev.id}-stop-05", "kind": "emergency_stop"})[0] == 202


# ------------------------------------------------------------------------------------------------ G6g — audit chain
def _audit_bytes(root):
    return (root / "remote" / "audit.jsonl").read_bytes()


def _audit_records(root):
    return [json.loads(line) for line in _audit_bytes(root).split(b"\n") if line]


def _write_audit(root, records):
    (root / "remote" / "audit.jsonl").write_bytes(b"\n".join(records) + b"\n")


def test_g6g_empty_or_missing_audit_verifies_as_zero_records(tmp_path):
    """G6g: an empty or missing audit file is a valid empty chain, never an exception."""
    expected = {"ok": True, "records": 0, "first_bad": None, "legacy": 0}
    assert gw.verify_audit(tmp_path / "data" / "remote" / "audit.jsonl") == expected
    rs = gw.RemoteState(tmp_path / "data")
    assert rs.verify_audit() == expected
    rs.dir.mkdir(parents=True, exist_ok=True)
    rs.audit_file.write_bytes(b"")
    assert rs.verify_audit() == expected


def test_g6g_clean_chain_verifies(tmp_path):
    """G6g: a clean N-record chain verifies; the first prev is zeros and every later prev hashes the prior line."""
    root = tmp_path / "data"
    rs = gw.RemoteState(root)
    for i in range(5):
        rs.audit(event="probe", n=i)
    raw = [line for line in _audit_bytes(root).split(b"\n") if line]
    assert len(raw) == 5
    for i in range(1, 5):
        assert json.loads(raw[i])["prev"] == hashlib.sha256(raw[i - 1]).hexdigest()
    assert [json.loads(line)["seq"] for line in raw] == [1, 2, 3, 4, 5]
    assert json.loads(raw[0])["prev"] == "0" * 64
    assert gw.verify_audit(root / "remote" / "audit.jsonl") == {
        "ok": True, "records": 5, "first_bad": None, "legacy": 0}
    assert gw.RemoteState(root).verify_audit()["ok"] is True


def test_g6g_editing_a_middle_record_is_detected_at_the_next_seq(tmp_path):
    """G6g: editing record 3 keeps its own seq/prev valid, so record 4's prev no longer matches: first_bad == 4."""
    root = tmp_path / "data"
    rs = gw.RemoteState(root)
    for i in range(5):
        rs.audit(event="probe", n=i)
    raw = [line for line in _audit_bytes(root).split(b"\n") if line]
    edited = json.loads(raw[2])
    edited["n"] = 999
    raw[2] = json.dumps(edited).encode()
    _write_audit(root, raw)
    assert rs.verify_audit() == {"ok": False, "records": 3, "first_bad": 4, "legacy": 0}


def test_g6g_deleting_a_middle_record_is_detected_at_its_seq(tmp_path):
    """G6g: deleting record 3 shifts record 4 into position 3, whose seq no longer matches: first_bad == 3."""
    root = tmp_path / "data"
    rs = gw.RemoteState(root)
    for i in range(5):
        rs.audit(event="probe", n=i)
    raw = [line for line in _audit_bytes(root).split(b"\n") if line]
    del raw[2]
    _write_audit(root, raw)
    assert rs.verify_audit() == {"ok": False, "records": 2, "first_bad": 3, "legacy": 0}


def test_g6g_reordering_middle_records_is_detected_at_the_first_position(tmp_path):
    """G6g: swapping records 3 and 4 is detected at position 3."""
    root = tmp_path / "data"
    rs = gw.RemoteState(root)
    for i in range(5):
        rs.audit(event="probe", n=i)
    raw = [line for line in _audit_bytes(root).split(b"\n") if line]
    raw[2], raw[3] = raw[3], raw[2]
    _write_audit(root, raw)
    assert rs.verify_audit() == {"ok": False, "records": 2, "first_bad": 3, "legacy": 0}


def test_g6g_legacy_crlf_prefix_is_accepted_and_chained_after(tmp_path):
    """G6g: unchained legacy lines (including Windows CRLF) are accepted and counted; the first chained prev hashes
    the last legacy line's exact bytes."""
    root = tmp_path / "data"
    (root / "remote").mkdir(parents=True)
    legacy = [b'{"utc":"2026-01-01T00:00:00Z","event":"old1"}',
              b'{"utc":"2026-01-02T00:00:00Z","event":"old2"}']
    (root / "remote" / "audit.jsonl").write_bytes(b"\r\n".join(legacy) + b"\r\n")
    rs = gw.RemoteState(root)
    rs.audit(event="new1")
    rs.audit(event="new2")
    chained = _audit_records(root)[-2:]
    assert [r["seq"] for r in chained] == [1, 2]
    assert chained[0]["prev"] == hashlib.sha256(legacy[-1]).hexdigest()
    assert rs.verify_audit() == {"ok": True, "records": 2, "first_bad": None, "legacy": 2}


def test_g6g_partial_trailing_line_is_terminated_and_hashed_as_previous(tmp_path):
    """G6g: a crash-partial last line (no terminator) is hashed as-is; the next append terminates it so the new
    record stays on its own line and the chain verifies."""
    root = tmp_path / "data"
    (root / "remote").mkdir(parents=True)
    partial = b'{"utc":"2026-01-03T00:00:00Z","event":"crash-partial"}'
    (root / "remote" / "audit.jsonl").write_bytes(partial)
    rs = gw.RemoteState(root)
    rs.audit(event="after")
    raw = [line for line in _audit_bytes(root).split(b"\n") if line]
    assert len(raw) == 2 and raw[0] == partial                # partial line is terminated, new record is its own line
    assert json.loads(raw[1])["seq"] == 1
    assert json.loads(raw[1])["prev"] == hashlib.sha256(partial).hexdigest()
    assert rs.verify_audit() == {"ok": True, "records": 1, "first_bad": None, "legacy": 1}


@pytest.mark.skipif(__import__("os").name != "nt", reason="msvcrt byte-range locks")
def test_g6g_a_writer_that_finds_the_lock_file_empty_while_another_holds_it_still_appends(tmp_path):
    """D204 (17 Dec promotion, PermissionError 13 in the concurrency test below): two writers both found audit.lock
    empty; the first wrote its byte and locked it, the second's write into the locked byte was refused. Deterministic:
    another handle holds byte 0 of the still-empty lock file."""
    import msvcrt
    rs = gw.RemoteState(tmp_path / "data")
    rs.dir.mkdir(parents=True, exist_ok=True)
    (rs.dir / "audit.lock").write_bytes(b"")
    with open(rs.dir / "audit.lock", "a+b") as other:
        msvcrt.locking(other.fileno(), msvcrt.LK_NBLCK, 1)
        rs.audit(event="while-locked")                   # waits for the lock, then appends anyway (never dropped)
        other.seek(0)
        msvcrt.locking(other.fileno(), msvcrt.LK_UNLCK, 1)
    rs.audit(event="after")                              # D26: the normal path still locks and chains
    lines = [json.loads(x) for x in rs.audit_file.read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in lines] == ["while-locked", "after"] and [r["seq"] for r in lines] == [1, 2]
    assert rs.verify_audit()["ok"]


def test_g6g_concurrent_appends_from_two_states_keep_a_contiguous_chain(tmp_path):
    """G6g: N threads through one RemoteState plus a second RemoteState on the same root produce one chain whose
    seqs are contiguous (prev/seq read from the file at append time under a dedicated lock)."""
    root = tmp_path / "data"
    states = [gw.RemoteState(root), gw.RemoteState(root)]
    errors, barrier = [], threading.Barrier(8)

    def work(k):
        rs = states[k % 2]
        barrier.wait()
        try:
            for i in range(10):
                rs.audit(event="concurrent", worker=k, n=i)
        except Exception as exc:  # collected, asserted empty
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(k,)) for k in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    assert errors == []
    assert states[0].verify_audit() == {"ok": True, "records": 80, "first_bad": None, "legacy": 0}
    assert [r["seq"] for r in _audit_records(root)] == list(range(1, 81))


# ------------------------------------------------------------------------------------------------ G6e — device expiry
def test_g6e_fresh_device_expires_in_30_days_and_still_works(remote):
    """D26/G6e: confirmation sets expires_utc ≈ now + 30 days and the signed request is accepted."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    before = time.time()
    state.confirm_device(dev.id, p["confirmation_code"])
    rec = state.load()["devices"][dev.id]
    assert gw.REMOTE_DEVICE_DAYS == 30
    assert abs(gw._parse_utc(rec["expires_utc"]) - (before + 30 * 86400)) < 5
    assert dev.call("GET", "/r/v1/projects")[0] == 200


def test_g6e_device_days_override_is_used(remote):
    """G6e: state['device_days'] = 7 gives a ≈ 7-day session."""
    srv, state, _ = remote
    st = state.load()
    st["device_days"] = 7
    state.save(st)
    state.set_enabled(True)
    p, dev = pair(srv, state)
    before = time.time()
    state.confirm_device(dev.id, p["confirmation_code"])
    exp = gw._parse_utc(state.load()["devices"][dev.id]["expires_utc"])
    assert abs(exp - (before + 7 * 86400)) < 5


@pytest.mark.parametrize("bad", [0, 400, True, "7"])
def test_g6e_invalid_device_days_uses_the_default(remote, bad):
    """G6e: anything that is not an int in 1..365 (including bool and a numeric string) means the 30-day default."""
    srv, state, _ = remote
    st = state.load()
    st["device_days"] = bad
    state.save(st)
    state.set_enabled(True)
    p, dev = pair(srv, state)
    before = time.time()
    state.confirm_device(dev.id, p["confirmation_code"])
    exp = gw._parse_utc(state.load()["devices"][dev.id]["expires_utc"])
    assert abs(exp - (before + 30 * 86400)) < 5


def test_g6e_expired_device_gets_the_unknown_device_401_and_is_audited(remote):
    """G6e: an expired device is refused with exactly the unknown-device 401 body plus one device_expired audit line;
    a forged request for the same known id fails the signature first and writes no device_expired line."""
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    st = state.load()
    st["devices"][dev.id]["expires_utc"] = gw._utc(time.time() - 60)
    state.save(st)

    unknown_code, unknown_body, *_ = Device(srv).call("GET", "/r/v1/projects", device="dev-0000000000")
    code, body, *_ = dev.call("GET", "/r/v1/projects")
    assert unknown_code == code == 401
    assert body == unknown_body == {"error": "not authorized"}
    audit = (root / "remote" / "audit.jsonl").read_text(encoding="utf-8")
    assert '"device_expired"' in audit

    before = audit.count('"device_expired"')
    forged = Device(srv, dev.id, gw._b64(secrets.token_bytes(32)))
    assert forged.call("GET", "/r/v1/projects")[0] == 401
    after = (root / "remote" / "audit.jsonl").read_text(encoding="utf-8")
    assert after.count('"device_expired"') == before


def test_g6e_legacy_device_60_days_old_keeps_working_and_gets_a_fresh_expiry(remote):
    """G6e: an active device with no expires_utc confirmed 60 days ago starts a new default period now, not a lockout."""
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    st = state.load()
    rec = st["devices"][dev.id]
    rec.pop("expires_utc")
    rec["confirmed_utc"] = gw._utc(time.time() - 60 * 86400)
    state.save(st)
    assert "expires_utc" not in state.load()["devices"][dev.id]
    before = time.time()
    assert dev.call("GET", "/r/v1/projects")[0] == 200
    rec2 = state.load()["devices"][dev.id]
    assert abs(gw._parse_utc(rec2["expires_utc"]) - (before + 30 * 86400)) < 10
    assert '"device_expiry_set"' in (root / "remote" / "audit.jsonl").read_text(encoding="utf-8")


def test_g6e_legacy_device_5_days_old_expires_from_confirmation(remote):
    """G6e: confirmed 5 days ago and still inside the period: expires_utc = confirmed + 30 days."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    confirmed = time.time() - 5 * 86400
    st = state.load()
    rec = st["devices"][dev.id]
    rec.pop("expires_utc")
    rec["confirmed_utc"] = gw._utc(confirmed)
    state.save(st)
    assert dev.call("GET", "/r/v1/projects")[0] == 200
    exp = gw._parse_utc(state.load()["devices"][dev.id]["expires_utc"])
    assert abs(exp - (confirmed + 30 * 86400)) < 5


def test_g6e_renew_extends_an_expired_device_and_refuses_non_active_ones(remote):
    """G6e: renew works on an expired active device (next request accepted) and raises ValueError for pending,
    revoked and unknown ids."""
    srv, state, root = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    st = state.load()
    st["devices"][dev.id]["expires_utc"] = gw._utc(time.time() - 60)
    state.save(st)
    assert dev.call("GET", "/r/v1/projects")[0] == 401
    out = state.renew(dev.id)
    assert out["device_id"] == dev.id and out["status"] == "active"
    assert abs(gw._parse_utc(out["expires_utc"]) - (time.time() + 30 * 86400)) < 5
    assert dev.call("GET", "/r/v1/projects")[0] == 200
    assert '"device_renewed"' in (root / "remote" / "audit.jsonl").read_text(encoding="utf-8")

    _, pending = pair(srv, state)
    with pytest.raises(ValueError):
        state.renew(pending.id)
    state.revoke(dev.id)
    with pytest.raises(ValueError):
        state.renew(dev.id)
    with pytest.raises(ValueError):
        state.renew("dev-0000000000")


def test_g6e_devices_listing_exposes_expiry_fields(remote):
    """G6e: the owner listing exposes confirmed_utc and expires_utc when present."""
    srv, state, _ = remote
    state.set_enabled(True)
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    row = next(r for r in state.devices() if r["device_id"] == dev.id)
    assert row["expires_utc"] and row["confirmed_utc"]



def test_g6f_confirmation_code_is_bound_to_the_redeeming_device(remote):
    """G6f: a leaked pairing link redeemed by someone else yields a device-bound code different from the owner's;
    pending_devices shows each pending device with its code; the right code confirms only its own device."""
    srv, state, _ = remote
    state.set_enabled(True)
    p1, d1 = pair(srv, state)
    p2, d2 = pair(srv, state)
    assert p1["confirmation_code"] != p2["confirmation_code"] or d1.id != d2.id
    pend = {x["device_id"]: x["confirmation_code"] for x in state.pending_devices()}
    assert pend == {d1.id: p1["confirmation_code"], d2.id: p2["confirmation_code"]}
    if p1["confirmation_code"] != p2["confirmation_code"]:
        with pytest.raises(ValueError):
            state.confirm_device(d1.id, p2["confirmation_code"])                 # another device's code is refused
    state.confirm_device(d1.id, p1["confirmation_code"])
    assert d1.call("GET", "/r/v1/projects")[0] == 200 and d2.call("GET", "/r/v1/projects")[0] == 401
    assert [x["device_id"] for x in state.pending_devices()] == [d2.id]
    # the code is not derivable from the pairing secret alone (it depends on the device id and a fresh nonce)
    assert gw.device_confirmation_code("s", "dev-a", "n1") != gw.device_confirmation_code("s", "dev-a", "n2")



def test_g6e_owner_controls_device_days_and_renewal(remote):
    srv, state, _ = remote
    state.set_enabled(True)
    for bad in (0, 366, True, "30"):
        with pytest.raises(ValueError):
            state.set_device_days(bad)
    assert state.set_device_days(7) == {"device_days": 7}
    p, dev = pair(srv, state)
    state.confirm_device(dev.id, p["confirmation_code"])
    exp1 = state.load()["devices"][dev.id]["expires_utc"]
    state.set_device_days(60)
    state.renew(dev.id)
    assert state.load()["devices"][dev.id]["expires_utc"] > exp1
    assert dev.call("GET", "/r/v1/projects")[0] == 200


def test_the_request_signature_covers_every_documented_field():
    """D146: an independent implementation of the documented signature (D52): HMAC-SHA256 over method, path,
    timestamp, nonce and the body's SHA-256, newline-joined, URL-safe base64. Changing any field changes it."""
    import base64
    import hmac
    key, body = b"k" * 32, b'{"kind":"pause"}'
    msg = chr(10).join(["POST", "/r/v1/projects/alpha/commands", "1765000000000", "n0nce",
                      hashlib.sha256(body).hexdigest()]).encode()
    expected = base64.urlsafe_b64encode(hmac.new(key, msg, hashlib.sha256).digest()).decode().rstrip("=")
    got = gw.sign(key, "post", "/r/v1/projects/alpha/commands", 1765000000000, "n0nce", body)
    assert got.rstrip("=") == expected
    base = ("POST", "/r/v1/projects/alpha/commands", 1765000000000, "n0nce", body)
    for i, other in enumerate(("GET", "/r/v1/projects/beta/commands", 1765000000001, "n0ncf", b'{"kind":"resume"}')):
        changed = list(base)
        changed[i] = other
        assert gw.sign(key, *changed) != got, i
