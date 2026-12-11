"""Process activity sampling for process-aware stall detection (CP15). Windows only.

A worker in a long tool call (for example a full test suite) writes no events for minutes while its child
processes burn CPU; a hung worker writes no events and burns none. The supervisor uses this module to tell the
two apart, so a silent but busy run is not killed as stalled (D34).

Three functions:

* :func:`tree` returns a pid and its descendants from a Toolhelp32 snapshot.
* :func:`cpu_seconds` sums kernel plus user CPU time for the given pids, skipping any that vanished, cannot be
  opened or are not pids at all.
* :func:`busy` samples the tree twice ``window_s`` apart and reports whether the tree used at least ``min_cpu_s``
  of CPU in that window, plus the amount used and the number of processes in the second sample.

Local decisions (the assignment left them open):

* ``tree`` returns ``[]`` for a non-positive or non-integer pid and when the root pid is not in the snapshot. A
  vanished root therefore measures zero CPU and zero processes instead of adopting processes that merely reused
  its pid number; the caller treats the run as ended.
* ``cpu_seconds`` de-duplicates pids (a caller passing the same pid twice is not charged twice) and ignores
  entries that are not positive integers.
* ``busy`` clamps a negative ``window_s``/``min_cpu_s`` to zero and returns a non-busy, zero result when the tree
  is empty at the first sample. It never waits in that case. A zero threshold still requires measurable CPU
  (``cpu_s > 0``), so a sleeping process is never reported busy just because "at least zero" is trivially true.
* ``cpu_s`` is clamped to zero: the difference can be negative when a descendant exits inside the window and its
  earlier CPU time is no longer counted.
* ``processes`` is the size of the tree at the second sample, which is what the owner sees as "how many
  processes are running now".
* Handles are opened with ``PROCESS_QUERY_LIMITED_INFORMATION``. A process that exits between the snapshot and
  the open, or that this account may not inspect, is skipped rather than raising.
"""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

if sys.platform == "win32":
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
else:  # the harness is Windows-only; keeping the import safe lets tests skip elsewhere
    _k32 = None

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


if _k32 is not None:
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_ulonglong)] * 4
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]


def _require_windows() -> None:
    if _k32 is None:
        raise RuntimeError("proc_activity is Windows only")


def _positive_pid(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _process_table() -> dict[int, int]:
    """pid -> parent pid for every process in a point-in-time Toolhelp32 snapshot."""
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return {}
    table: dict[int, int] = {}
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            table[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = _k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snap)
    return table


def tree(pid: int) -> list[int]:
    """The process ``pid`` and all of its descendants, from one Toolhelp32 snapshot.

    Returns ``[]`` when ``pid`` is not a positive integer or is not present in the snapshot, so a vanished process
    never inherits unrelated children that reused its pid number.
    """
    _require_windows()
    root = _positive_pid(pid)
    if root is None:
        return []
    table = _process_table()
    if root not in table:
        return []
    children: dict[int, list[int]] = {}
    for child, parent in table.items():
        children.setdefault(parent, []).append(child)
    out = [root]
    seen = {root}
    queue = [root]
    while queue:
        parent = queue.pop()
        for child in children.get(parent, ()):
            if child in seen:
                continue
            seen.add(child)
            out.append(child)
            queue.append(child)
    return out


def _cpu_ticks(pid: int) -> int:
    """Kernel plus user CPU time in 100 ns units, or 0 when the process vanished or cannot be opened."""
    handle = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return 0
    try:
        created, exited, kernel, user = (ctypes.c_ulonglong() for _ in range(4))
        if not _k32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                    ctypes.byref(kernel), ctypes.byref(user)):
            return 0
        return int(kernel.value) + int(user.value)
    finally:
        _k32.CloseHandle(handle)


def cpu_seconds(pids: list[int]) -> float:
    """Summed kernel plus user CPU seconds for ``pids``; vanished or unopenable processes contribute zero."""
    _require_windows()
    total = 0
    seen: set[int] = set()
    for value in pids or ():
        pid = _positive_pid(value)
        if pid is None or pid in seen:
            continue
        seen.add(pid)
        total += _cpu_ticks(pid)
    return total / 1e7


def busy(pid: int, window_s: float = 5.0, min_cpu_s: float = 0.2) -> dict:
    """Whether ``pid``'s process tree used at least ``min_cpu_s`` CPU during a ``window_s`` observation.

    Result: ``{"busy": bool, "cpu_s": float, "processes": n}``. An empty tree (a vanished process) returns
    ``{"busy": False, "cpu_s": 0.0, "processes": 0}`` without waiting.
    """
    _require_windows()
    window = max(0.0, float(window_s))
    threshold = max(0.0, float(min_cpu_s))
    before_pids = tree(pid)
    if not before_pids:
        return {"busy": False, "cpu_s": 0.0, "processes": 0}
    before = cpu_seconds(before_pids)
    if window > 0:
        time.sleep(window)
    after_pids = tree(pid)
    used = max(0.0, cpu_seconds(after_pids) - before)
    return {"busy": used > 0 and used >= threshold, "cpu_s": used, "processes": len(after_pids)}
