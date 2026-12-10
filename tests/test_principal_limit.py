"""D159 (R15, CP15): reaching a Claude usage limit is a normal state in a long run. The principal parks with the
reset time and an owner alert, is not woken (pending work stays, nothing loops), and resumes by itself after the
reset. Stub principal only."""
import json
import time

import orch


def _activations(e):
    f = e.state / "architect-activations.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def test_a_limit_parks_the_principal_and_it_resumes_after_the_reset(make_env, tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    monkeypatch.setenv("ADCC_STUB_ARCH_LIMIT_ONCE", str(tmp_path / "limited.flag"))
    e = make_env(runtime={"auto_architect": True, "principal_limit_jitter_s": 0})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    orch.emit("supervisor_error", "ARCHITECT", error="limit test trigger 1")
    e.drive(lambda: (e.state / "PRINCIPAL_LIMIT").exists(), timeout=60)
    lim = json.loads((e.state / "PRINCIPAL_LIMIT").read_text(encoding="utf-8"))
    assert lim["type"] == "five_hour" and lim["resets_at"] > time.time() - 5
    import alerts
    assert any(a["id"].startswith("claude-limit-") for a in alerts.active(root))
    n = len(_activations(e))
    orch.emit("supervisor_error", "ARCHITECT", error="limit test trigger 2")  # more work arrives while parked
    if time.time() < lim["resets_at"]:
        orch.tick(orch.config())
        assert len(_activations(e)) == n                             # not woken before the reset: no loop
    e.drive(lambda: len(_activations(e)) > n, timeout=60)           # resumes by itself after the reset
    assert not (e.state / "PRINCIPAL_LIMIT").exists()
    assert not any(a["id"].startswith("claude-limit-") for a in alerts.active(root))
    assert e.events("principal_limit_resumed")
    e.wait_runners_gone()


def test_a_normal_run_does_not_park(make_env):
    e = make_env(runtime={"auto_architect": True})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    orch.emit("supervisor_error", "ARCHITECT", error="limit test trigger 1")
    e.drive(lambda: bool(e.events("architect_run_ended")), timeout=60)
    assert not (e.state / "PRINCIPAL_LIMIT").exists()
    e.wait_runners_gone()


def test_the_limit_signal_is_read_from_claude_codes_own_events(tmp_path):
    log = tmp_path / "a.jsonl"
    log.write_text(json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed_warning"}}) + "\n" +
                   json.dumps({"type": "result", "subtype": "success"}) + "\n", encoding="utf-8")
    assert orch.principal_limit_from_log(log) is None                # a warning is not a limit
    log.write_text(json.dumps({"type": "result", "subtype": "success", "is_error": True,
                               "result": "Claude usage limit reached"}) + "\n", encoding="utf-8")
    assert orch.principal_limit_from_log(log) == {"type": "unknown", "resets_at": None}
    log.write_text(json.dumps({"type": "rate_limit_event", "status": "rejected", "rateLimitType": "seven_day",
                               "resetsAt": 1796900000000}) + "\n", encoding="utf-8")
    assert orch.principal_limit_from_log(log) == {"type": "seven_day", "resets_at": 1796900000.0}


def test_a_parked_principal_is_not_woken_before_the_reset(make_env):
    e = make_env(runtime={"auto_architect": True})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    (e.state / "PRINCIPAL_LIMIT").write_text(json.dumps({"type": "five_hour", "resets_at": time.time() + 3600,
                                                         "since_epoch": time.time()}), encoding="utf-8")
    orch.emit("supervisor_error", "ARCHITECT", error="work while parked")
    for _ in range(5):
        orch.tick(orch.config())
    assert _activations(e) == [] and (e.state / "PRINCIPAL_LIMIT").exists()
    assert any(x["kind"] == "supervisor_error" for x in orch.pending_events())   # the work is kept, not dropped


def test_the_weekly_reserve_parks_before_the_shared_weekly_cap_is_exhausted(tmp_path):
    """Shape seen live on 2026-12-09 (Claude Code stream-json, rate_limit_event.rate_limit_info.unifiedWindows)."""
    ev = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed_warning", "rateLimitType": "seven_day",
          "resetsAt": 1797238800, "unifiedWindows": {"five_hour": {"utilization": 0.06, "status": "allowed"},
          "seven_day": {"utilization": 0.91, "resetsAt": 1797238800, "status": "allowed_warning"}}}}
    log = tmp_path / "a.jsonl"
    log.write_text(json.dumps(ev) + "\n", encoding="utf-8")
    assert orch.principal_limit_from_log(log, 0.9) == {"type": "weekly_reserve", "resets_at": 1797238800.0,
                                                       "utilization": 0.91}
    assert orch.principal_limit_from_log(log, 0.95) is None              # below the reserve: keep working
    assert orch.principal_limit_from_log(log) is None                    # no reserve configured


def test_the_weekly_reserve_is_an_owner_setting_with_a_90_percent_default():
    import runtime_settings as rs
    eff = {x["key"]: x for x in rs.effective({})["settings"]}
    assert eff["principal_weekly_reserve"]["default"] == 0.9 and eff["principal_weekly_reserve"]["group"] == "autonomy"
    assert rs._check("principal_weekly_reserve", 0.95, rs.REGISTRY["principal_weekly_reserve"]) is None
    assert rs._check("principal_weekly_reserve", 0.2, rs.REGISTRY["principal_weekly_reserve"])  # below 50 %: refused
