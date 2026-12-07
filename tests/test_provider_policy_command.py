"""D113 (BILLMODES): only the owner switches a provider's usage mode, through an audited command; invalid or unsafe
policies and credential-bearing entries are refused; principals cannot enable paid inference; the policy is readable
through the API, and mobile cannot send the command (no gateway tier)."""
import json

import api
import gateway
import orch
import provider_policy as pp
from test_allowance import settle
from test_authority_commands import SQLITE, cmd

FREE = {"mode": "free_only", "mechanism": "free_tier", "base_url": "https://api.groq.com/openai", "credential": "groq",
        "models": {"openai/gpt-oss-20b": {"limits": {"context": 131072, "tpm": 8000, "rpm": 30, "rpd": 1000,
                                                     "tpd": 200000, "source": "console.groq.com/docs/rate-limits",
                                                     "as_of": "2026-12-07"}}}}


def test_owner_sets_a_free_only_policy_audited_and_readable(make_env, tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env(extra=SQLITE)
    _, out = cmd(e, "set_provider_policy", {"provider": "groq", "entry": FREE, "reason": "GROQ free trial"}, cid="pp-1")
    res = settle(e, ["pp-1"])["pp-1"]
    assert res["state"] == "succeeded", res
    data = pp.load(root)
    assert pp.effective_mode(data["providers"]["groq"]) == "free_only"
    assert data["providers"]["groq"]["change_reason"] == "GROQ free trial"
    assert len(e.events("provider_policy_changed")) == 1
    view = api.Backend(root).providers()
    assert view["providers"][0]["provider"] == "groq" and view["providers"][0]["mode"] == "free_only"
    assert view["providers"][0]["problems"] == []


def test_unsafe_or_credential_bearing_policies_are_refused(make_env, tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    e = make_env(extra=SQLITE)
    bad = [{**FREE, "mode": "paid_uncapped"},                          # paid mode on a free tier
           {**FREE, "mode": "free_only", "mechanism": "pay_as_you_go"},  # would bill without a confirmed allowance
           {**FREE, "budgets": {"daily": 5}},                          # budgets outside paid_capped
           {**FREE, "api_key": "gsk_synthetic"},                       # never a credential in the policy
           {**FREE, "mode": "unlimited"}]
    for entry in bad:
        r, _ = cmd(e, "set_provider_policy", {"provider": "groq", "entry": entry})
        assert r.returncode != 0, entry
    r, _ = cmd(e, "set_provider_policy", {"provider": "../x", "entry": FREE})
    assert r.returncode != 0
    assert pp.load(tmp_path) == {}


def test_a_principal_cannot_enable_paid_inference_and_mobile_has_no_tier(make_env, tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    paid = {**FREE, "mode": "paid_capped", "mechanism": "prepaid", "budgets": {"daily": 1}}
    r, _ = cmd(e, "set_provider_policy", {"provider": "groq", "entry": paid}, cid="pp-p")
    if r.returncode == 0:
        assert settle(e, ["pp-p"])["pp-p"]["state"] == "rejected"
    monkeypatch.delenv("ADCC_ROLE")
    assert pp.load(tmp_path) == {}
    assert gateway.tier_of("set_provider_policy") is None
