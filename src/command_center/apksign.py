"""CP13 (owner mandate SIGN 1, D192): automatic Android signing by NEXUS's own trusted code.

The supervisor (the owner's integrity level, never a worker) signs a built APK with the owner's debug key
(``~/.android/debug.keystore``), checks that the signed APK carries the owner's certificate, and writes
``<repo parent>/<repo name>-builds/<label>/<name>-signed.apk``. Delivery is refused (and the caller raises an owner
alert) when the certificate does not match. Each signing is logged with hashes and the certificate digest only.

The keystore never enters a worker's folder, environment or prompt: workers get their own ``ANDROID_USER_HOME``
(orch, D153) and the ``android_sign`` command refuses a worker. The debug keystore's passwords are Android's published
defaults ("android"); they are passed through the environment, never on a command line, and never logged.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

#: The owner's debug certificate: the full SHA-256 digest (the mandate recorded its prefix d4bcf96f; the full value
#: was read from the first NEXUS signing, 15 Dec 2026, and is pinned exactly).
OWNER_CERT_PREFIX = "d4bcf96fa9964e55bb4eafeb9e817417ded51e36be0c47c52b0b339f88151d4f"
_DIGEST_RE = re.compile(r"certificate SHA-256 digest:\s*([0-9a-f]{64})", re.IGNORECASE)
_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class SignError(Exception):
    """A signing step failed; the message is plain words for the owner (no secrets, no keystore contents)."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_apksigner(sdk: Path) -> Path:
    """The newest build-tools' apksigner.jar (run with java: no .bat, so no console window)."""
    tools = Path(sdk) / "build-tools"
    def key(p: Path):
        return tuple(int(x) if x.isdigit() else 0 for x in p.name.split("."))
    for d in sorted((p for p in tools.iterdir() if p.is_dir()), key=key, reverse=True) if tools.is_dir() else []:
        jar = d / "lib" / "apksigner.jar"
        if jar.is_file():
            return jar
    raise SignError("The Android SDK's apksigner was not found (build-tools).")


def output_path(repo: Path, label: str, apk: Path) -> Path:
    if not _LABEL_RE.match(label or ""):
        raise SignError("The build label may use letters, digits, dot, dash and underscore only.")
    repo = Path(repo)
    return repo.parent / f"{repo.name}-builds" / label / f"{Path(apk).stem}-signed.apk"


def resolve_apk(repo: Path, rel: str) -> Path:
    """The APK to sign: a path inside the project's repository, ending in .apk (never outside it)."""
    if not isinstance(rel, str) or not rel.lower().endswith(".apk") or Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise SignError("Give the APK as a path inside the project, ending in .apk.")
    p = (Path(repo) / rel).resolve()
    if Path(repo).resolve() not in p.parents or not p.is_file():
        raise SignError("That APK was not found inside the project.")
    return p


def cert_digest(java: Path, jar: Path, apk: Path, run=subprocess.run) -> str:
    r = run([str(java), "-jar", str(jar), "verify", "--print-certs", str(apk)], capture_output=True, text=True,
            timeout=120, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    m = _DIGEST_RE.search((r.stdout or "") + (r.stderr or ""))
    if r.returncode != 0 or not m:
        raise SignError("The signed APK could not be verified.")
    return m.group(1).lower()


def sign(apk: Path, out: Path, *, java: Path, jar: Path, keystore: Path, run=subprocess.run,
         expected_prefix: str = OWNER_CERT_PREFIX) -> dict:
    """Sign `apk` into `out` with the owner's debug key and check the certificate. Returns the log record."""
    if not Path(keystore).is_file():
        raise SignError("The owner's debug keystore is missing.")
    out.parent.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["NEXUS_KS_PASS"] = "android"  # Android's published debug-keystore default, not a secret; never logged
    tmp = out.with_suffix(".tmp.apk")
    r = run([str(java), "-jar", str(jar), "sign", "--ks", str(keystore), "--ks-pass", "env:NEXUS_KS_PASS",
             "--ks-key-alias", "androiddebugkey", "--key-pass", "env:NEXUS_KS_PASS", "--out", str(tmp), str(apk)],
            capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise SignError("Signing failed (apksigner).")
    digest = cert_digest(java, jar, tmp, run)
    rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "input": Path(apk).name,
           "input_sha256": sha256(apk), "cert_sha256": digest, "ok": digest.startswith(expected_prefix)}
    if not rec["ok"]:
        tmp.unlink(missing_ok=True)
        rec["refused"] = "the signed APK does not carry the owner's certificate"
        return rec
    os.replace(tmp, out)
    rec.update(output=str(out), output_sha256=sha256(out))
    return rec


def log(root: Path, rec: dict) -> None:
    d = Path(root) / "signing"
    d.mkdir(parents=True, exist_ok=True)
    with (d / "signing.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
