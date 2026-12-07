"""D106 (ACT100, SETUI): the owner sets the principal's activation allowance from the app's command path: a permanent
default, a temporary limit that expires with its date, and a pause; validated, persisted without a restart, audited
as an owner command; a principal or worker cannot change it."""
import json
from datetime import datetime, timedelta

import allowance
import orch
from test_authority_commands import SQLITE, cmd


def settle(e, ids):
    e.drive(lambda: all((orch.event_store().get_command(i) or {}).get("state") in ("succeeded", "rejected", "failed")
                        for i in ids))
    return {i: orch.event_store().get_command(i) for i in ids}


def test_temporary_allowance_applies_today_only_and_never_carries_over():
    cfg = {"architect_max_activations_per_day": 40,
           "principal_allowance_today": {"date": "2026-12-07", "limit": 100}}
    today = datetime(2026, 12, 7, 23, 59)
    assert allowance.effective(cfg, today)["limit"] == 100 and allowance.effective(cfg, today)["temporary"]
    tomorrow = today + timedelta(minutes=2)
    assert allowance.effective(cfg, tomorrow) == {"date": "2026-12-08", "limit": 40, "default": 40,
                                                  "temporary": False, "reason": ""}


def test_owner_command_sets_today_daily_and_pause_without_restart_and_is_audited(make_env):
    e = make_env(extra=SQLITE)
    _, out = cmd(e, "set_activation_allowance", {"today": 100, "reason": "ACT100"}, cid="al-1")
    res = settle(e, ["al-1"])["al-1"]
    assert res["state"] == "succeeded"
    cfg = orch.config()                                          # re-read from <state>/config.json, no restart
    assert orch.activation_allowance(cfg)["limit"] == 100
    assert cfg["principal_allowance_today"]["date"] == datetime.now().strftime("%Y-%m-%d")
    _, _ = cmd(e, "set_activation_allowance", {"daily": 30, "paused": True}, cid="al-2")
    settle(e, ["al-2"])
    cfg = orch.config()
    assert cfg["architect_max_activations_per_day"] == 30 and cfg["principal_paused"] is True
    assert orch.activation_allowance(cfg)["limit"] == 100       # today's temporary limit still wins today
    assert len(e.events("activation_allowance_changed")) == 2


def test_invalid_values_are_rejected_before_anything_changes(make_env):
    e = make_env(extra=SQLITE)
    for args in ({}, {"today": 0}, {"daily": 501}, {"today": True}):
        r, _ = cmd(e, "set_activation_allowance", args)
        assert r.returncode != 0
    assert "principal_allowance_today" not in orch.config()


def test_a_paused_principal_is_not_activated(make_env, monkeypatch):
    e = make_env(extra=SQLITE, runtime={"auto_architect": True})
    spawned = []
    monkeypatch.setattr(orch, "spawn_detached", lambda *a, **k: spawned.append(a))
    data = json.loads(orch.CONFIG.read_text(encoding="utf-8")) if orch.CONFIG.exists() else {}
    data["principal_paused"] = True
    orch.CONFIG.write_text(json.dumps(data), encoding="utf-8")
    orch.emit("worker_failed", "P1")
    orch.maybe_activate_architect(orch.config())
    assert spawned == []


def test_report_shows_allowance_consumption_reset_and_reasons(tmp_path):
    state = tmp_path / "state"
    (state / "events").mkdir(parents=True)
    (state / "events" / "e1.json").write_text(json.dumps({"id": "e1", "kind": "worker_done"}))
    now = datetime(2026, 12, 7, 8, 0)
    (state / "architect-activations.json").write_text(json.dumps(
        [{"time": "2026-12-06T10:00:00", "events": []}, {"time": "2026-12-07T07:00:00", "events": ["e1"]}]))
    (state / "PRINCIPAL_BREAKER").write_text("{}")
    r = allowance.report(state, {"architect_max_activations_per_day": 40}, now_local=now)
    assert r["consumed"] == 1 and r["remaining"] == 39 and r["breaker_open"] and not r["paused"]
    assert r["history"][-1]["reasons"] == ["worker_done"] and r["reset"] == "local midnight"


def test_a_principal_cannot_change_its_own_allowance(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    r, out = cmd(e, "set_activation_allowance", {"today": 500}, cid="al-p")
    if r.returncode == 0:                                    # accepted into the inbox, then refused on execution
        assert settle(e, ["al-p"])["al-p"]["state"] == "rejected"
    monkeypatch.delenv("ADCC_ROLE")
    assert "principal_allowance_today" not in orch.config()
