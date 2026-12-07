"""D117 (SETUI, permanent): every registered runtime setting is changed by one owner command from the app's command
path, validated against a typed registry, applied on the next tick without a restart, audited with the previous
values, refused for principals and workers, and described with its effective value by the API."""
import json

import api
import orch
import runtime_settings as rs
from test_allowance import settle
from test_authority_commands import SQLITE, cmd


def test_owner_changes_recovery_and_autonomy_settings_without_restart_and_is_audited(make_env):
    e = make_env(extra=SQLITE)
    before = orch.config().get("max_auto_retries")
    _, out = cmd(e, "set_runtime_settings", {"settings": {"max_auto_retries": 5, "goal_continuation": True,
                                                          "retry_backoff_seconds": [60, 300]},
                                             "reason": "flaky network today"}, cid="rs-1")
    res = settle(e, ["rs-1"])["rs-1"]
    assert res["state"] == "succeeded"
    result = res["result"] if isinstance(res["result"], dict) else json.loads(res["result_json"])
    assert result["before"]["max_auto_retries"] == before and result["after"]["max_auto_retries"] == 5
    cfg = orch.config()                                            # re-read from <state>/config.json
    assert cfg["max_auto_retries"] == 5 and cfg["goal_continuation"] is True and cfg["retry_backoff_seconds"] == [60, 300]
    assert len(e.events("runtime_settings_changed")) == 1


def test_invalid_or_unregistered_settings_are_refused_before_anything_changes(make_env):
    e = make_env(extra=SQLITE)
    for settings in ({}, {"max_auto_retries": 11}, {"max_auto_retries": True}, {"security_profile": "mode0"},
                     {"allowed_worker_providers": ["openrouter"]}, {"network_probe_hosts": {"x": "not a host"}},
                     {"retry_backoff_seconds": []}, {"auto_architect": "yes"}):
        r, _ = cmd(e, "set_runtime_settings", {"settings": settings})
        assert r.returncode != 0, settings
    assert orch.config().get("max_auto_retries") != 11


def test_a_principal_cannot_change_runtime_settings(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    r, _ = cmd(e, "set_runtime_settings", {"settings": {"max_auto_retries": 9}}, cid="rs-p")
    if r.returncode == 0:
        assert settle(e, ["rs-p"])["rs-p"]["state"] == "rejected"
    monkeypatch.delenv("ADCC_ROLE")
    assert orch.config().get("max_auto_retries") != 9


def test_registry_excludes_owner_authority_keys_and_the_api_reports_effective_values(tmp_path):
    assert not set(rs.REGISTRY) & set(orch.OWNER_AUTHORITY_KEYS)
    pdir = tmp_path / "projects" / "p1"
    (pdir / "state").mkdir(parents=True)
    (pdir / "command_center.json").write_text(json.dumps({"runtime": {"max_auto_retries": 2}}), encoding="utf-8")
    (pdir / "state" / "config.json").write_text(json.dumps({"stall_seconds": 900}), encoding="utf-8")
    out = api.Backend(tmp_path).settings("p1")
    by = {s["key"]: s for s in out["settings"]}
    assert by["max_auto_retries"]["value"] == 2 and by["stall_seconds"]["value"] == 900
    assert by["fast_fail_seconds"]["value"] == by["fast_fail_seconds"]["default"]
    assert api.Backend(tmp_path).settings("../x") is None
