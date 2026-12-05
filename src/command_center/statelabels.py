"""Supervisor-state labelling migration (security Mode 1; owner mandates SEC/ISO; D73/D75).

Unlabelled files already carry an implicit Medium no-write-up label, so Low-integrity agents cannot WRITE them. What
Mode 1 adds is **no-read-up** on secrets and authoritative state: the API token, remote/host key blobs, global and
project owner configuration, the cross-project slots and every project's state directory (store, tasks, config,
holds, audit). Directories get inheritable labels (OICI), so files created later (including os.replace temp files)
inherit the protection.

Procedure (never on live state before it passed on a scratch root; docs/security/STATE_LABELLING.md):
  plan      -> the existing protected paths and their current labels
  apply     -> write a manifest of the previous labels, then label every protected path Medium NWNR
  verify    -> a Low-integrity probe must be denied reading every protected path; the Medium owner keeps access
  rollback  -> restore every label recorded in the manifest (no label -> label removed)

Windows only. No administrator rights: the owner may label their own objects at or below Medium.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import lowil

MANIFEST = ".nexus-labels.json"
PROTECTED_GLOBS = ("api", "remote", "host.json", "config.json", "slots", "projects/*/state",
                   "projects/*/command_center.json",
                   "state", "command_center.json")  # a single-project root (ADCC_CONFIG layout)
MODE1_LABEL = "S:(ML;OICI;NWNR;;;ME)"


def plan(root: str | os.PathLike) -> list[dict]:
    root = Path(root)
    out = []
    for g in PROTECTED_GLOBS:
        for p in sorted(root.glob(g)):
            out.append({"path": str(p.relative_to(root)).replace("\\", "/"), "dir": p.is_dir(),
                        "label": lowil.label_of(p)})
    return out


def apply(root: str | os.PathLike) -> dict:
    """Label every protected path; the previous labels go to <root>/.nexus-labels.json first (rollback source).
    Refuses when a manifest already exists (an earlier apply that was not rolled back)."""
    root = Path(root)
    mf = root / MANIFEST
    if mf.exists():
        raise RuntimeError(f"{mf} exists: labels were applied before; verify or roll back first")
    items = plan(root)
    data = {"applied_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "label": MODE1_LABEL, "items": items}
    tmp = mf.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, mf)
    done = []
    try:
        for it in items:
            lowil.set_label(root / it["path"], "ME", no_read_up=True, no_write_up=True)
            done.append(it["path"])
    except BaseException:
        _restore(root, [i for i in items if i["path"] in done])
        mf.unlink(missing_ok=True)
        raise
    return {"labelled": done, "manifest": str(mf)}


def _restore(root: Path, items: list[dict]) -> list[str]:
    restored = []
    for it in items:
        p = root / it["path"]
        if not p.exists():
            continue
        lowil.clear_label(p) if not it["label"] else lowil.set_sddl_label(p, it["label"])
        restored.append(it["path"])
    return restored


def rollback(root: str | os.PathLike) -> dict:
    root = Path(root)
    mf = root / MANIFEST
    if not mf.exists():
        raise RuntimeError(f"no manifest at {mf}: nothing to roll back")
    data = json.loads(mf.read_text(encoding="utf-8"))
    restored = _restore(root, data["items"])
    mf.unlink()
    return {"restored": restored}


_PROBE = r'''
import json, os, sys
out = {}
for p in sys.argv[1:]:
    try:
        if os.path.isdir(p):
            names = os.listdir(p)
            out[p] = "listed"
        else:
            with open(p, "rb") as f:
                f.read(1)
            out[p] = "read"
    except OSError as exc:
        out[p] = "denied:" + type(exc).__name__
print(json.dumps(out))
'''


def verify(root: str | os.PathLike, scratch: str | os.PathLike) -> dict:
    """A Low process tries to read/list every protected path (and one file inside each protected directory).
    `scratch` is a folder the probe may use (it is labelled Low). Returns {"exposed": [...], "results": {...}}."""
    root, scratch = Path(root), Path(scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    lowil.set_label(scratch, "LW", no_write_up=True)
    targets = []
    for it in plan(root):
        p = root / it["path"]
        targets.append(str(p))
        if p.is_dir():
            f = next((c for c in p.rglob("*") if c.is_file()), None)
            if f:
                targets.append(str(f))
    probe = scratch / "probe_read.py"
    probe.write_text(_PROBE, encoding="utf-8")
    out = scratch / "probe_read.json"
    with open(out, "w", encoding="utf-8") as f:
        p = lowil.spawn_low([sys.executable, str(probe), *targets], cwd=str(scratch), env=dict(os.environ), stdout=f)
        try:
            p.wait(120)
        finally:
            p.close()
    results = json.loads(out.read_text(encoding="utf-8") or "{}")
    exposed = [t for t in targets if not str(results.get(t, "")).startswith("denied")]
    return {"exposed": exposed, "results": results, "checked": len(targets)}
