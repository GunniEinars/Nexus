"""D148 (owner mandate CREDIT): a provider that refuses for lack of credit is "out of credit", not a failure.

DeepSeek is prepaid. When the balance reaches zero, every request is refused until the owner tops up, so a retry can
never succeed. On such a refusal NEXUS:

* parks the task (`HOLD`, `hold_reason = out_of_credit:<provider>`): no retry, no backoff loop;
* writes a host-wide provider hold (`<data root>/provider-holds/<provider>.json`): no further dispatch to that
  provider from any project (other providers continue);
* raises an owner alert (`provider_out_of_credit` event; the app shows "DeepSeek credit exhausted: top up to
  continue").

After a top-up the owner resumes with one action (`dcc provider resume <provider>` or the app's button; owner-only,
audited). Each supervisor then returns its parked tasks to READY.

Detection reads only the provider's error events in the run's own output (JSON lines whose type is "error" or that
carry an "error" object), never the agent's text, so a worker writing "insufficient balance" in code cannot trigger it.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

#: Provider error texts that mean "no credit left" (DeepSeek: HTTP 402 "Insufficient Balance").
OUT_OF_CREDIT = re.compile(r"insufficient[ _-]?(balance|credit|funds)|payment required|credit[ _-]?(is )?exhausted|"
                           r"out of credit|(?:status|code|http)\D{0,12}402\b", re.I)
LABELS = {"deepseek": "DeepSeek"}


def provider_of(model: str | None) -> str:
    return (model or "").split("/", 1)[0] if "/" in (model or "") else ""


def _error_texts(obj) -> list[str]:
    """The provider-error text of one output line (Kilo `{"type":"error", "error":{...}}`, ACP or OpenAI-style)."""
    if not isinstance(obj, dict):
        return []
    out = []
    err = obj.get("error")
    is_error = obj.get("type") == "error" or isinstance(err, dict)
    if not is_error:
        part = obj.get("part")
        if isinstance(part, dict) and isinstance(part.get("error"), dict):
            err, is_error = part["error"], True
    if not is_error:
        return []
    for e in (err, obj):
        if isinstance(e, dict):
            for k in ("name", "message", "code", "status", "statusCode", "type"):
                v = e.get(k)
                if isinstance(v, (str, int)) and str(v):
                    out.append(str(v))
            data = e.get("data")
            if isinstance(data, dict):
                for k in ("message", "statusCode", "responseBody"):
                    v = data.get(k)
                    if isinstance(v, (str, int)):
                        out.append(str(v)[:500])
        elif isinstance(e, str):
            out.append(e[:500])
    return out


def scan_text(text: str) -> str | None:
    """'out_of_credit: <short reason>' if a provider error line in `text` reports no credit, else None."""
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{") or "rror" not in line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        for t in _error_texts(obj):
            if t != "error" and (OUT_OF_CREDIT.search(t) or t.strip() == "402"):  # a bare status/code value
                return "out_of_credit: " + re.sub(r"\s+", " ", t)[:160]
    return None


def scan_log(path: str | Path, max_bytes: int = 256 * 1024) -> str | None:
    """Scan the end of a run's output for an out-of-credit provider error (the runner's own log)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return scan_text(f.read().decode("utf-8", "replace"))
    except OSError:
        return None


def _dir(root: Path) -> Path:
    return Path(root) / "provider-holds"


def hold(root: Path | None, provider: str) -> dict | None:
    if root is None or not provider:
        return None
    f = _dir(root) / f"{provider}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"provider": provider, "reason": "unreadable hold file (fail closed)"}


def holds(root: Path) -> list[dict]:
    d = _dir(root)
    return [hold(root, f.stem) for f in sorted(d.glob("*.json"))] if d.is_dir() else []


def set_hold(root: Path, provider: str, project: str, task: str, detail: str) -> dict:
    """Create the provider hold (the first refusal wins; later ones only add to the count)."""
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{provider}.json"
    rec = hold(root, provider) or {"provider": provider, "label": LABELS.get(provider, provider),
                                   "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                   "reason": "out_of_credit", "detail": detail[:200], "first": f"{project}/{task}",
                                   "message": f"{LABELS.get(provider, provider)} credit exhausted: top up to continue",
                                   "refusals": 0}
    rec["refusals"] = int(rec.get("refusals", 0)) + 1
    rec["last"] = f"{project}/{task}"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    tmp.replace(f)
    return rec


def release(root: Path, provider: str, reason: str) -> dict:
    """The owner's one action after a top-up (audited). Supervisors return their parked tasks to READY."""
    before = hold(root, provider)
    (_dir(root) / f"{provider}.json").unlink(missing_ok=True)
    rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "op": "resume", "provider": provider,
           "reason": reason[:300], "by": "owner", "was_held": before is not None,
           "since": (before or {}).get("since"), "refusals": (before or {}).get("refusals")}
    _dir(root).mkdir(parents=True, exist_ok=True)
    with open(_dir(root) / "audit.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec
