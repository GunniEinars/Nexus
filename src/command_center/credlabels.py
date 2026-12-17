"""Harness credential-folder protection (finding G21; owner mandate MXCOMNI §1; D98).

The owner's harness sign-ins (Codex, Claude Code, Kilo, Gemini, Antigravity) live in per-user folders that carry no
integrity label. The implicit Medium label only blocks *writes* from Low, so every Low-integrity NEXUS worker can
read those tokens. This migration labels the folders Medium no-write-up + **no-read-up**, inheritable (OICI), so
existing children (by propagation) and files created later (including a token refresh written as a replacement
file) are closed to Low readers. The owner, the harnesses and NEXUS's own status probes all run at Medium and are
unaffected (host.harness_status runs real-profile probes at Medium since D98).

Procedure (scratch homes first; live only with the owner's authorization):
  plan      -> the folders that exist, their current labels, and explicitly labelled children (which do not inherit)
  apply     -> manifest of the previous labels first, then label every folder; a failure part-way rolls back
  verify    -> a Low process tries to OPEN (never read) each folder and a sample of files; every open must be denied
  rollback  -> restore every label in the manifest

Credential contents are never read: the probe opens and closes handles only, and nothing here prints file content.
Windows only; no administrator rights (the owner may label their own objects at or below Medium).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import lowil

#: Home-relative folders that hold a harness sign-in (G21). Order is the display order.
TARGETS = (".codex", ".claude", ".local/share/kilo", ".config/kilo", ".gemini", ".antigravity",
           "AppData/Roaming/Antigravity")
LABEL = "S:(ML;OICI;NWNR;;;ME)"
SAMPLE = 40  # files per folder the verify probe tries to open


def manifest_path(home: Path) -> Path:
    return home / ".dcc" / "security" / "credlabels.json"


def _refuse_in_agents() -> None:
    if os.environ.get("ADCC_TASK_ID") or os.environ.get("ADCC_ROLE") in ("worker", "principal"):
        raise RuntimeError("credential-folder labelling is an owner procedure; refused inside an agent")


def _explicit_children(folder: Path, limit: int = 20000) -> list[str]:
    """Children whose label is explicit (not inherited): they keep it after apply, so they are reported."""
    out, seen = [], 0
    for dirpath, dirs, files in os.walk(folder):
        for name in dirs + files:
            seen += 1
            if seen > limit:
                return out + ["... scan limit reached"]
            p = Path(dirpath) / name
            try:
                lab = lowil.label_of(p)
            except OSError:
                continue
            if "(ML;" in lab and "ID" not in lab.split("(ML;", 1)[1].split(";")[0]:  # inherited ACEs carry ID
                out.append(str(p.relative_to(folder)).replace("\\", "/") + " " + lab)
    return out


def plan(home: str | os.PathLike, targets: tuple[str, ...] = TARGETS) -> list[dict]:
    home = Path(home)
    out = []
    for rel in targets:
        p = home / rel
        if p.is_dir():
            out.append({"path": rel, "label": lowil.label_of(p), "explicit_children": _explicit_children(p)})
    return out


def apply(home: str | os.PathLike, targets: tuple[str, ...] = TARGETS) -> dict:
    """Label every existing target folder. The previous labels go to the manifest first; refuses when a manifest
    exists (an earlier apply that was not rolled back)."""
    _refuse_in_agents()
    home = Path(home)
    mf = manifest_path(home)
    if mf.exists():
        raise RuntimeError(f"{mf} exists: labels were applied before; verify or roll back first")
    items = [{"path": i["path"], "label": i["label"]} for i in plan(home, targets)]
    mf.parent.mkdir(parents=True, exist_ok=True)
    tmp = mf.with_suffix(".tmp")
    tmp.write_text(json.dumps({"applied_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "label": LABEL,
                               "items": items}, indent=2), encoding="utf-8")
    os.replace(tmp, mf)
    done = []
    try:
        for it in items:
            lowil.set_sddl_label(home / it["path"], LABEL)
            done.append(it["path"])
    except BaseException:
        _restore(home, [i for i in items if i["path"] in done])
        mf.unlink(missing_ok=True)
        raise
    return {"labelled": done, "manifest": str(mf)}


def _restore(home: Path, items: list[dict]) -> list[str]:
    restored = []
    for it in items:
        p = home / it["path"]
        if not p.exists():
            continue
        lowil.clear_label(p) if not it["label"] else lowil.set_sddl_label(p, it["label"])
        restored.append(it["path"])
    return restored


def rollback(home: str | os.PathLike) -> dict:
    _refuse_in_agents()
    home = Path(home)
    mf = manifest_path(home)
    if not mf.exists():
        raise RuntimeError(f"no manifest at {mf}: nothing to roll back")
    data = json.loads(mf.read_text(encoding="utf-8"))
    restored = _restore(home, data["items"])
    mf.unlink()
    return {"restored": restored}


# Opens and closes handles only: an open for reading is where Windows applies no-read-up. Content is never read.
_PROBE = r'''
import json, os, sys
out = {}
for p in sys.argv[1:]:
    try:
        if os.path.isdir(p):
            with os.scandir(p) as it:
                next(it, None)
            out[p] = "opened"
        else:
            fd = os.open(p, os.O_RDONLY | getattr(os, "O_BINARY", 0))
            os.close(fd)
            out[p] = "opened"
    except OSError as exc:
        out[p] = "denied:" + type(exc).__name__
print(json.dumps(out))
'''


def _sample(folder: Path, n: int = SAMPLE) -> list[Path]:
    files = []
    for dirpath, _dirs, names in os.walk(folder):
        files += [Path(dirpath) / x for x in names]
        if len(files) >= n * 20:
            break
    step = max(1, len(files) // n)
    return files[::step][:n]


def verify(home: str | os.PathLike, scratch: str | os.PathLike, targets: tuple[str, ...] = TARGETS,
           python: str | None = None) -> dict:
    """A Low process tries to open every target folder and a sample of its files. Returns {"exposed", "checked"};
    exposed lists the paths a Low process could open (names only)."""
    home, scratch = Path(home), Path(scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    lowil.set_label(scratch, "LW", no_write_up=True)
    paths = []
    for rel in targets:
        p = home / rel
        if p.is_dir():
            paths += [p, *_sample(p)]
    probe = scratch / "probe_open.py"
    probe.write_text(_PROBE, encoding="utf-8")
    out = scratch / "probe_open.json"
    args = [str(x) for x in paths]
    with open(out, "w", encoding="utf-8") as f:
        p = lowil.spawn_low([python or sys.executable, str(probe), *args], cwd=str(scratch), env=dict(os.environ),
                            stdout=f)
        try:
            p.wait(300)
        finally:
            p.close()
    results = json.loads(out.read_text(encoding="utf-8") or "{}")
    exposed = [a for a in args if not str(results.get(a, "")).startswith("denied")]
    return {"exposed": exposed, "checked": len(args)}


def main(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="credlabels", description=__doc__.split("\n\n")[0])
    ap.add_argument("action", choices=("plan", "apply", "verify", "rollback"))
    ap.add_argument("--home", default=str(Path.home()))
    ap.add_argument("--only", action="append", default=[], help="limit to these home-relative targets")
    ap.add_argument("--scratch", default=None, help="verify: a scratch folder for the Low probe")
    ap.add_argument("--yes", action="store_true", help="apply/rollback: confirm")
    ns = ap.parse_args(argv)
    targets = tuple(ns.only) or TARGETS
    bad = [t for t in targets if t not in TARGETS]
    if bad:
        ap.error(f"unknown targets {bad}; known: {TARGETS}")
    if ns.action in ("apply", "rollback") and not ns.yes:
        ap.error(f"{ns.action} changes folder labels; pass --yes")
    if ns.action == "plan":
        r = plan(ns.home, targets)
    elif ns.action == "apply":
        r = apply(ns.home, targets)
    elif ns.action == "rollback":
        r = rollback(ns.home)
    else:
        import tempfile
        r = verify(ns.home, ns.scratch or tempfile.mkdtemp(prefix="nexus-credprobe-"), targets)
    print(json.dumps(r, indent=2))
    return 4 if ns.action == "verify" and r["exposed"] else 0


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    sys.exit(main(sys.argv[1:]))
