"""D101: a runner that dies while its worker survives (2026-12-07: a Store servicing ended the Store-Python runners and
left their Kilo workers running) must not leave an unowned worker editing the worktree. The supervisor ends the
orphan's tree (identity: pid + creation time) before it finishes the attempt; a worker that is already gone is left
alone and the attempt finishes as before."""
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

import orch

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows process identity")


def _dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def _running_task_with(env, tid: str, worker: subprocess.Popen | None):
    t = env.task(tid, "done")
    env.add(t)
    tasks = orch.load_tasks()
    run_rec = orch.RUNS / f"{tid}-1.json"
    rec = {"task": tid, "attempt": 1, "start": orch.now(), "start_epoch": time.time(), "pid": _dead_pid()}
    if worker is not None:
        rec.update(worker_pid=worker.pid, worker_start=orch.proc_start(worker.pid))
    run_rec.write_text(json.dumps(rec), encoding="utf-8")
    tasks[tid].update(state="RUNNING", attempts=1, runner_pid=rec["pid"], runner_start=None, run_record=str(run_rec),
                      started=orch.now(), started_epoch=time.time())
    orch.save_tasks(tasks)


def test_orphaned_worker_is_ended_before_the_attempt_finishes(env):
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        _running_task_with(env, "OR1", worker)
        env.drive(lambda: env.state_of("OR1") != "RUNNING", timeout=30)
        assert worker.wait(timeout=15) is not None                       # the orphan was ended
        hist = " ".join(env.tasks()["OR1"]["history"])
        assert "orphaned worker pid" in hist and "terminated" in hist
        assert env.state_of("OR1") in ("WORKER_FAILED", "WORKER_STOPPED")
    finally:
        if worker.poll() is None:
            worker.kill()


def test_a_worker_that_is_already_gone_is_not_touched(env):
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    _running_task_with(env, "OR2", gone)
    env.drive(lambda: env.state_of("OR2") != "RUNNING", timeout=30)
    hist = " ".join(env.tasks()["OR2"]["history"])
    assert "orphaned worker" not in hist                                  # legitimate path: normal finish only


def test_runners_use_the_supervisors_own_interpreter(env):
    assert orch.PY == sys.executable                                      # never the project's configured python
