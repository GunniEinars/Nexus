"""D201: every spawn is windowless (checked where Windows receives it, CreateProcess), every entry point installs the
guard, and a runaway spawner is stopped with a banner and an autonomy pause. Legitimate paths next to each refusal
(D26)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

import alerts
import nowindow

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "command_center"
win = pytest.mark.skipif(sys.platform != "win32", reason="Windows console behaviour")
CONSOLE_PY = str(Path(sys.executable).with_name("python.exe"))  # a console program even when the suite runs on pythonw


@pytest.fixture
def created(monkeypatch):
    """Every CreateProcess call of this test: its creation flags, as Windows receives them."""
    import _winapi
    calls, orig = [], _winapi.CreateProcess

    def spy(*a):
        calls.append(a[5])  # (app, cmdline, proc_attrs, thread_attrs, inherit, creationflags, env, cwd, startupinfo)
        return orig(*a)
    monkeypatch.setattr(_winapi, "CreateProcess", spy)
    return calls


@pytest.fixture
def fresh_guard(monkeypatch):
    monkeypatch.setitem(nowindow._STATE, "checked", 0.0)
    monkeypatch.setitem(nowindow._STATE, "alerted", False)
    yield
    nowindow._STATE.update(checked=0.0, hosts=0, alerted=False)


# ---------------------------------------------------------------- windowless by construction

def test_effective_flags_add_no_window_and_keep_explicit_console_choices():
    assert nowindow.effective_flags(0) == nowindow.CREATE_NO_WINDOW
    assert nowindow.effective_flags(None) == nowindow.CREATE_NO_WINDOW
    assert nowindow.effective_flags(0x200) == 0x200 | nowindow.CREATE_NO_WINDOW  # other flags kept
    assert nowindow.effective_flags(nowindow.CREATE_NO_WINDOW) == nowindow.CREATE_NO_WINDOW
    assert nowindow.effective_flags(nowindow.DETACHED_PROCESS) == nowindow.DETACHED_PROCESS
    assert nowindow.effective_flags(nowindow.CREATE_NEW_CONSOLE) == nowindow.CREATE_NEW_CONSOLE


@win
def test_the_suite_runs_with_the_guard_installed():
    assert nowindow.installed()


@win
def test_any_spawn_without_the_flag_reaches_windows_with_it(created):
    subprocess.run(["git", "--version"], capture_output=True, check=True)                 # run, no flags
    subprocess.Popen([CONSOLE_PY, "-c", "pass"]).wait(60)                                 # Popen, no flags
    subprocess.check_output([CONSOLE_PY, "-c", "print(1)"])                               # check_output
    subprocess.run(["git", "--version"], capture_output=True, creationflags=0x200)       # unrelated flag only
    assert len(created) == 4 and all(f & nowindow.CREATE_NO_WINDOW for f in created), [hex(f) for f in created]


@win
def test_a_child_gets_a_hidden_console_not_a_window():
    probe = ("import ctypes, json; k = ctypes.windll.kernel32; h = k.GetConsoleWindow(); "  # a console without a window
             "print(json.dumps({'console': k.GetConsoleOutputCP() != 0, "
             "'visible': bool(h) and bool(ctypes.windll.user32.IsWindowVisible(h))}))")
    r = json.loads(subprocess.run([CONSOLE_PY, "-c", probe], capture_output=True, text=True, check=True).stdout)
    assert r == {"console": True, "visible": False}


def test_a_windowless_pythonw_spawn_becomes_python_with_a_hidden_console(tmp_path):
    (tmp_path / "pythonw.exe").write_bytes(b"")
    (tmp_path / "python.exe").write_bytes(b"")
    w, nw = str(tmp_path / "pythonw.exe"), nowindow.CREATE_NO_WINDOW
    assert nowindow.console_python([w, "-m", "pytest"], nw) == [str(tmp_path / "python.exe"), "-m", "pytest"]
    assert nowindow.console_python((w, "x.py"), nw) == (str(tmp_path / "python.exe"), "x.py")
    assert nowindow.console_python([w], nowindow.DETACHED_PROCESS) == [w]            # explicit choice kept
    assert nowindow.console_python([w], 0) == [w]                                    # not a windowless spawn
    assert nowindow.console_python(["git", "status"], nw) == ["git", "status"]       # other programs untouched
    assert nowindow.console_python("pythonw.exe -c pass", nw) == "pythonw.exe -c pass"  # a command string


GRANDCHILD = r"""
import ctypes, json, subprocess, sys
probe = ("import ctypes, json; k = ctypes.windll.kernel32; h = k.GetConsoleWindow(); "
         "print(json.dumps({'console': k.GetConsoleOutputCP() != 0, "
         "'visible': bool(h) and bool(ctypes.windll.user32.IsWindowVisible(h))}))")
