"""D112 (GROQ §12, §14): the NEXUS free-only inference guard and the owner credential store, against a mock upstream.
No provider is called. Every refusal is local and spends no quota; the legitimate path forwards exactly once with
the stored key and returns the attributed response; the audit never contains prompt text or the key."""
import io
import json
import sys

import pytest

import credstore
import dcc
import inference_guard as ig

MODEL = "openai/gpt-oss-120b"
POLICY = {"providers": {"groq": {"mode": "free_only", "mechanism": "free_tier",   # D113 providers.json entry
                                 "base_url": "https://mock.invalid/openai", "credential": "groq",
                                 "models": {MODEL: {"limits": {"max_request_tokens": 7000, "rpm": 30, "rpd": 1000,
                                                               "tpm": 8000, "tpd": 200000, "reserve_pct": 10,
                                                               "source": "test", "as_of": "2026-12-07"}}}}}}
SECRET = "gsk_synthetic_not_a_real_key_0123456789"


class Upstream:
    def __init__(self, model=MODEL, status=200):
        self.calls, self.model, self.status = [], model, status

    def __call__(self, req, timeout=None):
        self.calls.append({"url": req.full_url, "auth": req.get_header("Authorization"),
                           "body": json.loads(req.data)})
        payload = {"id": "x", "model": self.model, "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                   "usage": {"prompt_tokens": 12, "completion_tokens": 3}}

        class R(io.BytesIO):
            status = self.status
            def __enter__(s): return s
            def __exit__(s, *a): return False
        return R(json.dumps(payload).encode())


def _guard(tmp_path, upstream=None, secret=SECRET):
    up = upstream or Upstream()
    g = ig.Guard(tmp_path, ig.Policy(POLICY), lambda name: secret if name == "groq" else None, upstream_opener=up)
    return g, up


def _body(**kw):
    return json.dumps({"model": MODEL, "messages": [{"role": "user", "content": "PROMPT-TEXT-CANARY"}],
                       "max_tokens": 256, **kw}).encode()


def _audit(tmp_path):
    return (tmp_path / "inference_guard" / "audit.jsonl").read_text(encoding="utf-8")


def test_legitimate_request_is_forwarded_once_with_the_stored_key_and_attributed(tmp_path):
    g, up = _guard(tmp_path)
    tok = g.issue("Q1", "groq", MODEL)
    status, out, _ = g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", _body())
    assert status == 200 and out["model"] == MODEL and len(up.calls) == 1
    assert up.calls[0]["url"] == "https://mock.invalid/openai/v1/chat/completions"
    assert up.calls[0]["auth"] == f"Bearer {SECRET}" and up.calls[0]["body"]["stream"] is False
    a = _audit(tmp_path)
    assert '"decision": "allow"' in a and "PROMPT-TEXT-CANARY" not in a and SECRET not in a and tok not in a


@pytest.mark.parametrize("method,path,code", [("GET", "/v1/models", 403), ("POST", "/v1/embeddings", 403),
                                              ("POST", "/v1/responses", 403), ("POST", "/api/settings", 403)])
def test_every_other_endpoint_is_refused_before_upstream(tmp_path, method, path, code):
    g, up = _guard(tmp_path)
    tok = g.issue("Q1", "groq", MODEL)
    assert g.decide(method, path, f"Bearer {tok}", _body())[0] == code and up.calls == []


@pytest.mark.parametrize("body,reason", [
    (_body(model="openai/gpt-oss-20b"), "model_mismatch"),
    (_body(models=[MODEL, "paid/model"]), "routing_fields"),
    (_body(fallbacks=["x"]), "routing_fields"),
    (_body(provider={"order": ["other"]}), "routing_fields"),
    (_body(extra_body={"x": 1}), "routing_fields"),
])
def test_substitution_and_fallback_attempts_are_refused(tmp_path, body, reason):
    g, up = _guard(tmp_path)
    tok = g.issue("Q1", "groq", MODEL)
    assert g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", body)[0] == 403
    assert up.calls == [] and f'"reason": "{reason}"' in _audit(tmp_path)


def test_unknown_or_revoked_tokens_and_unapproved_routes(tmp_path):
    g, up = _guard(tmp_path)
    assert g.decide("POST", "/v1/chat/completions", "Bearer nope", _body())[0] == 401
    tok = g.issue("Q1", "groq", MODEL)
    g.revoke(tok)
    assert g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", _body())[0] == 401
    with pytest.raises(ValueError):
        g.issue("Q1", "groq", "some/paid-model")
    with pytest.raises(ValueError):
        g.issue("Q1", "openrouter", MODEL)
    assert up.calls == []


def test_oversized_requests_and_the_rate_reserve_are_refused_locally(tmp_path):
    g, up = _guard(tmp_path)
    tok = g.issue("Q1", "groq", MODEL)
    big = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": "x" * 40000}]}).encode()
    assert g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", big)[0] == 413   # > 7000 tokens: never sent
    statuses = [g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", _body(max_tokens=2000), now=1000.0)[0]
                for _ in range(5)]
    assert statuses[:3] == [200, 200, 200] and 429 in statuses                         # tpm 8000 x 90% reserve
    assert len(up.calls) == statuses.count(200)


def test_attribution_mismatch_is_withheld_and_missing_credential_refused(tmp_path):
    g, up = _guard(tmp_path, upstream=Upstream(model="other/model"))
    tok = g.issue("Q1", "groq", MODEL)
    status, out, _ = g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", _body())
    assert status == 502 and "withheld" in out["error"] and "attribution_mismatch" in _audit(tmp_path)
    g2, up2 = _guard(tmp_path / "b", secret=None)
    tok2 = g2.issue("Q1", "groq", MODEL)
    assert g2.decide("POST", "/v1/chat/completions", f"Bearer {tok2}", _body())[0] == 503 and up2.calls == []


def test_the_server_binds_to_loopback_only(tmp_path):
    g, _ = _guard(tmp_path)
    srv = ig.make_server(g)
    try:
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()


@pytest.mark.needs_medium
@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI and integrity labels")
def test_credential_store_round_trip_never_prints_and_is_closed_to_low(tmp_path):
    import lowil
    credstore.set_secret(tmp_path, "groq", SECRET)
    assert credstore.get_secret(tmp_path, "groq") == SECRET
    assert SECRET.encode() not in (tmp_path / "credentials" / "groq.bin").read_bytes()      # encrypted at rest
    st = credstore.status(tmp_path)
    assert st == [{"name": "groq", "set_utc": st[0]["set_utc"], "present": True}] and SECRET not in json.dumps(st)
    assert "NR" in lowil.label_of(tmp_path / "credentials")
    for bad in ("", "a\nb", "x" * 5000):
        with pytest.raises(ValueError):
            credstore.set_secret(tmp_path, "groq", bad)
    with pytest.raises(ValueError):
        credstore.set_secret(tmp_path, "../x", SECRET)
    assert credstore.remove(tmp_path, "groq") and credstore.get_secret(tmp_path, "groq") is None


@pytest.mark.needs_medium
@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI")
def test_cli_reads_the_key_without_echo_and_is_refused_inside_agents(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": SECRET)
    assert dcc.main(["credentials", "set", "groq"]) in (None, 0)
    out = capsys.readouterr().out
    assert SECRET not in out and '"stored": true' in out
    assert dcc.main(["credentials", "status"]) == 0 and SECRET not in capsys.readouterr().out
    monkeypatch.setenv("ADCC_TASK_ID", "T1")
    with pytest.raises(SystemExit, match="refusing to set a provider credential from inside managed task T1"):
        dcc.main(["credentials", "set", "groq"])


def test_upstream_requests_identify_as_nexus_not_python_urllib(tmp_path):
    """Live finding 2026-12-07: Groq's Cloudflare front returns 403 (error 1010) to the default Python-urllib agent."""
    seen = {}

    class Up(Upstream):
        def __call__(self, req, timeout=None):
            seen["ua"] = req.get_header("User-agent")
            return super().__call__(req, timeout)
    g, _ = _guard(tmp_path, upstream=Up())
    tok = g.issue("Q1", "groq", MODEL)
    assert g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", _body())[0] == 200
    assert seen["ua"] == ig.USER_AGENT and "urllib" not in seen["ua"].lower()


def test_allow_lines_record_the_policy_mode(tmp_path):
    """DECIDE8 §7: every admitted call's audit line names the usage mode it was admitted under (free-only here)."""
    g, _ = _guard(tmp_path)
    tok = g.issue("Q1", "groq", MODEL)
    assert g.decide("POST", "/v1/chat/completions", f"Bearer {tok}", _body())[0] == 200
    allow = [json.loads(l) for l in _audit(tmp_path).splitlines() if '"allow"' in l]
    assert allow and allow[-1]["mode"] == "free_only"
