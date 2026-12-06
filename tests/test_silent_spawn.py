"""SILENT (D93): NEXUS background processes run with a hidden console of their own, so neither they nor any console
program they start without flags (git, cmd, PowerShell, probes) opens a visible window. Native: real processes,
real console windows queried with GetConsoleWindow / IsWindowVisible."""
import json
import subprocess
import sys
import time

import pytest

import orch

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")

CHILD = r'''
import ctypes, json, subprocess, sys
k, u = ctypes.windll.kernel32, ctypes.windll.user32
has_console = k.GetConsoleOutputCP() != 0   # attached to a console (CREATE_NO_WINDOW: a console without a window)
me = k.GetConsoleWindow()
# a grandchild console program started the way most NEXUS code starts git/cmd: no creation flags at all
g = subprocess.run([sys.executable, "-c", "import ctypes;k=ctypes.windll.kernel32;h=k.GetConsoleWindow();"
                    "print(int(k.GetConsoleOutputCP()!=0), ctypes.windll.user32.IsWindowVisible(h) if h else 0)"],
                   capture_output=True, text=True)
gh, gv = (g.stdout.split() + ["0", "0"])[:2]
open(sys.argv[1], "w").write(json.dumps({"console": has_console, "visible": bool(me) and bool(u.IsWindowVisible(me)),
                                         "grandchild_console": gh != "0", "grandchild_visible": gv not in ("0", "False")}))
'''


def _visible_consoles() -> set[int]:
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = set()
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _l):
        if u.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(128)
            u.GetClassNameW(h, buf, 128)
            if buf.value in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
                found.add(h)
        return True
    u.EnumWindows(proc(cb), 0)
    return found


def test_flags_never_ask_for_a_console_less_process():
    assert orch.DETACHED & 0x00000008 == 0            # never DETACHED_PROCESS (no console -> visible children)
    assert orch.DETACHED & orch.CREATE_NO_WINDOW       # a hidden console of its own
    assert orch.DETACHED & 0x00000200                  # still its own process group (Ctrl+C does not propagate)


def test_background_process_and_unflagged_grandchildren_stay_invisible(tmp_path):
    before = _visible_consoles()
    (tmp_path / "child.py").write_text(CHILD, encoding="utf-8")
    out = tmp_path / "out.json"
    p = orch.spawn_detached([sys.executable, str(tmp_path / "child.py"), str(out)], tmp_path)
    p.wait(60)
    r = json.loads(out.read_text())
    assert r["console"] and not r["visible"], r                       # a console exists, hidden
    assert r["grandchild_console"] and not r["grandchild_visible"], r # inherited, no new visible window
    time.sleep(0.5)
    assert not (_visible_consoles() - before)                          # nothing new appeared on the desktop
