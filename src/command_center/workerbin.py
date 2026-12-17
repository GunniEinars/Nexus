"""D207 (owner, 17 Dec): a plain owner alert when a project's worker program is missing or has changed.

The incident. Trae auto-updated its Kilo extension (16 Dec 23:02 UTC) and deleted the 7.8.40 folder every project's
`worker_command` pointed into; workers could not start from then on, and the supervisors could not be restarted after
the 17 Dec install ("launch environment invalid: cannot resolve ['worker_command']"). Nothing told the owner. NEXUS
now runs a pinned, hash-verified copy (`~/.nexus-tools/kilo/<version>/`, manifest `nexus-kilo.json`) and the keeper
checks every non-archived project's worker program every five minutes:

* **missing**: the file does not exist: alert `worker-binary-<project>` (action);
* **changed**: its SHA-256 differs from the pinned manifest (a managed tool) or, for a program NEXUS did not pin, from
  the hash first recorded for it: the same alert, naming both hashes;
* otherwise the alert is cleared.

Hashes are recomputed only when a file's size or modification time changes (`<keeper>/worker-binaries.json`). Only
the program file is read, never any harness configuration. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

STATE_FILE = "worker-binaries.json"


def alert_id(project: str) -> str:
    import re
    return ("worker-binary-" + re.sub(r"[^a-z0-9_-]", "-", project.lower()))[:64]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pinned_hash(exe: Path) -> str | None:
    """The hash a NEXUS manifest beside the program records for it (`nexus-*.json` with a `sha256` map)."""
    for m in sorted(exe.parent.glob("nexus-*.json")):
        try:
            rec = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        h = (rec.get("sha256") or {}).get(exe.name) if isinstance(rec, dict) else None
        if isinstance(h, str):
            return h
    return None


def verdict(exe: Path, cache: dict) -> dict:
    """{"state": "ok" | "missing" | "changed", "expected", "actual"}; updates `cache` (keyed by path)."""
    key = str(exe)
    if not exe.is_file():
        return {"state": "missing", "expected": (cache.get(key) or {}).get("baseline"), "actual": None}
    st = exe.stat()
    rec = cache.get(key) or {}
    if rec.get("size") != st.st_size or rec.get("mtime_ns") != st.st_mtime_ns or not rec.get("sha256"):
        rec.update(size=st.st_size, mtime_ns=st.st_mtime_ns, sha256=sha256(exe))
    pinned = pinned_hash(exe)
    if pinned is None:
        rec.setdefault("baseline", rec["sha256"])  # a program NEXUS did not pin: first seen is the reference
    expected = pinned or rec["baseline"]
    cache[key] = rec
    return {"state": "ok" if rec["sha256"] == expected else "changed", "expected": expected, "actual": rec["sha256"]}


def message(project: str, exe: Path, v: dict) -> str:
    if v["state"] == "missing":
        return (f"{project}: the worker program is missing\n{exe.name} is no longer at {exe.parent}. Workers cannot "
                "start until it is restored or NEXUS is pointed at a new copy. Tell the principal.")
    return (f"{project}: the worker program has changed\n{exe.name} at {exe.parent} is not the copy NEXUS checked "
            f"(expected {str(v['expected'])[:12]}…, now {str(v['actual'])[:12]}…). Check it before resuming work; "
            "tell the principal.")


def keeper_pass(root: Path, projects: list[dict], state_dir: Path) -> dict:
    """Check every given (non-archived) project's worker program; raise or clear its alert. Returns {project: state}."""
    import alerts
    sf = state_dir / STATE_FILE
    try:
        cache = json.loads(sf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    out = {}
    for p in projects:
        pid = str(p.get("id") or "")
        try:
            cfg = json.loads((root / "projects" / pid / "command_center.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        cmd = cfg.get("worker_command")
        if not (isinstance(cmd, list) and cmd and isinstance(cmd[0], str) and os.path.isabs(cmd[0])):
            continue  # a bare program name is resolved on PATH at launch; nothing pinned to check
        exe = Path(cmd[0])
        v = verdict(exe, cache)
        out[pid] = v["state"]
        if v["state"] == "ok":
            alerts.clear(root, alert_id(pid))
        else:
            alerts.raise_alert(root, alert_id(pid), message(pid, exe, v), severity="action", project=pid)
    state_dir.mkdir(parents=True, exist_ok=True)
    tmp = sf.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    os.replace(tmp, sf)
    return out
