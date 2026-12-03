"""Orphan-process detector for the workspace's development builds.

DETECTION ONLY. Process termination from this automation was refused by the Claude Code safety classifier
(see docs/DECISIONS.md D1), so nothing here terminates processes. A process is reported as an orphan when ALL hold:
  1. its executable lies in the workspace's build output (configured `build_dir_patterns` under `root`;
     defaults: cargo-target-* dirs, or a wt-*/.../target/ dir);
  2. it is orphaned: its parent is gone (parent pid missing, or reused by a younger process);
  3. it is older than `min_age_s`;
  4. it was idle (CPU delta < `idle_cpu_s`) over an observation window of at least `idle_window_s`.
The legitimate alternative is applied instead: the build directory holding the orphan is marked unusable and
workers are given a fresh CARGO_TARGET_DIR (see orch.py `cargo_target_dir`). The owner may end a reported orphan.

Platform: Windows (kernel32 Toolhelp snapshot, QueryFullProcessImageNameW, GetProcessTimes).
"""
from __future__ import annotations

import ctypes
import json
import re
import time
from ctypes import wintypes
from pathlib import Path

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
QUERY = 0x1000

DEFAULTS = {"min_age_s": 3600, "idle_window_s": 600, "idle_cpu_s": 2.0}

# Ownership rule, built from configuration (configure_ownership); lower-case, slash-normalised.
BUILD_ROOT = ""
_OWNED: re.Pattern | None = None


def configure_ownership(root: str | Path, patterns: list[str]) -> None:
    """Set the build-output ownership rule: `root` plus any of the relative regex `patterns`."""
    global BUILD_ROOT, _OWNED
    BUILD_ROOT = str(root).replace("\\", "/").rstrip("/").lower() + "/"
    _OWNED = re.compile("^" + re.escape(BUILD_ROOT) + "(" + "|".join(patterns) + ")", re.I)


def _owned_re() -> re.Pattern:
    if _OWNED is None:
        import orch  # lazily take the installation settings
        orch._need()
        configure_ownership(orch.S.root, orch.S.build_dir_patterns)
    return _OWNED


class _PE(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]


def snapshot() -> dict[int, int]:
    """pid -> parent pid for every process."""
    snap = _k32.CreateToolhelp32Snapshot(0x2, 0)
    out: dict[int, int] = {}
    e = _PE()
    e.dwSize = ctypes.sizeof(_PE)
    ok = _k32.Process32First(snap, ctypes.byref(e))
    while ok:
        out[e.th32ProcessID] = e.th32ParentProcessID
        ok = _k32.Process32Next(snap, ctypes.byref(e))
    _k32.CloseHandle(snap)
    return out


def info(pid: int) -> dict | None:
    """Image path, creation time (epoch s) and CPU seconds of a live process, or None."""
    h = _k32.OpenProcess(QUERY, False, int(pid))
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if not _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return None
        c, e, k, u = (wintypes.FILETIME() for _ in range(4))
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            return None
        ft = lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime  # noqa: E731
        created = ft(c) / 1e7 - 11644473600
        cpu = (ft(k) + ft(u)) / 1e7
        return {"path": buf.value.replace("\\", "/"), "created": created, "cpu": cpu}
    finally:
        _k32.CloseHandle(h)


def owned(path: str) -> bool:
    return bool(_owned_re().match(path.replace("\\", "/").lower()))


def select(procs: dict[int, dict], parents: dict[int, int], observed: dict[str, dict], now: float,
           cfg: dict) -> list[int]:
    """Pure selection (unit-testable). procs: pid -> info; parents: pid -> ppid;
    observed: str(pid) -> {"created", "cpu", "since"} from earlier ticks."""
    out = []
    for pid, p in procs.items():
        if not owned(p["path"]):
            continue
        ppid = parents.get(pid)
        parent = procs.get(ppid) if ppid is not None else None
        orphan = ppid not in parents or (parent is not None and parent["created"] > p["created"])
        if not orphan:
            continue
        if now - p["created"] < cfg["min_age_s"]:
            continue
        seen = observed.get(str(pid))
        if not seen or abs(seen["created"] - p["created"]) > 1:
            continue  # first observation: start the idle window
        if now - seen["since"] < cfg["idle_window_s"]:
            continue
        if p["cpu"] - seen["cpu"] >= cfg["idle_cpu_s"]:
            continue
        out.append(pid)
    return out


def _build_dir(path: str) -> str | None:
    m = _owned_re().match(path.replace("\\", "/").lower())
    return (BUILD_ROOT + m.group(1)).rstrip("/") if m else None


def run(state_file: Path, cfg: dict, emit) -> None:
    """One janitor pass: observe owned processes, report qualifying orphans once, emit events. Never terminates."""
    cfg = {**DEFAULTS, **cfg}
    now = time.time()
    parents = snapshot()
    procs: dict[int, dict] = {}
    for pid in parents:
        i = info(pid)
        if i:
            procs[pid] = i
    try:
        observed = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        observed = {}
    victims = select(procs, parents, observed, now, cfg)
    reported = set(observed.get("_reported", []))
    poisoned = set(observed.get("_poisoned_dirs", []))
    for pid in victims:
        p = procs[pid]
        target_dir = _build_dir(p["path"])
        if target_dir:
            poisoned.add(target_dir)
        key = f"{pid}:{int(p['created'])}"
        if key not in reported:
            reported.add(key)
            emit("orphan_detected", "JANITOR", pid=pid, path=p["path"], age_min=round((now - p["created"]) / 60),
                 action="not terminated (automation may not end processes); build dir marked unusable, "
                        "workers moved to a fresh CARGO_TARGET_DIR; owner may end it")
    fresh: dict[str, dict] = {}
    for pid, p in procs.items():
        if not owned(p["path"]):
            continue
        prev = observed.get(str(pid))
        if prev and abs(prev["created"] - p["created"]) <= 1 and p["cpu"] - prev["cpu"] < cfg["idle_cpu_s"]:
            fresh[str(pid)] = prev  # still idle: keep the window start
        else:
            fresh[str(pid)] = {"created": p["created"], "cpu": p["cpu"], "since": now}
    live_keys = {f"{pid}:{int(p['created'])}" for pid, p in procs.items()}
    fresh["_reported"] = sorted(k for k in reported if k in live_keys)
    live_dirs = set()
    for pid in victims:
        d = _build_dir(procs[pid]["path"])
        if d:
            live_dirs.add(d)
    fresh["_poisoned_dirs"] = sorted(live_dirs)  # a dir becomes usable again once its orphan is gone
    state_file.write_text(json.dumps(fresh, indent=2), encoding="utf-8")


def poisoned_dirs(state_file: Path) -> set[str]:
    try:
        return set(json.loads(state_file.read_text(encoding="utf-8")).get("_poisoned_dirs", []))
    except (OSError, ValueError):
        return set()
