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


def _candidate_pythons() -> list[str]:
    raw = [getattr(sys, "_base_executable", None), sys.executable, shutil.which("python")]
    candidates: list[str] = []
    for path in raw:
        if path and path not in candidates and os.path.exists(path):
            candidates.append(path)
    return candidates


def _probe_python(path: str) -> tuple[bool, str]:
    try:
        result = subprocess.run([path, "-c", "pass"], timeout=10, capture_output=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if result.returncode == 0:
        return True, ""
    return False, f"exit code {result.returncode}"


def _select_python(candidates: list[str]) -> tuple[str | None, list[str], str]:
    tried: list[str] = []
    last_error = "no existing interpreter candidates"
    for path in candidates:
        tried.append(path)
        ok, error = _probe_python(path)
        if ok:
            return path, tried, ""
        last_error = error
    return None, tried, last_error


PYTHON, _PYTHON_TRIED, _PYTHON_ERROR = _select_python(_candidate_pythons())
requires_python = pytest.mark.skipif(
    PYTHON is None,
    reason=f"no python interpreter could start the child probe; tried {_PYTHON_TRIED}; last error: {_PYTHON_ERROR}")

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


def _wait_listed(pid: int, timeout_s: float = 5.0) -> None:
    # A freshly started child can be missing from a first sample; wait for it to be listed before sampling.
    deadline = time.monotonic() + timeout_s
    while True:
        if pid in proc_activity.tree(pid):
            return
        if time.monotonic() >= deadline:
            assert False, f"child pid {pid} was not listed by proc_activity.tree within {timeout_s} s"
        time.sleep(0.1)


def test_select_python_uses_first_candidate_whose_probe_starts(monkeypatch):
    def fake_run(cmd, timeout, capture_output):
        if cmd[0] == "first":
            raise OSError(1920, "a Store alias a Low process cannot start")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    chosen, tried, error = _select_python(["first", "second"])
    assert chosen == "second"
    assert tried == ["first", "second"]
    assert error == ""


def test_select_python_returns_none_when_all_candidates_fail(monkeypatch):
    errors = iter([OSError(1920, "alias"), subprocess.TimeoutExpired("second", 10)])

    def fake_run(cmd, timeout, capture_output):
        raise next(errors)

    monkeypatch.setattr(subprocess, "run", fake_run)
    chosen, tried, last_error = _select_python(["first", "second"])
    assert chosen is None
    assert tried == ["first", "second"]
    assert "TimeoutExpired" in last_error


# the normal path --------------------------------------------------------------------------------------------


@requires_python
def test_busy_child_is_busy():
    proc = _spawn(BUSY_CHILD)
    try:
        _wait_ready(proc)
        _wait_listed(proc.pid)
        result = proc_activity.busy(proc.pid, window_s=0.5, min_cpu_s=0.2)
        assert result["busy"] is True
        assert result["cpu_s"] >= 0.2
        assert result["processes"] >= 1
    finally:
        _finish(proc)


@requires_python
def test_sleeping_child_is_not_busy():
    proc = _spawn(SLEEPING_CHILD)
    try:
        _wait_ready(proc)
        _wait_listed(proc.pid)
        result = proc_activity.busy(proc.pid, window_s=0.5, min_cpu_s=0.2)
        assert result["busy"] is False
        assert result["cpu_s"] < 0.2
        assert result["processes"] >= 1
    finally:
        _finish(proc)


@requires_python
def test_tree_includes_root_and_descendants():
    proc = _spawn(TREE_PARENT, PYTHON)
    try:
        _wait_listed(proc.pid)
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
