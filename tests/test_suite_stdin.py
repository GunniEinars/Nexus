"""D203 (17 Dec): the D201 install was refused at promotion with 661 `OSError: [WinError 6] The handle is invalid`.

The updater runs the promotion suite as pythonw (no console). pytest's stdin capture `dup2`s a file onto fd 0, which
closes the process's standard input handle; a GUI-subsystem C runtime never updates GetStdHandle, so every later
spawn that named no stdin duplicated a closed handle. The gate ran pytest as python.exe with a console, where the
runtime keeps the handle current, so it stayed green. Real processes, no simulated handles."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import dcc
import nowindow

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "command_center"
win = pytest.mark.skipif(sys.platform != "win32", reason="Windows standard handles")
CONSOLE_PY = str(Path(sys.executable).with_name("python.exe"))
PYTHONW = Path(sys.executable).with_name("pythonw.exe")

# A console-less process that does what pytest's stdin capture does, then spawns without naming a stdin.
CHILD = r"""
import json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import nowindow
nowindow.install()
import ctypes
from ctypes import wintypes
k = ctypes.WinDLL("kernel32")
k.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
k.CloseHandle.argtypes = [wintypes.HANDLE]
import msvcrt
for which in (0xFFFFFFF6, 0xFFFFFFF5, 0xFFFFFFF4):
    # the state pytest's capture leaves (dup2 onto fds 0-2 in a GUI-subsystem process): the standard handle names a
    # closed handle. A fresh handle is opened and closed, so the number is real but invalid.
    fd = os.open(os.devnull, os.O_RDWR)
    h = msvcrt.get_osfhandle(fd)
    os.close(fd)
    k.SetStdHandle(which, h)
for n in (0, 1, 2):
    try:
        os.close(n)  # and no C-runtime stream to fall back on: only NUL is safe
    except OSError:
        pass
D = subprocess.DEVNULL
cases = [dict(stdout=D, stderr=D), dict(stdin=D, stderr=D), dict(stdin=D, stdout=D), dict(capture_output=True)]
out = []
for kw in cases:                    # each case leaves exactly one (or, last, the input) standard stream unnamed
    try:
        subprocess.run([sys.argv[3], "-c", "pass"], check=True, timeout=60, **kw)
        out.append("ok")
    except OSError as e:
        out.append(f"{type(e).__name__}: {e}")
open(sys.argv[2], "w").write(json.dumps(out))
"""


@win
def test_a_console_less_process_whose_stdin_was_swapped_can_still_spawn(tmp_path):
    if not PYTHONW.is_file():
        pytest.skip("no pythonw.exe beside the interpreter")
    (tmp_path / "child.py").write_text(CHILD, encoding="utf-8")
    out = tmp_path / "out.json"
    subprocess.run([str(PYTHONW), str(tmp_path / "child.py"), str(SRC), str(out), CONSOLE_PY], check=True,
                   timeout=180, stdin=subprocess.DEVNULL, creationflags=nowindow.DETACHED_PROCESS)  # as the updater
    assert json.loads(out.read_text(encoding="utf-8")) == ["ok"] * 4


@win
def test_a_named_stdin_and_a_console_process_stdin_are_left_alone(monkeypatch):
    """D26 legitimate path: the rule changes only a spawn that names no stdin in a process where it is unusable."""
    r = subprocess.run([CONSOLE_PY, "-c", "import sys; print(sys.stdin.read())"], input="hello", capture_output=True,
                       text=True, check=True)
    assert r.stdout.strip() == "hello"
    seen = {}

    class Stop(Exception):
        pass

    def spy(self, stdin, stdout, stderr):  # the wrapper's decision, recorded before any handle is duplicated
        seen.update(stdin=stdin, stdout=stdout, stderr=stderr)
        raise Stop
    # never spawn with the rule forced off: in a console-less suite (the gate, the promotion) that would pass on the
    # stale handle this rule exists for (b0a0361 gate: WinError 6 here, first run)
    monkeypatch.setattr(subprocess.Popen, "_get_handles", spy)
    D = subprocess.DEVNULL
    real_fd = nowindow._std_fd
    # (handle unusable, C-runtime fds open) -> stdin, stdout, stderr the child gets
    for unusable, fds_open, expected in ((False, True, (0, 1, 2)),     # the caller's own streams, explicitly (D207)
                                         (True, True, (D, 1, 2)),      # no console: never stdin; valid fds still win
                                         (True, False, (D, D, D))):    # stale handle, no fd: NUL, never stale (D203)
        monkeypatch.setattr(nowindow, "std_unusable", lambda name, u=unusable: u)
        monkeypatch.setattr(nowindow, "_std_fd", real_fd if fds_open else (lambda name: None))
        with pytest.raises(Stop):
            subprocess.Popen([CONSOLE_PY, "-c", "pass"])
        assert seen == dict(zip(("stdin", "stdout", "stderr"), expected)), (unusable, fds_open)
    with pytest.raises(Stop):
        subprocess.Popen([CONSOLE_PY, "-c", "pass"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    assert seen == {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}  # named: kept


def test_the_gate_and_the_promotion_run_pytest_in_the_same_console_less_mode(tmp_path, monkeypatch):
    """A green gate must predict the promotion: both launch pytest through one definition, console-less."""
    argv = dcc.suite_argv("-q")
    assert Path(argv[0]).name.lower() == ("pythonw.exe" if PYTHONW.is_file() else Path(sys.executable).name.lower())
    assert argv[1:3] == ["-m", "pytest"]
    if sys.platform == "win32":
        assert dcc.SUITE_FLAGS == nowindow.DETACHED_PROCESS
        assert nowindow.effective_flags(dcc.SUITE_FLAGS) == dcc.SUITE_FLAGS          # D201 keeps it console-less
        assert nowindow.console_python(argv, dcc.SUITE_FLAGS) == argv                # and never rewrites it
    text = (SRC / "dcc.py").read_text(encoding="utf-8")
    promote = text[text.index("def runtime_promote("):text.index("def update_steps(")]
    gate = text[text.index("    plan = {\"pytest\""):text.index("    try:\n        for name in GATE_STEPS:")]
    assert "suite_argv(" in promote and "creationflags=SUITE_FLAGS" in promote
    assert "suite_argv(" in gate and "SUITE_FLAGS if out_name.startswith(\"pytest\")" in gate


@win
def test_a_child_that_names_no_stream_writes_where_its_caller_does(capfd):
    """D207 (17 Dec): with D201 every child gets a hidden console of its own, and a child started without named streams
    wrote into it: `dcc orch <project> status` printed nothing. The caller's streams are now passed explicitly."""
    subprocess.run([CONSOLE_PY, "-c", "import sys; print('to stdout'); print('to stderr', file=sys.stderr)"],
                   check=True, timeout=60)
    out, err = capfd.readouterr()
    assert "to stdout" in out and "to stderr" in err
