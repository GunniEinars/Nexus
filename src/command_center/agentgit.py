"""Agent-only copy of the owner's Git for Windows (owner mandate SECDEC §3; D79; research/mode1-blockers.md A.3–A.5).

Why: Git Bash (msys2) cannot run at Low integrity from the owner's installation, because the owner's Medium msys
processes own its namespace (N5). A complete copy at another path gets its own namespace, so Low agents can run bash and
git hooks without touching the owner's Medium msys state.

Rules:
- **One protected shared copy per Git version**, not one per worker:
  `%USERPROFILE%\\.nexus-tools\\git\\<version>\\`. It is outside `%LOCALAPPDATA%` (Store-Python write virtualization,
  D18) and outside the labelled data root.
- **Protected:** labelled Medium no-write-up (OICI). Low agents can read and execute but cannot modify or trojan it.
  The owner can (Medium).
- **Verified:**
  - Authenticode signatures of the key executables in the source;
  - the exact version (`git --version`);
  - `LICENSE.txt` present (GPLv2: a private verbatim copy is permitted; no distribution);
  - a SHA-256 manifest of every source file, and the copy byte-identical to it.
- **Never run at Medium:** its msys namespace is created by Low agents and is Low-writable (research A.4.4). The
  supervisor and safe integration keep using the owner's own git.
- The owner's installation is only read, never modified.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import lowil

KEY_FILES = ("cmd/git.exe", "mingw64/bin/git.exe", "usr/bin/bash.exe", "usr/bin/sh.exe", "bin/bash.exe",
             "usr/bin/msys-2.0.dll", "git-bash.exe")
SIGNED = ("cmd/git.exe", "mingw64/bin/git.exe", "usr/bin/bash.exe", "git-bash.exe")
MANIFEST = "nexus-agent-git.json"



def _replace_retry(src, dst) -> None:
    """os.replace with a bounded retry: a scanner or a just-finished process can briefly hold a handle (D9)."""
    import time as _t
    for i in range(50):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == 49:
                raise
            _t.sleep(0.1 * (1 + i // 10))

def tools_root() -> Path:
    return Path.home() / ".nexus-tools" / "git"


def owner_git_root() -> Path:
    """Host-independent discovery of the owner's Git for Windows root from the git on PATH."""
    git = Path(lowil.resolve_exe("git")).resolve()
    for root in (git.parent.parent, git.parent.parent.parent):
        if (root / "usr" / "bin" / "msys-2.0.dll").is_file() and (root / "cmd" / "git.exe").is_file():
            return root
    raise FileNotFoundError(f"no Git for Windows installation found around {git}")


def version_of(root: Path) -> str:
    out = subprocess.run([str(root / "cmd" / "git.exe"), "--version"], capture_output=True, text=True,
                         creationflags=0x08000000, timeout=60).stdout.strip()
    v = out.replace("git version", "").strip()
    if not v or any(c in v for c in "/\\:*?\"<>| "):
        raise RuntimeError(f"unexpected git version output: {out!r}")
    return v


