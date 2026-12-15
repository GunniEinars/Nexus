"""D184 (plan item 5): every alert NEXUS raises carries its severity and, when it belongs to one project, that project;
the owner dismisses an information alert with an owner-only command, and any other severity is refused (it clears
when its cause is gone)."""
import time

import alerts
import orch
from test_authority_commands import cmd
from test_goals import SQLITE, settle
from test_principal_resume import env, limit_alerts, result


def test_a_principal_park_is_a_warning_for_its_project(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    orch.park_principal_on_limit({"type": "weekly_reserve", "resets_at": time.time() + 3600, "utilization": 0.95})
    [a] = limit_alerts(e)
    assert a["severity"] == "warning" and a["project"] == orch.project_id()


def test_the_owner_dismisses_an_info_alert_and_cannot_dismiss_an_action_alert(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    root = orch._data_root()
    alerts.raise_alert(root, "note-x", "Something worth knowing\nDetails.", severity="info")
    alerts.raise_alert(root, "stuck-x", "Stuck\nWork is waiting.", severity="action")
    cmd(e, "dismiss_alert", {"id": "note-x"}, cid="c-dis")
    res = settle(e, ["c-dis"])["c-dis"]
    assert res["state"] == "succeeded" and result(res)["dismissed"] is True          # D26: the legitimate path
    cmd(e, "dismiss_alert", {"id": "stuck-x"}, cid="c-dis-2")
    res = settle(e, ["c-dis-2"])["c-dis-2"]
    assert res["state"] == "rejected" and "information alert" in result(res)["error"]
    assert [a["id"] for a in alerts.active(root)] == ["stuck-x"]


def test_dismissing_an_alert_is_the_owners_alone(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    r, _ = cmd(e, "dismiss_alert", {"id": "note-x"})
    assert r.returncode != 0 and "owner decision" in (r.stdout + r.stderr)
