"""D201 (owner incident, 16 Dec 2026): every process a NEXUS Python process starts is windowless, and a runaway
spawner is stopped before the desktop suffers.

The incident. On 16 Dec 22:09–22:17 UTC the windowless promotion suite of an update (`pythonw -m pytest`) left 1214
Windows Terminal console hosts (`OpenConsole.exe`) open; explorer.exe hung at 22:50 and the owner had to restart the
PC at 22:55. A console program started without a console of its own (CREATE_NO_WINDOW) from a parent that has no
console becomes a terminal window. D93 asked every spawn for the flag, but that was a per-call convention: 227 spawn
calls in 93 files, about a third of them flagged.

The class fix. `install()` wraps `subprocess.Popen.__init__` once per process (every entry point calls it; the test
suite too), so EVERY spawn of that process — production, update, gates, tests, helper scripts, libraries — gets
CREATE_NO_WINDOW unless the caller explicitly chose DETACHED_PROCESS (no console; the child must not be a console
program that opens consoles) or CREATE_NEW_CONSOLE (an explicit, deliberate visible console). The child is hidden,
never console-less, so its own console children inherit the hidden console (D93).

The runaway guard. Before each spawn the wrapper counts console hosts on the machine (`conhost.exe` and
`OpenConsole.exe`, Toolhelp snapshot, cached 1 s). Above `NEXUS_CONSOLE_HOST_LIMIT` (default 150; about 20 are open
on an idle desktop) the spawn is refused with `RunawaySpawn`, which stops a spawning loop in its tracks, and the alert
`spawn-runaway` (severity "stopped": banner in the app, desktop notification while the app is closed, D176) is
written once. The keeper checks the same count every minute and pauses all autonomy above the limit (dcc.py).
`exempt()` lets the keeper's own desktop notification through.

Forensics. With `NEXUS_SPAWN_AUDIT=<path prefix>` every spawn that arrived WITHOUT a window choice is counted by call
site, program and the running test (PYTEST_CURRENT_TEST) and written to `<prefix>.<pid>.json` at exit.

D203 (17 Dec, the D201 install refused at promotion): a spawn that names no stdin gets NUL when this process has no
console or its standard input handle is invalid; one that names no stdout/stderr gets NUL when that handle is
invalid (`std_unusable`). D207: otherwise a stream the caller did not name is passed explicitly (`_std_fd`), so a child
with its own hidden console still writes where its caller does.

Standard library only; on other platforms install() is a no-op.
"""
from __future__ import annotations

import atexit
import collections
import contextlib
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_CONSOLE = 0x00000010
DEFAULT_HOST_LIMIT = 150
HOST_NAMES = ("conhost.exe", "openconsole.exe")
ALERT_ID = "spawn-runaway"


class RunawaySpawn(RuntimeError):
    """Refused: too many console hosts are open on this machine (a runaway spawner)."""


_STATE: dict = {"installed": False, "orig": None, "checked": 0.0, "hosts": 0, "alerted": False}
_EXEMPT = threading.local()
_AUDIT: collections.Counter = collections.Counter()


def effective_flags(flags: int) -> int:
    """Pure: the creation flags a spawn actually gets. An explicit console choice (DETACHED_PROCESS or
    CREATE_NEW_CONSOLE) is kept; everything else gets CREATE_NO_WINDOW."""
    flags = int(flags or 0)
    if flags & (DETACHED_PROCESS | CREATE_NEW_CONSOLE):
        return flags
    return flags | CREATE_NO_WINDOW


def console_python(args, flags: int):
    """Pure: a windowless spawn of `pythonw.exe` becomes its sibling `python.exe` with a hidden console. A pythonw
    child has NO console, so every console program it starts without the flag (a test stub's git, a helper's cmd)
    opens a visible terminal window; a python.exe child with a hidden console passes that console on instead (D93).
    Returns the (possibly) rewritten args; an explicit DETACHED_PROCESS or CREATE_NEW_CONSOLE choice is kept."""
    if not (flags & CREATE_NO_WINDOW) or flags & (DETACHED_PROCESS | CREATE_NEW_CONSOLE):
        return args
    first = args[0] if isinstance(args, (list, tuple)) and args else None
    if not isinstance(first, (str, os.PathLike)):
        return args
    p = Path(os.fspath(first))
    if p.name.lower() != "pythonw.exe":
        return args
    sibling = p.with_name("python.exe")
    if not sibling.is_file():
        return args
    return type(args)([str(sibling), *args[1:]]) if isinstance(args, tuple) else [str(sibling), *args[1:]]


