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


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_ulonglong)] * 4
_k32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
_k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]


def _process_table() -> dict[int, int]:
    """pid -> parent pid for every process (a point-in-time snapshot)."""
    snap = _k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    out = {}
    if snap in (None, wintypes.HANDLE(-1).value):
        return out
    try:
        e = _PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = e.th32ParentProcessID
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return out


def _created(pid: int) -> int | None:
    h = _k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        c, e, k, u = (ctypes.c_ulonglong() for _ in range(4))
        return c.value if _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)) else None
    finally:
        _k32.CloseHandle(h)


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

    def _in_job(self, pid: int) -> bool:
        h = _k32.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        try:
            b = wintypes.BOOL()
            return bool(_k32.IsProcessInJob(h, self.handle, ctypes.byref(b)) and b.value)
        finally:
            _k32.CloseHandle(h)

    def escaped_descendants(self) -> list[tuple[int, int]]:
        """Finding N6: processes started by members of this job that are NOT in it (for example a Store-Python
        program started from a worker's shell lands in its package's job). Found by walking parent ids from the
        current members; each child must have been created after its parent (no pid-reuse adoption).
        Returns [(pid, creation_time)]."""
        table = _process_table()
        members = [pid for pid in table if self._in_job(pid)]
        created = {pid: _created(pid) for pid in members}
        children: dict[int, list[int]] = {}
        for pid, ppid in table.items():
            children.setdefault(ppid, []).append(pid)
        out, queue, seen = [], list(members), set(members)
        while queue:
            parent = queue.pop()
            for child in children.get(parent, []):
                if child in seen:
                    continue
                seen.add(child)
                c_t, p_t = _created(child), created.get(parent) if parent in created else _created(parent)
                if c_t is None or p_t is None or c_t < p_t:
                    continue
                created[child] = c_t
                if not self._in_job(child):
                    out.append((child, c_t))
                queue.append(child)
        return out

    def terminate(self, exit_code: int = 0xDCC) -> bool:
        """End every process in this job (only possible for an owned job), and then the processes its members started
        that escaped it (N6), each re-checked by creation time so a reused pid is never hit."""
        if not self.owned:
            return False
        escaped = self.escaped_descendants()
        ok = bool(_k32.TerminateJobObject(self.handle, exit_code))
        self.escaped_terminated = 0
        for pid, c_t in escaped:
            h = _k32.OpenProcess(0x1000 | 0x0001, False, pid)  # QUERY_LIMITED | TERMINATE
            if not h:
                continue
            try:
                c, e, k, u = (ctypes.c_ulonglong() for _ in range(4))
                if _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)) \
                        and c.value == c_t and _k32.TerminateProcess(h, exit_code):
                    self.escaped_terminated += 1
            finally:
                _k32.CloseHandle(h)
        return ok

    def close(self) -> None:
        if self.handle:
            _k32.CloseHandle(self.handle)
            self.handle = None
