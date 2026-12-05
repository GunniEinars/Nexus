"""SD7 (owner mandate SECDEC §7): NEXUS services started the NEXUS way (detached, breaking away from the starter's job)
survive the end of the session that started them. Simulation of a session host: a job with KILL_ON_JOB_CLOSE. Positive
path (breakaway permitted) and the negative control (breakaway not permitted -> the service dies with the session)."""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows job objects")

k = ctypes.WinDLL("kernel32", use_last_error=True)
k.CreateJobObjectW.restype = wintypes.HANDLE
k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
k.CloseHandle.argtypes = [wintypes.HANDLE]
k.OpenProcess.restype = wintypes.HANDLE


class _IO(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rt", "wt", "ot")]


class _BASIC(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _EXT(ctypes.Structure):
    _fields_ = [("Basic", _BASIC), ("Io", _IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


KILL_ON_JOB_CLOSE, BREAKAWAY_OK = 0x2000, 0x800

LAUNCHER = r'''
import os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import orch
svc = [sys.executable, "-c", "import os, time; open(r'%s', 'w').write(str(os.getpid())); time.sleep(60)" % sys.argv[2]]
orch.spawn_detached(svc, os.getcwd())          # exactly how NEXUS starts supervisors and runners
time.sleep(60)                                  # the "session" stays alive until its job is closed
'''


def alive(pid):
    h = k.OpenProcess(0x100000, False, pid)
    if not h:
        return False
    try:
        return k.WaitForSingleObject(wintypes.HANDLE(h), 0) == 0x102
    finally:
        k.CloseHandle(h)


def session_then_close(tmp_path, flags):
    job = k.CreateJobObjectW(None, None)
    info = _EXT()
    info.Basic.LimitFlags = flags
    assert k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))  # ExtendedLimitInformation
    pidf = tmp_path / f"svc-{flags}.pid"
    script = tmp_path / "launcher.py"
    script.write_text(LAUNCHER, encoding="utf-8")
    src = str(Path(__file__).resolve().parent.parent / "src" / "command_center")
    shell = subprocess.Popen([sys.executable, str(script), src, str(pidf)], cwd=str(tmp_path),
                             creationflags=0x4 | 0x08000000)  # suspended, no window
    assert k.AssignProcessToJobObject(job, wintypes.HANDLE(int(shell._handle)))
    ctypes.WinDLL("ntdll").NtResumeProcess(wintypes.HANDLE(int(shell._handle)))
    end = time.time() + 30
    while time.time() < end and not (pidf.exists() and pidf.read_text()):
        time.sleep(0.2)
    pid = int(pidf.read_text())
    assert alive(pid)
    k.CloseHandle(job)                          # the session ends: KILL_ON_JOB_CLOSE kills everything still inside
    time.sleep(1.5)
    shell_alive = shell.poll() is None
    return pid, shell_alive


def test_service_survives_the_end_of_its_starting_session(tmp_path):
    pid, shell_alive = session_then_close(tmp_path, KILL_ON_JOB_CLOSE | BREAKAWAY_OK)
    try:
        assert not shell_alive                  # the session itself was killed
        assert alive(pid)                       # the NEXUS-started service survived
    finally:
        h = k.OpenProcess(1, False, pid)
        if h:
            k.TerminateProcess(wintypes.HANDLE(h), 0)
            k.CloseHandle(h)


def test_negative_control_without_breakaway_the_service_dies(tmp_path):
    """Documents the host limitation: where the session's job forbids breakaway, a detached start cannot leave it;
    the application must then start its services from its own (app-owned) process instead of a dev session."""
    pid, shell_alive = session_then_close(tmp_path, KILL_ON_JOB_CLOSE)
    assert not shell_alive and not alive(pid)
