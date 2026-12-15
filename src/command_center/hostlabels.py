"""D154 (owner mandate RESUME 4 and 7): host folders Low-integrity processes must not read.

* **Protected roots** of the owner's protected-locations lists (D152): another project's client data. NEXUS's
  in-process guard refuses them by name; this adds the OS boundary for Low workers.
* **Android device tools** `~/Android/platform-tools` (adb, fastboot) and `~/Android/emulator`: Low workers can then
  neither read nor execute them (H1.2 finding: adb by full path ran at Low).

Each folder gets a Medium no-write-up + no-read-up + no-execute-up label, inherited by its contents
(`S:(ML;OICI;NWNRNX;;;ME)`; found in testing: no-read-up alone still let a Low process execute adb.exe). The owner's own Medium processes (and other projects' tools) are unaffected. The keeper applies the labels
at its start and every 5 minutes, so roots added to a list later, and folders the Android SDK Manager replaces on an
update, are labelled again; a folder that cannot be labelled raises an owner alert.

Paths are never printed or recorded: the rollback manifest (`<data root>/security/hostlabels.json`) is keyed by a
SHA-256 of the normalized path, and reports carry counts only.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

LABEL = "S:(ML;OICI;NWNRNX;;;ME)"  # no-read-up does not stop execution: no-execute-up (NX) too (D154 finding)
GROUPS = ("protected-roots", "android")


def _key(p: Path) -> str:
    import protected_lists
    return hashlib.sha256(protected_lists.norm(str(p)).encode("utf-8")).hexdigest()


def has_nr(label: str) -> bool:
    """True when an SDDL label carries no-read-up at Medium or higher."""
    inner = label.split("(", 1)[1] if "(" in label else ""
    parts = inner.rstrip(")").split(";")
    return len(parts) >= 6 and "NR" in parts[2] and parts[5].startswith(("ME", "HI", "SI"))


def targets(group: str, data_root: Path | None, home: Path | None = None) -> list[Path]:
    """Existing folders of a group (never printed)."""
    if group == "android":
        h = Path(home or os.environ.get("USERPROFILE") or Path.home())
        return [p for p in (h / "Android" / "platform-tools", h / "Android" / "emulator") if p.is_dir()]
    if group == "protected-roots":
        import protected_lists
        srcs = protected_lists.sources(data_root)
        if not srcs:
            return []
        out = []
        for p in srcs:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            for r in data.get("roots") or []:
                if isinstance(r, str) and r.strip() and not r.startswith("<"):
                    q = Path(os.path.expandvars(os.path.expanduser(r)))
                    if q.is_dir():
                        out.append(q)
        return out
    raise ValueError(f"unknown label group {group!r}")


def _manifest(data_root: Path) -> Path:
    return Path(data_root) / "security" / "hostlabels.json"


def ensure(group: str, data_root: Path, home: Path | None = None) -> dict:
    """Label every target of a group that is not yet no-read-up. Counts only: checked, already, applied, failed."""
    import lowil
    mf = _manifest(data_root)
    try:
        man = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    except (OSError, ValueError):
        man = {}
    entries = man.setdefault(group, {})
    counts = {"checked": 0, "already": 0, "applied": 0, "failed": 0}
    for p in targets(group, data_root, home):
        counts["checked"] += 1
        try:
            cur = lowil.label_of(p)
            if has_nr(cur):
                counts["already"] += 1
                continue
            entries.setdefault(_key(p), {"previous": cur, "applied_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                                        time.gmtime())})
            mf.parent.mkdir(parents=True, exist_ok=True)
            tmp = mf.with_suffix(".tmp")
            tmp.write_text(json.dumps(man, indent=1), encoding="utf-8")
            os.replace(tmp, mf)                       # the previous label is recorded before any change
            lowil.set_sddl_label(p, LABEL)
            counts["applied"] += 1
        except OSError:
            counts["failed"] += 1
    return counts


def rollback(group: str, data_root: Path, home: Path | None = None) -> dict:
    """Restore the recorded previous labels of a group's current targets."""
    import lowil
    mf = _manifest(data_root)
    man = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    entries = man.get(group, {})
    restored = 0
    for p in targets(group, data_root, home):
        e = entries.pop(_key(p), None)
        if e is not None:
            lowil.set_sddl_label(p, e["previous"] or "S:")
            restored += 1
    mf.parent.mkdir(parents=True, exist_ok=True)
    mf.write_text(json.dumps(man, indent=1), encoding="utf-8")
    return {"restored": restored}


def keeper_pass(data_root: Path) -> dict:
    """The keeper's periodic pass: label both groups; raise or clear an owner alert per group."""
    import alerts
    out = {}
    for g in GROUPS:
        try:
            c = ensure(g, data_root)
        except (OSError, ValueError) as exc:
            c = {"checked": 0, "already": 0, "applied": 0, "failed": 1, "error": type(exc).__name__}
        out[g] = c
        if c["failed"]:
            alerts.raise_alert(data_root, f"labels-{g}", f"A Low-integrity read protection ({g}) could not be applied "
                                                          f"to {c['failed']} folder(s); NEXUS keeps retrying (D154).",
                               severity="action")
        else:
            alerts.clear(data_root, f"labels-{g}")
    return out
