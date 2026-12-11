"""Process activity sampler (CP15): tree, CPU sum and the busy/not-busy decision. Windows only.

Every child process a test starts is bounded and exits by itself; nothing is terminated (AGENTS rule 1).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

import pytest

import proc_activity

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows process APIs")

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

#: In this Low-integrity run `sys.executable` is a Store-Python alias under the run's own home that CreateProcess
#: cannot open directly; the interpreter on PATH can start a child and is the same version. Fall back to
#: `sys.executable` where PATH has no `python`.
PYTHON = shutil.which("python") or sys.executable

BUSY_CHILD = ("import sys, time\n"
              "print('ready', flush=True)\n"
              "end = time.perf_counter() + 3.0\n"
              "while time.perf_counter() < end:\n"
              "    pass\n")

SLEEPING_CHILD = ("import sys, time\n"
                  "print('ready', flush=True)\n"
                  "time.sleep(2.0)\n")

TREE_PARENT = ("import subprocess, sys\n"
               "child = subprocess.Popen([sys.argv[1], '-c', 'import time; time.sleep(1.5)'],\n"
               "                         stdout=subprocess.DEVNULL)\n"
               "print(child.pid, flush=True)\n"
               "child.wait()\n")

#: A pid far above any realistic allocation and not in the process list.
VANISHED_PID = 0x7FFFFFF0


def _spawn(script: str, *args: str) -> subprocess.Popen:
    return subprocess.Popen([PYTHON, "-c", script, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, creationflags=CREATE_NO_WINDOW)


def _wait_ready(proc: subprocess.Popen) -> None:
    line = proc.stdout.readline()
    assert line.strip() == "ready", f"child did not report ready: {line!r} {proc.stderr.read()!r}"


def _finish(proc: subprocess.Popen) -> None:
    assert proc.wait(timeout=20) == 0
    proc.stdout.close()
    proc.stderr.close()


# the normal path --------------------------------------------------------------------------------------------


def test_busy_child_is_busy():
    proc = _spawn(BUSY_CHILD)
    try:
        _wait_ready(proc)
        result = proc_activity.busy(proc.pid, window_s=0.5, min_cpu_s=0.2)
        assert result["busy"] is True
        assert result["cpu_s"] >= 0.2
        assert result["processes"] >= 1
    finally:
        _finish(proc)


def test_sleeping_child_is_not_busy():
    proc = _spawn(SLEEPING_CHILD)
    try:
        _wait_ready(proc)
        result = proc_activity.busy(proc.pid, window_s=0.5, min_cpu_s=0.2)
        assert result["busy"] is False
        assert result["cpu_s"] < 0.2
        assert result["processes"] >= 1
    finally:
        _finish(proc)


def test_tree_includes_root_and_descendants():
    proc = _spawn(TREE_PARENT, PYTHON)
    try:
        child_pid = int(proc.stdout.readline().strip())
        deadline = time.monotonic() + 5.0
        pids: list[int] = []
        while time.monotonic() < deadline:
            pids = proc_activity.tree(proc.pid)
            if child_pid in pids:
                break
            time.sleep(0.02)
        assert proc.pid in pids
        assert child_pid in pids
        assert os.getpid() not in pids
    finally:
        _finish(proc)


def test_cpu_seconds_of_a_live_process_is_positive():
    assert proc_activity.cpu_seconds([os.getpid()]) > 0.0


# refusals and edge cases ------------------------------------------------------------------------------------


def test_vanished_pid_gives_zero_without_raising():
    assert proc_activity.tree(VANISHED_PID) == []
    assert proc_activity.cpu_seconds([VANISHED_PID]) == 0.0
    assert proc_activity.busy(VANISHED_PID, window_s=0.05, min_cpu_s=0.2) == {
        "busy": False, "cpu_s": 0.0, "processes": 0}


def test_non_process_pids_are_refused():
    for pid in (0, -1, None, True, 1.5):
        assert proc_activity.tree(pid) == []
        assert proc_activity.cpu_seconds([pid]) == 0.0
    assert proc_activity.cpu_seconds([]) == 0.0


def test_cpu_seconds_counts_each_pid_once(monkeypatch):
    calls: list[int] = []

    def fake_ticks(pid: int) -> int:
        calls.append(pid)
        return 10_000_000  # one second per process

    monkeypatch.setattr(proc_activity, "_cpu_ticks", fake_ticks)
    assert proc_activity.cpu_seconds([42, 42, 43]) == pytest.approx(2.0)
    assert calls == [42, 43]


def test_busy_clamps_negative_window_and_threshold():
    assert proc_activity.busy(VANISHED_PID, window_s=-5, min_cpu_s=-1) == {
        "busy": False, "cpu_s": 0.0, "processes": 0}


def test_busy_zero_threshold_requires_measurable_cpu(monkeypatch):
    samples = iter([0.0, 0.0, 0.0, 0.01])
    monkeypatch.setattr(proc_activity, "tree", lambda pid: [pid])
    monkeypatch.setattr(proc_activity, "cpu_seconds", lambda pids: next(samples))
    idle = proc_activity.busy(1, window_s=0, min_cpu_s=0)
    assert idle["busy"] is False and idle["cpu_s"] == 0.0 and idle["processes"] == 1
    active = proc_activity.busy(1, window_s=0, min_cpu_s=0)
    assert active["busy"] is True and active["cpu_s"] == pytest.approx(0.01)