#: (Popen keyword, positional index, GetStdHandle id) of the three standard streams
STD_STREAMS = (("stdin", 3, 0xFFFFFFF6), ("stdout", 4, 0xFFFFFFF5), ("stderr", 5, 0xFFFFFFF4))


def std_handle_invalid(which: int) -> bool:
    """True when this process's standard handle `which` is set but no longer valid."""
    if sys.platform != "win32":
        return False
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetStdHandle.restype = wintypes.HANDLE
    k32.GetStdHandle.argtypes = [wintypes.DWORD]
    k32.GetFileType.restype = wintypes.DWORD
    k32.GetFileType.argtypes = [wintypes.HANDLE]
    h = k32.GetStdHandle(which)
    if not h or h == wintypes.HANDLE(-1).value:
        return False  # no handle: Python gives the child a fresh pipe itself
    ctypes.set_last_error(0)
    return k32.GetFileType(h) == 0 and ctypes.get_last_error() == 6  # FILE_TYPE_UNKNOWN + ERROR_INVALID_HANDLE


def std_unusable(name: str) -> bool:
    """D203: a spawn that names no stdin/stdout/stderr passes this process's standard handle on (Python duplicates
    GetStdHandle). In a process without a console (pythonw, DETACHED_PROCESS) those handles are often stale: pytest's
    capture (`dup2` onto fds 0-2) closes them, and a GUI-subsystem C runtime never updates the standard handles, so
    later spawns failed with WinError 6 (the 17 Dec promotion: 661 failures), or got whatever object reused the number.
    stdin: True when there is no console or the handle is invalid. stdout/stderr: True only when the handle is invalid
    (a console-less process with a valid redirected log, such as the updater, still passes it on)."""
    if sys.platform != "win32":
        return False
    which = {n: w for n, _, w in STD_STREAMS}[name]
    if name == "stdin" and not ctypes.WinDLL("kernel32").GetConsoleCP():
        return True
    return std_handle_invalid(which)


def _std_fd(name: str) -> int | None:
    """D207: this process's C-runtime fd 0/1/2 for `name` when it is open, else None. A child that gets a hidden console
    of its own (CREATE_NO_WINDOW) does not inherit its caller's streams implicitly: `dcc orch ...` printed nothing
    after D201 (17 Dec). Passing the fd makes Python hand the stream over explicitly (STARTF_USESTDHANDLES)."""
    fd = {"stdin": 0, "stdout": 1, "stderr": 2}[name]
    try:
        import msvcrt
        return fd if msvcrt.get_osfhandle(fd) not in (-1, -2) else None
    except (OSError, ImportError):
        return None


def host_limit() -> int:
    try:
        return max(1, int(os.environ.get("NEXUS_CONSOLE_HOST_LIMIT", DEFAULT_HOST_LIMIT)))
    except ValueError:
        return DEFAULT_HOST_LIMIT


