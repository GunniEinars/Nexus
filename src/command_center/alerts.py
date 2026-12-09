"""Owner alerts (D152/D154): conditions the owner must see in the app until they clear, written by the supervisor
or the keeper. One file per alert in `<data root>/alerts/<id>.json` ({id, message, since, count}); the API serves
them read-only (`GET /v1/alerts`) and the app shows them on every screen. An alert clears itself when the condition
is gone (the writer calls `clear`). Messages never carry protected names or paths."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path


def _dir(root: Path) -> Path:
    return Path(root) / "alerts"


def _id(alert_id: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", alert_id):
        raise ValueError("invalid alert id")
    return alert_id


def raise_alert(root: Path | None, alert_id: str, message: str) -> dict | None:
    if root is None:
        return None
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{_id(alert_id)}.json"
    try:
        cur = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {"id": alert_id, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "count": 0}
    cur.update(message=message[:400], count=int(cur.get("count", 0)) + 1,
               last=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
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


def active(root: Path) -> list[dict]:
    d = _dir(root)
    out = []
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            a = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({k: a.get(k) for k in ("id", "message", "since", "last", "count")})
    return out
