"""A08 crash-injection suite: the supervisor runs as a real separate process and is killed abruptly (TerminateProcess,
no cleanup) at varied points while workers run and an owner command is pending; it is restarted each time.
Invariants after recovery:
- every task finishes exactly once (WORKER_DONE) and is dispatched no more than its attempts allow;
- the owner command is executed exactly once;
- no runner is left behind; a stale supervisor.pid never blocks the restart (and a live one does).
Stub workers only (no provider)."""
import json
import os
import subprocess
import sys
import time

import pytest

import orch
from conftest import SRC
from test_authority_commands import SQLITE, cmd, store_of

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows process semantics")


def start_supervisor(e):
    env = dict(os.environ, ADCC_CONFIG=str(e.config_file))
    for k in ("ADCC_TASK_ID", "ADCC_ROLE"):
        env.pop(k, None)
    return subprocess.Popen([sys.executable, str(SRC / "orch.py"), "supervise"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)


def test_supervisor_survives_repeated_hard_kills_with_exactly_once_effects(make_env):
    e = make_env(extra=SQLITE)
    tasks = [e.task(f"C{i}", f"done {1 + i % 3}") for i in range(6)]
    e.add(*tasks)
    r, out = cmd(e, "set_priority", {"task": "C5", "priority": 90}, cid="crash-cmd-1")
    assert r.returncode == 0, r.stderr
    kills = 0
    deadline = time.time() + 150
    sup = start_supervisor(e)
    try:
        for delay in (0.8, 1.6, 2.4, 1.1, 3.0, 0.5):                 # kill at varied points of the lifecycle
            time.sleep(delay)
            sup.kill()                                                # TerminateProcess: no cleanup at all
            sup.wait(30)
            kills += 1
            sup = start_supervisor(e)
        while time.time() < deadline:
            states = {t["id"]: e.state_of(t["id"]) for t in tasks}
            if all(s == "WORKER_DONE" for s in states.values()):
                break
            time.sleep(0.5)
        stuck = {t["id"]: e.state_of(t["id"]) for t in tasks if e.state_of(t["id"]) != "WORKER_DONE"}
        if stuck:                                                    # a string message: pytest truncates dict reprs
            reg = orch.load_tasks()
            detail = {tid: {k: reg.get(tid, {}).get(k) for k in ("state", "attempts", "pid", "pid_start",
                                                                  "dispatch_pending", "last_error")}
                      for tid in stuck}
            pytest.fail("not finished: " + json.dumps(detail, default=str) + " events: "
                        + json.dumps([ev for tid in stuck for ev in e.events(None, tid)][-20:], default=str))
    finally:
        sup.kill()
        sup.wait(30)
    assert kills == 6
    reg = orch.load_tasks()
    for t in tasks:
        tid = t["id"]
        dispatched = len(e.events("dispatched", tid))
        done = len(e.events("worker_done", tid))
        assert done == 1, (tid, done)                                # finished exactly once
        assert dispatched == reg[tid]["attempts"] and reg[tid]["attempts"] <= 1 + int(orch.config()["max_auto_retries"]), \
            (tid, dispatched, reg[tid]["attempts"])                  # no duplicate dispatch beyond recorded attempts
    s = store_of(e)
    try:
        c = s.get_command("crash-cmd-1")
    finally:
        s.close()
    # never a success whose effect was lost: either succeeded with the effect durable, or honestly "outcome unknown"
    assert c["state"] in ("succeeded", "failed"), c
    if c["state"] == "succeeded":
        assert reg["C5"]["priority"] == 90
    else:
        assert "outcome unknown" in json.dumps(c.get("result"))
    executed = [ev for ev in e.events("command_succeeded") if json.dumps(ev).find("crash-cmd-1") >= 0]
    assert len(executed) <= 1
    e.wait_runners_gone()


def test_stale_pid_file_never_blocks_restart_but_a_live_supervisor_does(make_env):
    e = make_env(extra=SQLITE)
    sup = start_supervisor(e)
    try:
        end = time.time() + 30
        while time.time() < end and not (orch.STATE / "supervisor.pid").exists():
            time.sleep(0.2)
        second = start_supervisor(e)                                  # refused while the first one lives
        assert second.wait(30) != 0
        sup.kill()
        sup.wait(30)                                                  # leaves a stale supervisor.pid behind
        assert (orch.STATE / "supervisor.pid").exists()
        sup = start_supervisor(e)                                     # takes over the stale lock
        time.sleep(3)
        assert sup.poll() is None
    finally:
        sup.kill()
        sup.wait(30)
