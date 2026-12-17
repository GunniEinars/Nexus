"""D174 acceptance (owner, 11-14 Dec): both real silent stalls of 11 Dec are reproduced, and the owner is alerted
within minutes (the default threshold, 10 min), with each blocker and who must act; the alert clears when work moves.
Stall 1 (11:31-12:25): the principal parked on a weekly-reserve limit while reviews waited; nothing told the owner.
Stall 2 (12:39-12:55): a full gate ran, F01 waited on N39's files, F02 on F01, R01 was held; Activity was silent."""
import json
import os
import time

import alerts
import orch

QUIET = 11 * 60          # just past the default 10 minutes


def setup(make_env, tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path / "data"))
    (tmp_path / "data").mkdir(exist_ok=True)
    e = make_env(extra={"event_store": True, "project_id": "p-stall", "scheduler_authority": "sqlite"})
    orch.configure(e.config_file)
    return e


def stuck_alert():
    return [a for a in alerts.active(orch._data_root()) if a["id"].startswith("stuck-")]


def test_stall_1_a_parked_principal_with_waiting_reviews_alerts_the_owner(make_env, tmp_path, monkeypatch):
    e = setup(make_env, tmp_path, monkeypatch)
    orch.park_principal_on_limit({"type": "weekly_reserve", "resets_at": time.time() + 86400 * 3, "utilization": 0.97})
    tasks = {t: {"state": "WORKER_DONE", "depends_on": [], "write_scope": [f"docs/{t}.md"]} for t in ("R01", "R02", "R04")}
    assert orch.stall_check(tasks, orch.config(), now_epoch=time.time() + 60) ["stuck"] is False   # not yet quiet
    assert not stuck_alert()
    res = orch.stall_check(tasks, orch.config(), now_epoch=time.time() + QUIET)
    assert res["stuck"] is True
    [a] = stuck_alert()
    assert "owner must act" in a["message"] and "nothing has moved" in a["message"]
    orch.stall_check(tasks, orch.config(), now_epoch=time.time() + QUIET + 60)              # raised once, not per tick
    assert stuck_alert()[0]["count"] == 1


def test_stall_2_gate_scope_wait_and_hold_alert_once_the_gate_is_gone(make_env, tmp_path, monkeypatch):
    e = setup(make_env, tmp_path, monkeypatch)
    tasks = {
        "N39": {"state": "ACCEPTED", "depends_on": [], "write_scope": ["src/command_center/test_select.py"]},
        "F01": {"state": "READY", "depends_on": [], "write_scope": ["src/command_center/test_select.py"]},
        "F02": {"state": "READY", "depends_on": ["F01"], "write_scope": ["tests/test_x.py"]},
        "R01": {"state": "HOLD", "depends_on": [], "write_scope": [], "history": ["architect -> HOLD BLOCKED: sources not staged"]},
    }
    gate = orch._vdir() / "GATE-aaaaaaaaaaaa.json"
    gate.write_text(json.dumps({"state": "running", "task": "N39", "runner_pid": os.getpid(),
                                "runner_start": orch.proc_start(os.getpid()), "started": orch.now()}), encoding="utf-8")
    res = orch.stall_check(tasks, orch.config(), now_epoch=time.time() + QUIET)
    assert res["stuck"] is False and not stuck_alert()                                    # the gate is acting
    waits = {b["waits_for"] for b in res["blockers"]}
    assert {"gate", "files held by N39", "dependency F01"} <= waits
    gate.write_text(json.dumps({"state": "done", "task": "N39", "exit_code": 0}), encoding="utf-8")
    res = orch.stall_check(tasks, orch.config(), now_epoch=time.time() + QUIET)
    assert res["stuck"] is True
    [a] = stuck_alert()
    assert "canonical must act" in a["message"] or "principal must act" in a["message"]


def test_legitimate_path_running_work_never_alerts_and_movement_clears_the_alert(make_env, tmp_path, monkeypatch):
    """D26: busy is not stuck; and the alert ends when its cause ends."""
    e = setup(make_env, tmp_path, monkeypatch)
    waiting = {"T1": {"state": "READY", "depends_on": [], "write_scope": ["a.py"]}}
    orch.stall_check(waiting, orch.config(), now_epoch=time.time() + QUIET)
    assert stuck_alert()
    busy = {**waiting, "T2": {"state": "RUNNING", "depends_on": [], "write_scope": ["b.py"]}}
    res = orch.stall_check(busy, orch.config(), now_epoch=time.time() + QUIET)
    assert res["stuck"] is False and not stuck_alert()


def test_the_threshold_is_the_owners_setting(make_env, tmp_path, monkeypatch):
    e = setup(make_env, tmp_path, monkeypatch)
    cfg = {**orch.config(), "stall_alert_minutes": 30}
    waiting = {"T1": {"state": "READY", "depends_on": [], "write_scope": ["a.py"]}}
    assert orch.stall_check(waiting, cfg, now_epoch=time.time() + QUIET)["stuck"] is False
    assert orch.stall_check(waiting, cfg, now_epoch=time.time() + 31 * 60)["stuck"] is True


def test_hold_reasons_read_in_plain_words():
    """D196: the 16 Dec proof showed a raw history line ("<time> architect -> HOLD ...") as the app's headline."""
    import stall_watch
    assert stall_watch.clean_hold_reason("2026-12-16T01:19:43+00:00 architect -> HOLD waiting for sources") == \
        "waiting for sources"
    assert stall_watch.clean_hold_reason("2026-12-04T13:42:20+00:00 added") == "on hold"
    assert stall_watch.clean_hold_reason("waiting for the owner's answer") == "waiting for the owner's answer"


def test_a_quiet_project_is_stuck_although_the_supervisor_rewrites_its_task_file(make_env, tmp_path, monkeypatch):
    """D197 (16 Dec backwards proof in the installed app): the supervisor saves tasks.json every tick; counting its
    timestamp as progress kept the stuck alert from ever firing. Real file times, no simulated clock."""
    import os
    import time
    import alerts
    from test_principal_resume import env
    e = env(make_env, tmp_path, monkeypatch)
    old = time.time() - 15 * 60
    for p in (e.state / "events", orch._vdir(), e.state / "arch-logs", e.state / "dcc.sqlite3",
              e.state / "dcc.sqlite3-wal"):
        if p.exists():
            os.utime(p, (old, old))
    # D202: a held task alone is no longer stuck; movable waiting work is
    tasks = {"T1": {"state": "READY", "depends_on": [], "write_scope": ["a.py"]}}
    (e.state / "tasks.json").write_text(json.dumps(tasks), encoding="utf-8")       # rewritten "this tick"
    res = orch.stall_check(tasks, orch.config())
    assert res["stuck"] is True
    assert any(a["id"].startswith("stuck-") or "Stuck" in (a.get("message") or "") for a in alerts.active(orch._data_root()))
