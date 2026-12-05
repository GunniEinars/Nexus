"""Owned process trees for worker runs (DECISIONS D33, D34). Windows only.

A worker is created **suspended**, assigned to a Job Object created by its runner, and only then resumed, so the
worker and every process it starts belong to that job from their first instruction. The runner holds the only job
handle: termination targets the job (`TerminateJobObject`), never a PID, so PID reuse cannot redirect it and no
process outside the job can be affected. Accounting (CPU time, active processes) distinguishes a busy run from an
idle one.
"""
from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_ntdll = ctypes.WinDLL("ntdll")
_k32.CreateJobObjectW.restype = wintypes.HANDLE
_k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                           ctypes.c_void_p]
_ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]

CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
JobObjectBasicAccountingInformation = 1


class _Accounting(ctypes.Structure):
    _fields_ = [("TotalUserTime", ctypes.c_longlong), ("TotalKernelTime", ctypes.c_longlong),
                ("ThisPeriodTotalUserTime", ctypes.c_longlong), ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
                ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
                ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD)]


class OwnedJob:
    """A job object owned by this process. `owned` is False when assignment failed (then nothing may be
    terminated: cancellation of that run stays unresolved)."""

    def __init__(self):
        self.handle = _k32.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObject failed")
        self.owned = False

    def spawn(self, args: list[str], **popen_kw) -> subprocess.Popen:
        """Start suspended, assign to the job, resume. If assignment fails the process is still resumed (the work
        must not hang) but `owned` stays False."""
        flags = popen_kw.pop("creationflags", 0) | CREATE_SUSPENDED | CREATE_NO_WINDOW
        proc = subprocess.Popen(args, creationflags=flags, **popen_kw)
        h = wintypes.HANDLE(int(proc._handle))  # noqa: SLF001 - the process handle Popen holds
        self.owned = bool(_k32.AssignProcessToJobObject(self.handle, h))
        _ntdll.NtResumeProcess(h)
        return proc

    def spawn_low(self, args: list[str], cwd: str, env: dict, stdout=None):
        """Mode 1 (D73): start at Low integrity, suspended; assign to the job; resume. Returns a lowil.LowProcess
        (pid, poll, wait(timeout), kill). Unlike spawn(), a failed assignment terminates the child and raises: a Low
        agent must never run outside an owned job."""
        import lowil
        proc = lowil.spawn_low(args, cwd=cwd, env=env, stdout=stdout, suspended=True)
        if not _k32.AssignProcessToJobObject(self.handle, wintypes.HANDLE(proc.handle)):
            proc.kill()
            proc.close()
            raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed for a Low agent")
        self.owned = True
        lowil.resume(proc)
        return proc

    def accounting(self) -> dict:
        a = _Accounting()
        ok = _k32.QueryInformationJobObject(self.handle, JobObjectBasicAccountingInformation, ctypes.byref(a),
                                            ctypes.sizeof(a), None)
        if not ok:
            return {"cpu_seconds": None, "active_processes": None, "total_processes": None}
        return {"cpu_seconds": (a.TotalUserTime + a.TotalKernelTime) / 1e7, "active_processes": a.ActiveProcesses,
                "total_processes": a.TotalProcesses}

    def terminate(self, exit_code: int = 0xDCC) -> bool:
        """End every process in this job (only possible for an owned job)."""
        if not self.owned:
            return False
        return bool(_k32.TerminateJobObject(self.handle, exit_code))

    def close(self) -> None:
        if self.handle:
            _k32.CloseHandle(self.handle)
            self.handle = None