def console_hosts() -> int:
    """How many console hosts are running on this machine (all users' sessions visible to us)."""
    if sys.platform != "win32":
        return 0
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return 0
    e, n = PE(), 0
    e.dwSize = ctypes.sizeof(PE)
    try:
        ok = k32.Process32First(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.decode(errors="replace").lower() in HOST_NAMES:
                n += 1
            ok = k32.Process32Next(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return n


def runaway(hosts: int, limit: int) -> bool:
    """Pure: the guard's verdict."""
    return hosts > limit


def _alert_root() -> Path | None:
    v = os.environ.get("DCC_DATA_ROOT")
    return Path(v) if v else None


def raise_runaway_alert(root: Path | None, hosts: int, limit: int) -> None:
    if root is None:
        return
    try:
        import alerts
        alerts.raise_alert(root, ALERT_ID,
                           f"NEXUS stopped starting programs: {hosts} console windows/hosts are open (limit {limit}). "
                           "Something was opening windows in a loop. Safest first step: close the NEXUS app, do not "
                           "start an update; autonomy is paused. Tell the principal before resuming.",
                           severity="stopped")
    except Exception:  # noqa: BLE001 - the guard itself must never fail open because the alert could not be written
        pass


def guard(now: float | None = None, count=console_hosts) -> None:
    """Refuse a spawn while the machine has more console hosts than the limit (cached for 1 s)."""
    if getattr(_EXEMPT, "on", False):
        return
    now = time.monotonic() if now is None else now
    if now - _STATE["checked"] >= 1.0:
        _STATE["hosts"], _STATE["checked"] = count(), now
    limit = host_limit()
    if runaway(_STATE["hosts"], limit):
        if not _STATE["alerted"]:
            _STATE["alerted"] = True
            raise_runaway_alert(_alert_root(), _STATE["hosts"], limit)
        raise RunawaySpawn(f"refused to start a program: {_STATE['hosts']} console hosts open (limit {limit}); "
                           "a runaway spawner was stopped (D201)")
    _STATE["alerted"] = False


@contextlib.contextmanager
def exempt():
    """Spawns inside this block skip the runaway guard (the keeper's own desktop notification). Still windowless."""
    prev = getattr(_EXEMPT, "on", False)
    _EXEMPT.on = True
    try:
        yield
    finally:
        _EXEMPT.on = prev


def _caller() -> str:
    for fr in reversed(traceback.extract_stack()[:-3]):
        f = fr.filename.replace("\\", "/")
        if not f.endswith(("/subprocess.py", "/nowindow.py")):
            return f"{f.rsplit('/', 2)[-2]}/{f.rsplit('/', 1)[-1]}:{fr.lineno}"
    return "?"


def _audit(args) -> None:
    argv0 = args[0] if args else "?"
    if isinstance(argv0, (list, tuple)):
        argv0 = argv0[0] if argv0 else "?"
    prog = os.path.basename(str(argv0)).lower()
    test = (os.environ.get("PYTEST_CURRENT_TEST") or "").split("::")[0]
    _AUDIT[f"{_caller()} | {prog} | {test}"] += 1


def _write_audit() -> None:
    prefix = os.environ.get("NEXUS_SPAWN_AUDIT")
    if prefix and _AUDIT:
        try:
            Path(f"{prefix}.{os.getpid()}.json").write_text(json.dumps(dict(_AUDIT), indent=1), encoding="utf-8")
        except OSError:
            pass


def install() -> bool:
    """Make every later spawn of this process windowless and guarded. Idempotent. Returns True when installed."""
    if sys.platform != "win32":
        return False
    if _STATE["installed"]:
        return True
    orig = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0) or 0
        new = effective_flags(flags)
        if new != flags:
            kwargs["creationflags"] = new
            if os.environ.get("NEXUS_SPAWN_AUDIT"):
                _audit(args)
        if args:  # never a console-less Python child: its own unflagged children would open windows
            args = (console_python(args[0], new), *args[1:])
        elif "args" in kwargs:
            kwargs["args"] = console_python(kwargs["args"], new)
        hidden_console = bool(new & CREATE_NO_WINDOW) and not new & (DETACHED_PROCESS | CREATE_NEW_CONSOLE)
        for name, pos, _ in STD_STREAMS:
            if len(args) > pos or kwargs.get(name) is not None:
                continue  # the caller chose this stream
            if name == "stdin" and std_unusable(name):  # D203: no console: never pass a standard input on
                kwargs[name] = subprocess.DEVNULL
            elif hidden_console and (fd := _std_fd(name)) is not None:
                kwargs[name] = fd  # D207: passed explicitly, else the child's own hidden console swallows it
            elif std_unusable(name):  # D203: never pass on a stale standard handle
                kwargs[name] = subprocess.DEVNULL
        guard()
        orig(self, *args, **kwargs)

    __init__._nexus_nowindow = True  # marker for tests and diagnostics
    subprocess.Popen.__init__ = __init__
    _STATE.update(installed=True, orig=orig)
    if os.environ.get("NEXUS_SPAWN_AUDIT"):
        atexit.register(_write_audit)
    return True


def installed() -> bool:
    return bool(getattr(subprocess.Popen.__init__, "_nexus_nowindow", False))