# a helper that knows nothing about NEXUS: no guard, no creation flags
r = subprocess.run([sys.argv[2], "-c", probe], capture_output=True, text=True)
open(sys.argv[1], "w").write(r.stdout)
"""


@win
def test_a_pythonw_helpers_unflagged_console_child_stays_invisible(tmp_path):
    """The 16 Dec bypass: the suite and the update run Python as pythonw (no console). A helper started that way that
    does not install the guard (a test stub, a script) used to give every console child of its own a visible
    terminal window. Spawned through the guard, the helper runs as python.exe with a hidden console instead."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        pytest.skip("no pythonw.exe beside the interpreter")
    (tmp_path / "helper.py").write_text(GRANDCHILD, encoding="utf-8")
    out = tmp_path / "out.json"
    subprocess.run([str(pythonw), str(tmp_path / "helper.py"), str(out), CONSOLE_PY], check=True, timeout=120)
    assert json.loads(out.read_text(encoding="utf-8")) == {"console": True, "visible": False}


def test_the_low_sandbox_never_gives_a_console_less_callers_child_a_new_console():
    import lowil
    assert lowil.console_flags(True, True) == 0                              # the terminal pane: its pseudo console
    assert lowil.console_flags(True, False) == nowindow.CREATE_NO_WINDOW      # pythonw caller: hidden, never visible
    assert lowil.console_flags(False, True) == nowindow.CREATE_NO_WINDOW
    assert lowil.console_flags(False, False) == nowindow.CREATE_NO_WINDOW


@win
@pytest.mark.needs_medium
def test_a_pythonw_helper_started_in_the_low_sandbox_keeps_its_console_children_invisible(tmp_path):
    """The 17 Dec bypass: the Low sandbox creates processes itself (CreateProcessAsUserW), outside the subprocess
    wrapper. A Low worker started as pythonw had no console, so its unguarded git calls opened terminal windows (four
    per Low test). spawn_low applies the same pythonw -> python.exe rule and the runaway guard."""
    import lowil
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        pytest.skip("no pythonw.exe beside the interpreter")
    ad = tmp_path / "low"
    ad.mkdir()
    (ad / "helper.py").write_text(GRANDCHILD, encoding="utf-8")
    lowil.set_label(ad, "LW", no_write_up=True)
    out = ad / "out.json"
    p = lowil.spawn_low([str(pythonw), str(ad / "helper.py"), str(out), CONSOLE_PY], cwd=str(ad), env=dict(os.environ))
    try:
        assert p.wait(120) == 0
    finally:
        p.close()
    assert json.loads(out.read_text(encoding="utf-8")) == {"console": True, "visible": False}


def test_no_code_creates_processes_through_the_raw_windows_api_but_the_low_sandbox():
    """subprocess is wrapped by the guard; a direct CreateProcess* call is not, so only lowil (which applies the same
    rules itself) may make one."""
    pat = re.compile(r"\.CreateProcess(?:AsUser|WithToken|WithLogon)?[AW]?\s*\(")
    hits = sorted(str(p.relative_to(ROOT)) for d in ("src", "privacy") for p in (ROOT / d).rglob("*.py")
                  if "node_modules" not in p.parts and pat.search(p.read_text(encoding="utf-8", errors="replace")))
    assert hits == [str(Path("src/command_center/lowil.py"))]


def _entry_points() -> list[Path]:
    return [p for p in sorted(SRC.glob("*.py")) if re.search(r'^if __name__ == "__main__":', p.read_text(
        encoding="utf-8"), re.M)]


