"""D190: the owner turns on "While I'm working" for N hours (one worker, the principal stops at 70% weekly; both
revert by themselves) and "away" restores at once; the owner's problem reports are kept for the principal; both
commands are the owner's alone."""
import json
from datetime import datetime, timedelta, timezone

import orch
from test_authority_commands import cmd
from test_goals import SQLITE, settle
from test_principal_resume import env, result


def stored(e):
    return json.loads((e.state / "config.json").read_text(encoding="utf-8"))


def test_working_applies_for_its_hours_and_reverts_by_itself(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    cmd(e, "set_runtime_settings", {"settings": {"max_workers": 3, "principal_weekly_reserve": 0.9}}, cid="c-0")
    settle(e, ["c-0"])
    cmd(e, "set_work_profile", {"profile": "working", "hours": 2}, cid="c-w")
    res = settle(e, ["c-w"])["c-w"]
    assert res["state"] == "succeeded" and "1 worker" in result(res)["describe"]
    assert stored(e)["max_workers"] == 1 and stored(e)["principal_weekly_reserve"] == 0.7
    assert orch.work_profile_view(e.state)["profile"] == "working"
    orch.revert_expired_settings(datetime.now(timezone.utc) + timedelta(hours=2, seconds=5))
    assert stored(e)["max_workers"] == 3 and stored(e)["principal_weekly_reserve"] == 0.9


def test_away_restores_at_once(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    cmd(e, "set_runtime_settings", {"settings": {"max_workers": 2}}, cid="c-0")
    settle(e, ["c-0"])
    cmd(e, "set_work_profile", {"profile": "working", "hours": 4}, cid="c-w")
    settle(e, ["c-w"])
    cmd(e, "set_work_profile", {"profile": "away"}, cid="c-a")
    res = settle(e, ["c-a"])["c-a"]
    assert res["state"] == "succeeded" and stored(e)["max_workers"] == 2
    assert stored(e)["principal_weekly_reserve"] == 0.9                      # back to the value it had
    assert orch.work_profile_view(e.state) is None


def test_a_problem_report_is_kept_for_the_principal(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    cmd(e, "report_problem", {"text": "The Resume button took a while to appear."}, cid="c-p")
    res = settle(e, ["c-p"])["c-p"]
    assert res["state"] == "succeeded"
    rows = [json.loads(l) for l in (tmp_path / "data" / "friction" / "problems.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["text"].startswith("The Resume button") and rows[-1]["id"] == result(res)["report_id"]


def test_profile_and_problem_commands_are_the_owners_alone(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    for kind, args in (("set_work_profile", {"profile": "working"}), ("report_problem", {"text": "x"})):
        r, _ = cmd(e, kind, args)
        assert r.returncode != 0 and "owner decision" in (r.stdout + r.stderr)
