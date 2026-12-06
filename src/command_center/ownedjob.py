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


class _ASSOC_PORT(ctypes.Structure):
    _fields_ = [("CompletionKey", ctypes.c_void_p), ("CompletionPort", wintypes.HANDLE)]


_k32.CreateIoCompletionPort.restype = wintypes.HANDLE
_k32.CreateIoCompletionPort.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
_k32.GetQueuedCompletionStatus.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD),
                                           ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
                                           wintypes.DWORD]
_k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.PostQueuedCompletionStatus.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
_STOP_KEY = 0xDCC0FF
JobObjectBasicProcessIdList = 3
JobObjectAssociateCompletionPortInformation = 7
JOB_OBJECT_MSG_NEW_PROCESS = 6
PIN_ACCESS = 0x100000 | 0x1000 | 0x0001  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION | TERMINATE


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
        self.escaped_terminated = 0
        # N6/D80: process handles held open for every member and validated escapee. An open handle keeps the pid
        # from being reused, so a pinned pid is a stable parent identity even after that process exits.
        self.pinned: dict[int, tuple[int, int, bool]] = {}  # pid -> (handle, creation time, escaped)
        # Job notifications registered before any process runs (the port reports members, never escapees).
        import threading
        self._lock = threading.RLock()
        self._listener = None
        self.port = _k32.CreateIoCompletionPort(wintypes.HANDLE(-1), None, None, 1)
        if self.port:
            a = _ASSOC_PORT(None, self.port)
            if not _k32.SetInformationJobObject(self.handle, JobObjectAssociateCompletionPortInformation,
                                                ctypes.byref(a), ctypes.sizeof(a)):
                _k32.CloseHandle(self.port)
                self.port = None
            else:  # pin each new member the moment the kernel reports it (before a short-lived one can exit)
                self._listener = threading.Thread(target=self._listen, name="ownedjob-port", daemon=True)
                self._listener.start()

    def _listen(self) -> None:
        n, key, ov = wintypes.DWORD(), ctypes.c_void_p(), ctypes.c_void_p()
        while True:
            if not _k32.GetQueuedCompletionStatus(self.port, ctypes.byref(n), ctypes.byref(key), ctypes.byref(ov),
                                                  0xFFFFFFFF):
                return
            if (key.value or 0) == _STOP_KEY:
                return
            if n.value == JOB_OBJECT_MSG_NEW_PROCESS and ov.value:
                with self._lock:
                    self._pin(int(ov.value), False)

    def _pin(self, pid: int, escaped: bool, created: int | None = None) -> bool:
        if pid in self.pinned or pid <= 4:
            return False
        h = _k32.OpenProcess(PIN_ACCESS, False, pid)
        if not h:
            return False
        c, e, k, u = (ctypes.c_ulonglong() for _ in range(4))
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)) \
                or (created is not None and c.value != created):
            _k32.CloseHandle(h)
            return False
        self.pinned[pid] = (h, c.value, escaped)
        return True

    def _member_pids(self) -> list[int]:
        buf = (ctypes.c_ulonglong * 1026)()  # header (assigned, in list) + up to 1024 ids
        if not _k32.QueryInformationJobObject(self.handle, JobObjectBasicProcessIdList, buf, ctypes.sizeof(buf), None):
            return []
        count = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[1]
        return [int(buf[2 + i]) for i in range(min(count, 1024))]

    def track(self) -> dict:
        """Pin new members (job notifications, plus the member list as a backstop) and escapees: processes outside
        the job whose parent is a pinned process and which were created after it. Call regularly while a run is live
        (the runner does it every second) and once more before terminating."""
        with self._lock:
            return self._track()

    def _track(self) -> dict:
        new_members = 0
        for pid in self._member_pids():
            new_members += self._pin(pid, False)
        new_escapees, grew = 0, True
        while grew:  # escapees' own children too
            grew = False
            created = {pid: c for pid, (_h, c, _e) in self.pinned.items()}
            for pid, ppid in _process_table().items():
                if pid in self.pinned or ppid not in created:
                    continue
                c = _created(pid)
                if c is None or c < created[ppid]:
                    continue  # created before the pinned parent: an unrelated process that inherited the pid number
                if self._in_job(pid):
                    new_members += self._pin(pid, False, c)
                elif self._pin(pid, True, c):
                    new_escapees += 1
                    grew = True
        return {"pinned": len(self.pinned), "new_members": new_members, "new_escapees": new_escapees,
                "escaped_alive": sum(1 for h, _c, e in self.pinned.values() if e and _k32.WaitForSingleObject(h, 0) == 0x102)}

    def spawn(self, args: list[str], **popen_kw) -> subprocess.Popen:
        """Start suspended, assign to the job, resume. If assignment fails the process is still resumed (the work
        must not hang) but `owned` stays False."""
        flags = popen_kw.pop("creationflags", 0) | CREATE_SUSPENDED | CREATE_NO_WINDOW
        proc = subprocess.Popen(args, creationflags=flags, **popen_kw)
        h = wintypes.HANDLE(int(proc._handle))  # noqa: SLF001 - the process handle Popen holds
        self.owned = bool(_k32.AssignProcessToJobObject(self.handle, h))
        if self.owned:
            self._pin(proc.pid, False)
        _ntdll.NtResumeProcess(h)
        return proc

    def spawn_low(self, args: list[str], cwd: str, env: dict, stdout=None, inherit_console: bool = False, stdin=None):
        """Mode 1 (D73): start at Low integrity, suspended; assign to the job; resume. Returns a lowil.LowProcess
        (pid, poll, wait(timeout), kill). Unlike spawn(), a failed assignment terminates the child and raises: a Low
        agent must never run outside an owned job."""
        import lowil
        proc = lowil.spawn_low(args, cwd=cwd, env=env, stdout=stdout, suspended=True, inherit_console=inherit_console,
                               stdin=stdin)
        if not _k32.AssignProcessToJobObject(self.handle, wintypes.HANDLE(proc.handle)):
            proc.kill()
            proc.close()
            raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed for a Low agent")
        self.owned = True
        self._pin(proc.pid, False)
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

    def escaped_descendants_snapshot(self) -> list[tuple[int, int]]:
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
        self.track()
        ok = bool(_k32.TerminateJobObject(self.handle, exit_code))
        self.escaped_terminated = 0
        for _pid, (h, _c, escaped) in list(self.pinned.items()):
            # pinned handles cannot point at a reused pid; only validated escapees (never unrelated processes)
            if escaped and _k32.WaitForSingleObject(h, 0) == 0x102 and _k32.TerminateProcess(h, exit_code):
                self.escaped_terminated += 1
        return ok

    def escaped_descendants(self) -> list[tuple[int, int]]:
        """Validated escapees found so far (after a fresh track())."""
        self.track()
        return [(pid, c) for pid, (_h, c, e) in self.pinned.items() if e]

    def close(self) -> None:
        if getattr(self, "_listener", None):
            _k32.PostQueuedCompletionStatus(self.port, 0, ctypes.c_void_p(_STOP_KEY), None)
            self._listener.join(5)
            self._listener = None
        with self._lock:
            for h, _c, _e in self.pinned.values():
                _k32.CloseHandle(h)
            self.pinned = {}
        if getattr(self, "port", None):
            _k32.CloseHandle(self.port)
            self.port = None
        if self.handle:
            _k32.CloseHandle(self.handle)
            self.handle = None