def signatures(root: Path) -> dict:
    """Authenticode status and signer of the key executables (PowerShell Get-AuthenticodeSignature)."""
    ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    files = ",".join("'" + str(root / f).replace("'", "''") + "'" for f in SIGNED)
    cmd = (f"@({files}) | ForEach-Object {{ $s = Get-AuthenticodeSignature -LiteralPath $_; "
           "[pscustomobject]@{ file = $_; status = [string]$s.Status; "
           "subject = [string]$s.SignerCertificate.Subject; thumbprint = [string]$s.SignerCertificate.Thumbprint } }"
           " | ConvertTo-Json -Compress")
    r = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True,
                       creationflags=0x08000000, timeout=120)
    data = json.loads(r.stdout or "[]")
    data = data if isinstance(data, list) else [data]
    return {str(Path(d["file"]).relative_to(root)).replace("\\", "/"): {k: d[k] for k in ("status", "subject",
                                                                                      "thumbprint")} for d in data}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_of(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink() and p.name != MANIFEST:
            out[str(p.relative_to(root)).replace("\\", "/")] = _sha256(p)
    return out


def check_source(root: Path) -> dict:
    sig = signatures(root)
    bad = {f: s for f, s in sig.items() if s["status"] != "Valid"}
    if bad or len(sig) != len(SIGNED):
        raise RuntimeError(f"source authenticity check failed: {bad or sig}")
    subjects = {s["subject"] for s in sig.values()}
    if len(subjects) != 1:
        raise RuntimeError(f"key executables signed by different subjects: {subjects}")
    if not (root / "LICENSE.txt").is_file():
        raise RuntimeError("LICENSE.txt missing from the source installation")
    return {"signatures": sig, "signer": subjects.pop()}


def provision(source: Path | None = None, dest_root: Path | None = None) -> dict:
    """Verify the owner's installation, copy it to <dest_root>/<version> (once per version), verify the copy,
    label it Medium no-write-up and record the manifest. Idempotent: an existing verified copy is reused."""
    src = Path(source) if source else owner_git_root()
    version = version_of(src)
    dest_root = Path(dest_root) if dest_root else tools_root()
    dest = dest_root / version
    if dest.exists():
        v = verify(dest, full=True)
        if v["ok"]:
            return {"dest": str(dest), "version": version, "reused": True}
        raise RuntimeError(f"{dest} exists but does not verify ({v['problems'][:5]}); remove it and provision again")
    auth = check_source(src)
    t0 = time.time()
    src_manifest = manifest_of(src)
    stage = dest_root / f".staging-{version}-{os.getpid()}"
    if stage.exists():
        shutil.rmtree(stage)
    dest_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, stage, symlinks=False)
    copied = manifest_of(stage)
    if copied != src_manifest:
        diff = sorted(set(copied.items()) ^ set(src_manifest.items()))[:5]
        shutil.rmtree(stage, ignore_errors=True)
        raise RuntimeError(f"copy differs from the source manifest: {diff}")
    record = {"version": version, "source": str(src), "provisioned_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                                         time.gmtime()),
              "signer": auth["signer"], "signatures": auth["signatures"], "files": len(copied),
              "key_files": {k: copied[k] for k in KEY_FILES if k in copied}, "manifest": copied,
              "licence": "GPLv2 (LICENSE.txt and usr/share/licenses copied verbatim); private copy, no distribution"}
    (stage / MANIFEST).write_text(json.dumps(record, indent=1), encoding="utf-8")
    _replace_retry(stage, dest)
    lowil.set_label(dest, "ME", no_read_up=False, no_write_up=True)  # Low: read + execute, never write
    return {"dest": str(dest), "version": version, "reused": False, "files": len(copied),
            "seconds": round(time.time() - t0, 1), "signer": auth["signer"]}


def verify(dest: Path, full: bool = False) -> dict:
    """Quick check (key files) for every launch; `full` re-hashes every file against the manifest."""
    dest = Path(dest)
    problems = []
    try:
        rec = json.loads((dest / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "problems": [f"manifest unreadable: {exc}"]}
    lab = lowil.label_of(dest)
    if "NW" not in lab or ";ME)" not in lab:
        problems.append(f"destination not labelled Medium no-write-up: {lab!r}")
    files = rec["manifest"] if full else rec["key_files"]
    for rel, digest in files.items():
        p = dest / rel
        if not p.is_file():
            problems.append(f"missing: {rel}")
        elif _sha256(p) != digest:
            problems.append(f"modified: {rel}")
    if full:
        extra = set(manifest_of(dest)) - set(rec["manifest"])
        problems += [f"unexpected file: {x}" for x in sorted(extra)[:20]]
    return {"ok": not problems, "problems": problems, "version": rec.get("version"), "checked": len(files)}


def current(dest_root: Path | None = None, cfg: dict | None = None) -> Path | None:
    """The copy to use: owner-configured `agent_git_root`, else the copy matching the owner's Git version."""
    if cfg and cfg.get("agent_git_root"):
        return Path(cfg["agent_git_root"])
    try:
        d = (Path(dest_root) if dest_root else tools_root()) / version_of(owner_git_root())
    except (FileNotFoundError, RuntimeError, OSError, subprocess.SubprocessError):
        return None
    return d if (d / MANIFEST).is_file() else None


def prune(keep: str, dest_root: Path | None = None) -> list[str]:
    """Remove copies of other versions (after an update). Never touches the owner's installation."""
    root = Path(dest_root) if dest_root else tools_root()
    removed = []
    for d in root.iterdir() if root.is_dir() else []:
        if d.is_dir() and d.name != keep and (d / MANIFEST).is_file():
            lowil.clear_label(d)
            shutil.rmtree(d)
            removed.append(d.name)
    return removed
