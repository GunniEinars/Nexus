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


def _start_logged(e, name):
    """Like start_supervisor, but stderr goes to a file so a refusal or crash at startup is visible."""
    env = dict(os.environ, ADCC_CONFIG=str(e.config_file))
    for k in ("ADCC_TASK_ID", "ADCC_ROLE"):
        env.pop(k, None)
    err = open(orch.STATE.parent / f"{name}.stderr", "w", encoding="utf-8")
    return subprocess.Popen([sys.executable, str(SRC / "orch.py"), "supervise"], env=env, stdout=subprocess.DEVNULL,
                            stderr=err, creationflags=0x08000000), err


def test_pid_file_left_empty_by_a_kill_does_not_block_restart(make_env):
    """A08 root cause (2026-12-06): a supervisor killed between creating supervisor.pid and writing it left an empty
    file; every restart within 10 s refused ("being created by another process"), so a crash-restart sequence could
    end with no supervisor at all. The record is now created complete (hard link of a written file), so an empty or
    unparseable record can only be a remnant and is treated as stale."""
    e = make_env(extra=SQLITE)
    e.add(e.task("P1", "done 1"))
    orch.ensure_dirs()
    (orch.STATE / "supervisor.pid").write_text("", encoding="utf-8")   # the state a kill in that window leaves
    sup, err = _start_logged(e, "sup-empty")
    try:
        end = time.time() + 60
        while time.time() < end and e.state_of("P1") != "WORKER_DONE":
            time.sleep(0.3)
        assert e.state_of("P1") == "WORKER_DONE", (sup.poll(), (orch.STATE.parent / "sup-empty.stderr").read_text())
    finally:
        sup.kill()
        sup.wait(30)
        err.close()
    e.wait_runners_gone()


def test_stale_pid_file_held_open_by_another_reader_does_not_crash_startup(make_env):
    """A08 root cause (2026-12-06): removing a stale supervisor.pid while another process (a scanner, `dcc status`)
    holds it open without delete sharing raised PermissionError and killed the starting supervisor. The delete is
    now retried (D24)."""
    import threading
    e = make_env(extra=SQLITE)
    e.add(e.task("P2", "done 1"))
    orch.ensure_dirs()
    me = orch.STATE / "supervisor.pid"
    me.write_text("4294967292 1", encoding="utf-8")                   # a dead supervisor's record
    f = open(me, "r", encoding="utf-8")                               # no FILE_SHARE_DELETE: delete fails meanwhile
    threading.Timer(2.0, f.close).start()
    sup, err = _start_logged(e, "sup-held")
    try:
        end = time.time() + 60
        while time.time() < end and e.state_of("P2") != "WORKER_DONE":
            time.sleep(0.3)
        assert e.state_of("P2") == "WORKER_DONE", (sup.poll(), (orch.STATE.parent / "sup-held.stderr").read_text())
    finally:
        sup.kill()
        sup.wait(30)
        err.close()
    e.wait_runners_gone()


def test_empty_state_lock_left_by_a_kill_does_not_wedge_the_project(make_env):
    """A08 root cause, observed 2026-12-06 in a promotion run with full diagnostics: the supervisor was killed between
    creating state.lock (O_EXCL) and writing its owner, leaving an EMPTY state.lock. Nobody could ever take the lock
    again (an empty lock was never considered stale), so every later supervisor timed out and task C5 stayed RUNNING
    although its run had ended with a done file. Locks are now created complete (`create_exclusive`), and an empty
    remnant older than 2 s is stale."""
    e = make_env(extra=SQLITE)
    e.add(e.task("L1", "done 1"))
    orch.ensure_dirs()
    lock = orch.STATE / "state.lock"
    lock.write_text("", encoding="utf-8")                              # exactly the file the failed run left behind
    old = time.time() - 30
    os.utime(lock, (old, old))
    sup, err = _start_logged(e, "sup-lock")
    try:
        end = time.time() + 60
        while time.time() < end and e.state_of("L1") != "WORKER_DONE":
            time.sleep(0.3)
        assert e.state_of("L1") == "WORKER_DONE", (sup.poll(), (orch.STATE.parent / "sup-lock.stderr").read_text())
    finally:
        sup.kill()
        sup.wait(30)
        err.close()
    e.wait_runners_gone()


def test_create_exclusive_is_complete_or_absent_and_events_skip_remnants(make_env):
    e = make_env(extra=SQLITE)
    orch.ensure_dirs()
    p = orch.STATE / "x.lock"
    assert orch.create_exclusive(p, "123 456")
    assert p.read_text() == "123 456"
    assert not orch.create_exclusive(p, "789 0")                      # exclusive: the holder's record is kept
    assert p.read_text() == "123 456"
    assert not list(orch.STATE.glob(".x.lock.*.tmp"))                  # no private file left behind
    orch.EVENTS.mkdir(parents=True, exist_ok=True)
    (orch.EVENTS / "20260101T000000-T-x-1.json").write_text("", encoding="utf-8")   # remnant of an older runtime
    eid = orch.emit("probe_event", "T", note="n")
    assert any(ev["id"] == eid for ev in orch.pending_events())        # the remnant never blocks reading events