def test_every_entry_point_installs_the_guard_first():
    entries = _entry_points()
    assert {"orch.py", "dcc.py", "broker.py", "worker_cli.py"} <= {p.name for p in entries}
    for p in entries:
        text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
        block = re.search(r'^if __name__ == "__main__":[^\n]*\n((?:[ \t]+[^\n]*\n){2})', text, re.M)
        assert block and "import nowindow" in block.group(1) and "nowindow.install()" in block.group(1), p.name


def test_no_code_asks_for_a_visible_console():
    pat = re.compile(r"CREATE_NEW_CONSOLE|creationflags\s*=\s*(?:0x0*10\b|16\b)")
    hits = [f"{p.relative_to(ROOT)}" for d in ("src", "privacy", "tests") for p in (ROOT / d).rglob("*.py")
            if p.name not in ("nowindow.py", "test_nowindow.py") and "node_modules" not in p.parts
            and pat.search(p.read_text(encoding="utf-8", errors="replace"))]
    assert hits == []


# ---------------------------------------------------------------- the runaway guard

def test_guard_lets_spawns_through_below_the_limit(fresh_guard, monkeypatch, tmp_path):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("NEXUS_CONSOLE_HOST_LIMIT", "150")
    nowindow.guard(count=lambda: 20)
    assert alerts.active(tmp_path) == []


def test_guard_refuses_above_the_limit_and_raises_the_banner_once(fresh_guard, monkeypatch, tmp_path):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("NEXUS_CONSOLE_HOST_LIMIT", "150")
    for _ in range(3):
        with pytest.raises(nowindow.RunawaySpawn):
            nowindow.guard(count=lambda: 151)
    a = alerts.active(tmp_path)
    assert [x["id"] for x in a] == ["spawn-runaway"] and a[0]["severity"] == "stopped" and a[0]["count"] == 1
    with nowindow.exempt():
        nowindow.guard(count=lambda: 151)  # the keeper's own notification still goes out


@win
def test_a_real_runaway_spawner_is_stopped_by_the_guard(fresh_guard, monkeypatch, tmp_path):
    """Deliberate runaway: a loop starts hidden console children that stay alive; the guard must stop the loop after
    a handful, not after hundreds. The children end by themselves (nothing is killed)."""
    base = nowindow.console_hosts()
    monkeypatch.setenv("NEXUS_CONSOLE_HOST_LIMIT", str(base + 4))
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    children, stopped_after = [], None
    try:
        for i in range(40):
            nowindow._STATE["checked"] = 0.0  # re-count before every spawn (the 1 s cache is for production)
            try:
                children.append(subprocess.Popen([CONSOLE_PY, "-c", "import time; time.sleep(6)"]))
            except nowindow.RunawaySpawn:
                stopped_after = i
                break
            time.sleep(0.4)  # let the child's console host appear
    finally:
        for c in children:
            c.wait(60)
    assert stopped_after is not None and stopped_after <= 12, stopped_after
    assert [a["id"] for a in alerts.active(tmp_path)] == ["spawn-runaway"]


def test_keeper_pauses_autonomy_and_raises_the_banner_above_the_limit(tmp_path, monkeypatch):
    import dcc
    monkeypatch.setattr(dcc, "data_root", lambda: tmp_path)
    monkeypatch.setenv("NEXUS_CONSOLE_HOST_LIMIT", "150")
    assert dcc.keeper_spawn_guard(tmp_path, hosts=40) is None                    # legitimate: a normal desktop
    assert not (tmp_path / "autonomy-paused.json").exists() and alerts.active(tmp_path) == []
    tripped = dcc.keeper_spawn_guard(tmp_path, hosts=400)
    assert tripped == {"hosts": 400, "limit": 150, "paused_now": True}
    paused = json.loads((tmp_path / "autonomy-paused.json").read_text(encoding="utf-8"))
    assert paused["paused"] is True and paused["by"].startswith("keeper")
    assert [a["id"] for a in alerts.active(tmp_path)] == ["spawn-runaway"]
    assert dcc.keeper_spawn_guard(tmp_path, hosts=400)["paused_now"] is False    # once
    dcc.keeper_spawn_guard(tmp_path, hosts=40)                                    # back to normal
    assert alerts.active(tmp_path) == [] and (tmp_path / "autonomy-paused.json").exists()  # the owner resumes
