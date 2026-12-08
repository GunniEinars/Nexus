"""D144 (owner mandate BACKUP2, "TEST GATES"): one heavy lane for the whole host.

Test gates never run concurrently. On 2026-12-08, vitest started alongside pytest left 13 full-view suites
unreported (exit 1) and, in a rerun, one `findBy…` lookup timed out; both passed on their own. So:

* `<data root>/locks/HOST-HEAVY.lock` is held by whoever runs a heavy job on this host: a principal's `dcc gate run`,
  a supervisor's merge gate (D115) or the promotion tests. It records the holder, its pid and that pid's creation
  time; a lock whose process is gone is stale and is reclaimed.
* A gate refuses to start while the host lane is held or any project's own heavy lane
  (`projects/<id>/locks/HEAVY.lock`) is held by a live process, and says by whom.
* A worker's per-project `heavy_acquire` is refused while the host lane is held by someone else.

Disclosed limit: the lane serializes NEXUS's own heavy jobs. A heavy process started outside NEXUS (another IDE's
test run) is not seen; `dcc gate run` reports the CPU load before it starts and refuses above a threshold.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

LOCK_NAME = "HOST-HEAVY.lock"


def lock_path(root: Path) -> Path:
    return Path(root) / "locks" / LOCK_NAME


def _orch():
    import orch
    return orch


def _live(pid, start) -> bool:
    try:
        return _orch().alive(int(pid), None if start in (None, "None") else int(start))
    except (TypeError, ValueError):
        return False


def holder(root: Path) -> dict | None:
    """The live holder of the host lane, or None. A stale or unreadable lock is removed (fail open only for a lock
    whose recorded process is provably gone)."""
    f = lock_path(root)
    if not f.exists():
        return None
    try:
        h = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        age = time.time() - f.stat().st_mtime if f.exists() else 0
        if age > 60:  # never half-written (create_exclusive); an old unreadable file is debris
            _orch().unlink_retry(f)
            return None
        return {"holder": "unknown (unreadable lock)", "pid": None}
    if _live(h.get("pid"), h.get("pid_start")):
        return h
    _orch().unlink_retry(f)
    return None


def project_heavy_holders(root: Path) -> list[str]:
    """Each project heavy lane held by a live process, as `<project>: <first line of the lock>`."""
    out = []
    for f in sorted((Path(root) / "projects").glob("*/locks/HEAVY.lock")):
        try:
            txt = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = re.search(r"pid=(\d+) pid_start=(\w+)", txt)
        if m and _live(m.group(1), m.group(2)):
            out.append(f"{f.parent.parent.name}: {txt.splitlines()[0][:160]}")
    return out


def busy_reason(root: Path) -> str | None:
    h = holder(root)
    if h:
        return f"the host heavy lane is held by {h.get('holder')} (pid {h.get('pid')}, since {h.get('since')}): " \
               f"{h.get('summary', '')}"
    p = project_heavy_holders(root)
    if p:
        return "a project heavy lane is held: " + "; ".join(p)
    return None


def acquire(root: Path, who: str, summary: str, pid: int | None = None) -> tuple[bool, str | None]:
    """Take the host lane for `who` (pid defaults to this process). Returns (taken, reason-if-not)."""
    why = busy_reason(root)
    if why:
        return False, why
    pid = pid or os.getpid()
    f = lock_path(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    rec = {"holder": who, "summary": summary[:200], "pid": pid, "pid_start": _orch().proc_start(pid),
           "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if not _orch().create_exclusive(f, json.dumps(rec)):
        return False, busy_reason(root) or "the host heavy lane was taken concurrently"
    return True, None


def release(root: Path, who: str) -> bool:
    f = lock_path(root)
    try:
        h = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if h.get("holder") != who:
        return False
    _orch().unlink_retry(f)
    return True
