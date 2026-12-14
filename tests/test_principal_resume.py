"""D173 (no silent stalls, plan item 1): a principal park always ends with its alert cleared, by any route; the owner's
Resume is a command (never a hand edit of supervisor state); raising the weekly reserve re-checks an existing reserve
park (11 Dec 11:31-12:25: the reserve was raised to 99 % and the park recorded under 90 % stayed)."""
import json
import time

import alerts
import orch
from test_authority_commands import cmd
from test_goals import SQLITE, settle


def result(rec):
    r = rec.get("result")
    return json.loads(r) if isinstance(r, str) else (r or {})


def env(make_env, tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path / "data"))
    (tmp_path / "data").mkdir(exist_ok=True)
    e = make_env(extra=SQLITE)
    orch.configure(e.config_file)
    return e


def park(e, utilization=0.97):
    rec = {"type": "weekly_reserve", "resets_at": time.time() + 3 * 86400, "utilization": utilization}
    orch.park_principal_on_limit(rec)
    assert (e.state / "PRINCIPAL_LIMIT").exists()


def limit_alerts(e):
    return [a for a in alerts.active(orch._data_root()) if a["id"].startswith("claude-limit-")]


def test_raising_the_reserve_above_the_recorded_usage_lifts_the_park_and_clears_its_alert(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    park(e, 0.97)
    assert limit_alerts(e)
    r, out = cmd(e, "set_runtime_settings", {"settings": {"principal_weekly_reserve": 0.99}}, cid="c-raise")
    assert r.returncode == 0
    res = settle(e, ["c-raise"])["c-raise"]
    assert res["state"] == "succeeded" and result(res)["park_lifted"] is True
    assert not (e.state / "PRINCIPAL_LIMIT").exists()
    assert not limit_alerts(e)


def test_a_reserve_still_below_the_usage_keeps_the_park(make_env, tmp_path, monkeypatch):
    """Legitimate path of the guard (D26): the reserve still protects the owner's allowance."""
    e = env(make_env, tmp_path, monkeypatch)
    park(e, 0.97)
    r, _ = cmd(e, "set_runtime_settings", {"settings": {"principal_weekly_reserve": 0.95}}, cid="c-low")
    res = settle(e, ["c-low"])["c-low"]
    assert res["state"] == "succeeded" and result(res)["park_lifted"] is False
    assert (e.state / "PRINCIPAL_LIMIT").exists() and limit_alerts(e)


def test_the_owner_resume_command_lifts_any_park_and_clears_the_alert(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    park(e, 0.97)
    r, _ = cmd(e, "resume_principal", {"reason": "owner resume from the app"}, cid="c-resume")
    res = settle(e, ["c-resume"])["c-resume"]
    assert res["state"] == "succeeded" and result(res)["resumed"] is True
    assert not (e.state / "PRINCIPAL_LIMIT").exists() and not limit_alerts(e)
    r, _ = cmd(e, "resume_principal", {}, cid="c-resume-2")                 # nothing parked: a calm no-op
    assert result(settle(e, ["c-resume-2"])["c-resume-2"])["resumed"] is False


def test_resume_is_the_owners_alone(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    r, _ = cmd(e, "resume_principal", {})
    assert r.returncode != 0 and "owner decision" in (r.stdout + r.stderr)


def test_the_reset_route_also_clears_the_alert(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    park(e, 0.97)
    lifted = orch.lift_principal_limit("reset time passed", "supervisor")
    assert lifted and lifted["type"] == "weekly_reserve" and not limit_alerts(e)


def test_the_park_alert_reads_at_a_glance_in_its_first_line(make_env, tmp_path, monkeypatch):
    """D179: the first line says what is stopped and until when (the banner headline and the toast title)."""
    e = env(make_env, tmp_path, monkeypatch)
    park(e, 0.97)
    [a] = limit_alerts(e)
    head, _, details = a["message"].partition("\n")
    assert "Principal parked until" in head and "weekly limit" in head and len(head) <= 80
    assert "resumes by itself" in details


def test_a_deliberate_test_park_says_TEST_in_its_headline(make_env, tmp_path, monkeypatch):
    """D181: a test park must not look like a real limit (14 Dec demo confused the owner)."""
    e = env(make_env, tmp_path, monkeypatch)
    orch.park_principal_on_limit({"type": "weekly_reserve", "resets_at": time.time() + 3600, "utilization": 0.1,
                                  "test": True})
    [a] = limit_alerts(e)
    assert a["message"].split("\n")[0].split(": ", 1)[1].startswith("TEST: Principal parked until")
