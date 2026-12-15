"""D189 (R11, process-aware stall detection): a running worker that is silent and idle past `worker_stall_minutes` is
reported stalled (an action alert, a `worker_stalled` trigger for the principal, a blocker in the status); a silent
worker whose processes are busy is not (a long test run), and nothing is cancelled automatically."""
import os
import time

import alerts
import orch
from test_principal_resume import env


def running(pid=None):
    t = {"state": "RUNNING", "depends_on": [], "write_scope": ["a.py"], "started_epoch": time.time()}
    if pid:
        t.update(runner_pid=pid, runner_start=orch.proc_start(pid))
    return t


def stall_alerts():
    return [a for a in alerts.active(orch._data_root()) if a["id"].startswith("worker-stalled-")]


def test_a_silent_idle_worker_is_reported_and_the_principal_is_woken(make_env, tmp_path, monkeypatch):
    e = env(make_env, tmp_path, monkeypatch)
    tasks = {"W1": running()}
    res = orch.stall_check(tasks, orch.config(), now_epoch=time.time() + 45 * 60)
    [b] = [b for b in res["blockers"] if b["waits_for"] == "worker stalled"]
    assert b["task"] == "W1" and "cancel and retry is recommended" in b["detail"]
    [a] = stall_alerts()
    assert a["severity"] == "action" and "Worker stalled: W1" in a["message"]
    assert any(ev["kind"] == "worker_stalled" for ev in orch.pending_events())
    assert tasks["W1"]["state"] == "RUNNING"                                    # never cancelled here
    orch.stall_check({}, orch.config(), now_epoch=time.time())                 # nothing stalled any more
    assert not stall_alerts()


def test_a_silent_but_busy_worker_is_not_stalled(make_env, tmp_path, monkeypatch):
    """D26: a worker in a long tool call writes nothing for minutes while its processes burn CPU."""
    env(make_env, tmp_path, monkeypatch)
    import proc_activity
    monkeypatch.setattr(proc_activity, "busy", lambda pid, window_s=5.0, min_cpu_s=0.2: {"busy": True, "cpu_s": 3.0})
    tasks = {"W1": running(os.getpid())}
    res = orch.stall_check(tasks, orch.config(), now_epoch=time.time() + 45 * 60)
    assert not [b for b in res["blockers"] if b["waits_for"] == "worker stalled"] and not stall_alerts()


def test_a_recently_started_worker_is_not_stalled(make_env, tmp_path, monkeypatch):
    env(make_env, tmp_path, monkeypatch)
    res = orch.stall_check({"W1": running()}, orch.config(), now_epoch=time.time() + 5 * 60)
    assert not [b for b in res["blockers"] if b["waits_for"] == "worker stalled"]
