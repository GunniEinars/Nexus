"""D202 (owner report 17 Dec): a paused, finished AndroidControl sent 65 "Stuck" desktop notifications overnight, one
every ~10 minutes. The check's own `stall_detected` event counted as progress, so the next tick cleared the alert and
ten quiet minutes later raised it again; a paused project and a project with only a parked task counted as stuck.
Real file times, a real supervisor state (events, event store), no simulated progress."""
import json
import os
import time

import alerts
import orch
import stall_watch
from test_principal_resume import env

READY = {"T1": {"state": "READY", "depends_on": [], "write_scope": ["a.py"]}}
PARKED = {"Q-AC": {"state": "HOLD", "depends_on": [], "write_scope": [],
                   "history": ["2026-12-08T20:45:54+00:00 architect -> HOLD H1.2 qualification only: parked, never merged"]},
          "M1": {"state": "MERGED", "depends_on": [], "write_scope": []}}


def quiet(e, minutes=15):
    """Every progress mark last moved `minutes` ago (real file times)."""
    old = time.time() - minutes * 60
    for p in [e.state / "events", orch._vdir(), e.state / "arch-logs", e.state / "dcc.sqlite3",
              e.state / "dcc.sqlite3-wal", *(e.state / "events").glob("*.json")]:
        if p.exists():
            os.utime(p, (old, old))


def stuck():
    return [a for a in alerts.active(orch._data_root()) if a["id"].startswith("stuck-")]


def test_an_episode_alerts_once_although_the_check_writes_its_own_event(make_env, tmp_path, monkeypatch):
    """The 16-17 Dec flapping: raised, cleared one tick later by its own event, raised again 10 minutes later."""
    e = env(make_env, tmp_path, monkeypatch)
    quiet(e)
    assert orch.stall_check(READY, orch.config())["stuck"] is True
    [a] = stuck()
    assert a["count"] == 1 and list((e.state / "events").glob("*-SUPERVISOR-stall_detected-*.json"))
    for _ in range(3):                                         # the next ticks: the own event is not progress
        assert orch.stall_check(READY, orch.config())["stuck"] is True
    [a] = stuck()
    assert a["count"] == 1                                     # one notification for the episode
    assert not list((e.state / "events").glob("*-stall_cleared-*.json"))


def test_real_progress_ends_the_episode_and_a_new_quiet_spell_is_a_new_one(make_env, tmp_path, monkeypatch):
    """D26 legitimate path: movement still clears the alert, and a later stall still alerts."""
    e = env(make_env, tmp_path, monkeypatch)
    quiet(e)
    orch.stall_check(READY, orch.config())
    assert stuck()
    orch.emit("dispatched", "T1")                              # real work moved
    assert orch.stall_check(READY, orch.config())["stuck"] is False
    assert not stuck()
    quiet(e)
    assert orch.stall_check(READY, orch.config())["stuck"] is True
    assert stuck()[0]["count"] == 1                            # a new episode, a new notification


def test_a_long_episode_re_alerts_only_after_the_interval(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    quiet(e)
    t0 = time.time()
    orch.stall_check(READY, orch.config(), now_epoch=t0)
    orch.stall_check(READY, orch.config(), now_epoch=t0 + 60 * 60)          # an hour on: no new notification
    assert stuck()[0]["count"] == 1
    orch.stall_check(READY, orch.config(), now_epoch=t0 + 240 * 60)         # the default re-alert interval
    [a] = stuck()
    assert a["count"] == 2 and "Still stuck" in a["message"]
    orch.stall_check(READY, orch.config(), now_epoch=t0 + 241 * 60)
    assert stuck()[0]["count"] == 2
    cfg = {**orch.config(), "stall_realert_minutes": 30}                     # the owner's setting
    orch.stall_check(READY, cfg, now_epoch=t0 + 271 * 60)
    assert stuck()[0]["count"] == 3


def test_a_paused_project_is_never_stuck_and_its_alert_ends(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    quiet(e)
    orch.stall_check(READY, orch.config())
    assert stuck()
    (e.state / "PAUSE").write_text(orch.now(), encoding="utf-8")            # Autopilot ended / owner paused
    res = orch.stall_check(READY, orch.config())
    assert res["stuck"] is False and not stuck()
    assert res["summary"].startswith("Paused") and res["blockers"]          # still reported, never alerted
    quiet(e)
    for _ in range(3):
        assert orch.stall_check(READY, orch.config())["stuck"] is False
    assert not stuck()
    (e.state / "PAUSE").unlink()                                            # D26: resumed and still quiet: alerts
    assert orch.stall_check(READY, orch.config())["stuck"] is True and stuck()


def test_the_global_pause_and_a_paused_principal_are_not_stuck(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    quiet(e)
    (orch._data_root() / "autonomy-paused.json").write_text(json.dumps({"reason": "owner"}), encoding="utf-8")
    assert orch.stall_check(READY, orch.config())["stuck"] is False and not stuck()
    (orch._data_root() / "autonomy-paused.json").unlink()
    assert orch.stall_check(READY, {**orch.config(), "principal_paused": True})["stuck"] is False and not stuck()
    assert orch.stall_check(READY, orch.config())["stuck"] is True


def test_a_finished_project_with_a_parked_task_is_not_stuck(make_env, tmp_path, monkeypatch):
    """AndroidControl on 17 Dec: four tasks merged, Q-AC parked on hold since 8 Dec."""
    e = env(make_env, tmp_path, monkeypatch)
    quiet(e)
    res = orch.stall_check(PARKED, orch.config())
    assert res["stuck"] is False and not stuck()
    assert any(b["waits_for"] == "hold" for b in res["blockers"])           # the hold is still shown
    res = orch.stall_check({**PARKED, **READY}, orch.config())              # D26: movable work beside it alerts
    assert res["stuck"] is True and stuck()


def test_the_app_shows_a_paused_project_as_parked_not_stuck():
    import honest_status
    stall = stall_watch.blockers(READY, 10_000.0, running_workers=[], gate=None, principal={"active": False},
                                 limit=None, last_progress_epoch=0.0, paused=True)
    out = honest_status.status(10_000.0, principal={"active": False}, workers=[], gate=None, limit=None,
                               paused={"by": "project", "reason": "this project is paused"}, stall=stall)
    assert stall["stuck"] is False and out["state"] == "parked"


def test_alert_step_and_event_kind():
    step = stall_watch.alert_step
    assert step(True, False, None, 100.0, 600) == "raise"
    assert step(True, True, 100.0, 200.0, 600) == "keep"
    assert step(True, True, 100.0, 700.0, 600) == "realert"
    assert step(True, True, None, 700.0, 600) == "keep"
    assert step(False, True, 100.0, 200.0, 600) == "clear"
    assert step(False, False, None, 200.0, 600) == "keep"
    assert stall_watch.event_kind("20261217T090331-SUPERVISOR-stall_detected-207.json") == "stall_detected"
    assert stall_watch.event_kind("20261208T194500-Q-AC-dispatched-a1.json") == "dispatched"
    assert stall_watch.event_kind("odd.json") == ""
