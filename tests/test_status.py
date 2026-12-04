"""`orch status` task lines: dependency ids and their current states (S1).

Only `status()` is exercised here; no tick runs, so no stub worker is started. Tasks are added in HOLD
(or as a plain READY dependency) so the fixture never dispatches anything.
"""
from __future__ import annotations

import orch


def _task_line(out: str, tid: str) -> str:
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == tid and line.startswith("  "):
            return line
    raise AssertionError(f"no status line for task {tid!r} in:\n{out}")


def test_status_annotates_dependency_state(env, capsys):
    env.add(env.task("A", state="READY"), env.task("B", state="HOLD", depends=["A"]))
    capsys.readouterr()
    orch.status()
    out = capsys.readouterr().out
    assert "deps: A(READY)" in _task_line(out, "B")


def test_status_annotates_missing_dependency(env, capsys):
    env.add(env.task("B", state="HOLD", depends=["X"]))
    capsys.readouterr()
    orch.status()
    out = capsys.readouterr().out
    assert "deps: X(missing)" in _task_line(out, "B")


def test_status_keeps_running_suffix_before_deps(env, capsys):
    # runner_start=1 can never equal a real process creation time, so teardown's alive(4242, 1) is False
    # even if an unrelated process happens to have pid 4242 (the stub worker never starts here).
    env.add(env.task("A", state="HOLD"),
            env.task("B", state="RUNNING", depends=["A"], runner_pid=4242, runner_start=1, started=123.5))
    capsys.readouterr()
    orch.status()
    out = capsys.readouterr().out
    line = _task_line(out, "B")
    assert " deps: A(HOLD)" in line
    assert line.index(" pid=4242 since 123.5") < line.index(" deps: A(HOLD)")


def test_status_line_without_dependency_is_unchanged(env, capsys):
    env.add(env.task("C", state="HOLD"))
    capsys.readouterr()
    orch.status()
    out = capsys.readouterr().out
    expected = f"  {'C':<16} {'HOLD':<15} att=0 {'c':<14}"
    assert _task_line(out, "C") == expected
