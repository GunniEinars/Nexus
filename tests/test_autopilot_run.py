"""D188 (plan item 6, Run until): an Autopilot run is one owner mission plus a recorded run limit. A timed run is
ended by the supervisor when its time is up (new work stops, the principal is woken to write the Handback report, the
owner gets an information alert); "I'm back" ends a run at once; both commands are the owner's alone."""
import json
import time

import alerts
import orch
from test_authority_commands import cmd
from test_goals import SQLITE, settle
from test_principal_resume import env, result


def run(e):
    return json.loads((e.state / "AUTOPILOT.json").read_text(encoding="utf-8"))


def test_a_timed_run_starts_with_one_mission_and_ends_when_the_time_is_up(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    cmd(e, "autopilot_start", {"mission": "Finish the console", "run_until": "hours", "hours": 2}, cid="c-ap")
    res = settle(e, ["c-ap"])["c-ap"]
    assert res["state"] == "succeeded"
    rec = run(e)
    assert rec["active"] and rec["kind"] == "hours" and rec["until_epoch"] > time.time() + 7000
    mission = next((e.state / "missions").glob("*"))
    text = mission.read_text(encoding="utf-8")
    assert text.startswith("Finish the console") and "Run until: 2 hours, until" in text
    assert orch.autopilot_check(time.time()) is None and not (e.state / "PAUSE").exists()     # still running
    ended = orch.autopilot_check(rec["until_epoch"] + 1)
    assert ended and ended["end_reason"] == "the time limit was reached" and not run(e)["active"]
    assert (e.state / "PAUSE").exists()                                                       # no new work
    assert any(ev["kind"] == "autopilot_ended" for ev in orch.pending_events())               # wakes the principal
    [a] = [a for a in alerts.active(orch._data_root()) if a["id"].startswith("autopilot-")]
    assert a["severity"] == "info" and "Autopilot finished" in a["message"]


def test_an_until_back_run_is_not_ended_by_time_and_ends_on_im_back(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    cmd(e, "autopilot_start", {"mission": "Overnight work", "run_until": "back"}, cid="c-b")
    settle(e, ["c-b"])
    assert orch.autopilot_check(time.time() + 48 * 3600) is None and run(e)["active"]          # D26: keeps running
    cmd(e, "autopilot_end", {}, cid="c-end")
    res = settle(e, ["c-end"])["c-end"]
    assert res["state"] == "succeeded" and result(res)["ended"] is True and not run(e)["active"]
    cmd(e, "autopilot_end", {}, cid="c-end-2")                                                # nothing active: no-op
    assert result(settle(e, ["c-end-2"])["c-end-2"])["ended"] is False


def test_a_timed_run_needs_its_hours(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    r, _ = cmd(e, "autopilot_start", {"mission": "x", "run_until": "hours"})
    assert r.returncode != 0 and "hours must be 1..24" in (r.stdout + r.stderr)
    r, _ = cmd(e, "autopilot_start", {"mission": "x", "run_until": "forever"})
    assert r.returncode != 0 and "run_until must be" in (r.stdout + r.stderr)


def test_autopilot_is_the_owners_alone(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    for kind, args in (("autopilot_start", {"mission": "x", "run_until": "back"}), ("autopilot_end", {})):
        r, _ = cmd(e, kind, args)
        assert r.returncode != 0 and "owner decision" in (r.stdout + r.stderr)


def test_a_budget_run_ends_when_its_principal_wake_ups_are_used(make_env, tmp_path, monkeypatch):
    """D191: "the budget is spent" ends by mechanism (autopilot_budget, fail closed)."""
    e = env(make_env, tmp_path, monkeypatch)
    cmd(e, "autopilot_start", {"mission": "Budgeted work", "run_until": "budget", "max_activations": 2}, cid="c-bud")
    assert settle(e, ["c-bud"])["c-bud"]["state"] == "succeeded"
    assert orch.autopilot_check(time.time()) is None and run(e)["active"]                     # nothing used yet
    from datetime import datetime
    stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    (e.state / "architect-activations.json").write_text(json.dumps([{"time": stamp, "events": []}] * 2),
                                                        encoding="utf-8")
    ended = orch.autopilot_check(time.time() + 1)
    assert ended and "2 principal activations are used" in ended["end_reason"] and (e.state / "PAUSE").exists()


def test_a_budget_run_needs_a_bounded_limit(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    for args, why in (({}, "needs budget_cents"), ({"budget_cents": 5000}, "budget_cents must be"),
                      ({"max_activations": 0}, "max_activations must be")):
        r, _ = cmd(e, "autopilot_start", {"mission": "x", "run_until": "budget", **args})
        assert r.returncode != 0 and why in (r.stdout + r.stderr)
