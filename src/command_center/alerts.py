"""Owner alerts (D152/D154): conditions the owner must see in the app until they clear, written by the supervisor
or the keeper. One file per alert in `<data root>/alerts/<id>.json` ({id, message, since, count, severity, project,
expires_at}); the API serves them read-only (`GET /v1/alerts`) and the app shows them on every screen. An alert
clears itself when the condition is gone (the writer calls `clear`); an info alert may also be dismissed by the owner
(moved to `alerts/dismissed/`, never deleted). Info and warning alerts may expire; action and stopped alerts never
do. Messages never carry protected names or paths."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

SEVERITIES = ("info", "warning", "action", "stopped")
EXPIRING = ("info", "warning")


def _dir(root: Path) -> Path:
    return Path(root) / "alerts"


def _id(alert_id: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", alert_id):
        raise ValueError("invalid alert id")
    return alert_id


def _severity(alert: dict) -> str:
    severity = alert.get("severity")
    return severity if severity in SEVERITIES else "action"


def raise_alert(root: Path | None, alert_id: str, message: str, severity: str = "action",
                project: str | None = None, expires_s: float | None = None) -> dict | None:
    if severity not in SEVERITIES:
        raise ValueError("invalid alert severity")
    if root is None:
        return None
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{_id(alert_id)}.json"
    try:
        cur = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {"id": alert_id, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "count": 0}
    expires_at = None
    if expires_s is not None and severity in EXPIRING:
        expires_at = time.time() + float(expires_s)
    cur.update(message=message[:400], count=int(cur.get("count", 0)) + 1,
               last=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               severity=severity, project=project, expires_at=expires_at)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur), encoding="utf-8")
    os.replace(tmp, f)
    return cur


def clear(root: Path | None, alert_id: str) -> bool:
    if root is None:
        return False
    f = _dir(root) / f"{_id(alert_id)}.json"
    if f.exists():
        f.unlink(missing_ok=True)
        return True
    return False


def dismiss(root: Path | None, alert_id: str) -> bool:
    if root is None:
        return False
    d = _dir(root)
    f = d / f"{_id(alert_id)}.json"
    try:
        alert = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if _severity(alert) != "info":
        return False
    dst = d / "dismissed" / f.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.replace(f, dst)
    return True


def active(root: Path, project: str | None = None, now: float | None = None) -> list[dict]:
    d = _dir(root)
    now = time.time() if now is None else now
    out = []
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            a = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        severity = _severity(a)
        alert_project = a.get("project") or None
        expires_at = a.get("expires_at")
        if project is not None and alert_project is not None and alert_project != project:
            continue
        if severity in EXPIRING and expires_at is not None and expires_at < now:
            continue
        out.append({
            "id": a.get("id"), "message": a.get("message"), "since": a.get("since"),
            "last": a.get("last"), "count": a.get("count"),
            "severity": severity, "project": alert_project, "expires_at": expires_at,
        })
    return out
