"""Dedicated, non-packaged CPython runtime for NEXUS-managed execution (owner mandates N6R §2 and PYRT; D83;
docs/security/research/python-runtime.md).

Why: the Microsoft Store Python is a packaged app, so starting it from a normal process inside a job lands it in its
package's job (finding N6). The official python.org Windows runtime zip is plain Win32, with no package identity.

Layout (one protected copy per version, mirroring agentgit):
- `%USERPROFILE%\\.nexus-tools\\python\\<version>\\`: the runtime, with `nexus-agent-python.json` holding provenance,
  licence, signatures and the per-file SHA-256 manifest;
- `%USERPROFILE%\\.nexus-tools\\python\\<version>-test\\`: a site directory holding the hash-pinned pytest
  dependencies, used through `PYTHONPATH` with the BASE interpreter. It is deliberately not a venv: a Windows venv's
  `python.exe` is a redirector that starts the base interpreter as a child, which breaks pid-based ownership (jobs,
  supervisor readiness, broker caller identity; found in qualification).

Both are labelled Medium no-write-up: Low agents can read and execute them but not modify them. The standard library
is pre-compiled, so nothing needs to write there at run time.

Provenance chain, checked at provision time, never from transcribed values:
1. the python.org release page (HTTPS) lists the SHA-256 of `windows-<ver>.json`;
2. `windows-<ver>.json` is Sigstore-verified (sigstore_min) against the publisher identity in python.org's Sigstore
   table;
3. that manifest, and also `index-windows.json`, list the SHA-256 of `python-<ver>-amd64.zip`;
4. the extracted PE files must be Authenticode-valid and signed by the Python Software Foundation or by Microsoft
   (the C runtime). Unsigned files are allowed only for pip's vendored distlib launcher stubs, which are covered by
   the zip hash.

No registry, PATH or Store Python change. No automatic updates: a new version is provisioned only on the owner's
command and adopted only after qualification.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import lowil

MANIFEST = "nexus-agent-python.json"
PYORG = "https://www.python.org"
TRUST_ROOT_URL = "https://raw.githubusercontent.com/sigstore/root-signing/main/targets/trusted_root.json"
UNSIGNED_ALLOWED = re.compile(r"^Lib/site-packages/pip/_vendor/distlib/[tw](32|64|64-arm)\.exe$")
# pytest and its Windows dependencies, pinned to the versions NEXUS's suite uses; hashes come from PyPI at fetch time
TEST_DEPS = {"pytest": "9.1.1", "pluggy": "1.6.0", "iniconfig": "2.3.1", "packaging": "25.0", "pygments": "2.21.0",
             "colorama": "0.4.6"}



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
    return Path.home() / ".nexus-tools" / "python"


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sigstore_identity(major_minor: str) -> tuple[str, str]:
    """The release manager identity and OIDC issuer for a series, read from python.org's Sigstore table."""
    page = _get(PYORG + "/downloads/metadata/sigstore/").decode("utf-8", "replace")
    for row in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if cells and cells[0] == major_minor and len(cells) >= 4:
            return cells[2], cells[3]
    raise RuntimeError(f"no Sigstore identity listed for Python {major_minor}")


def fetch_and_verify(version: str, dl: Path) -> dict:
    """Download the release files into `dl` and verify the provenance chain. Returns the evidence record."""
    import sigstore_min
    dl.mkdir(parents=True, exist_ok=True)
    base = f"{PYORG}/ftp/python/{version}/"
    names = {"zip": f"python-{version}-amd64.zip", "sbom": f"python-{version}-amd64.zip.spdx.json",
             "manifest": f"windows-{version}.json", "bundle": f"windows-{version}.json.sigstore"}
    data = {}
    for key, name in names.items():
        p = dl / name
        if not p.exists():
            p.write_bytes(_get(base + name))
        data[key] = p.read_bytes()
    index = _get(PYORG + "/ftp/python/index-windows.json")
    trust = _get(TRUST_ROOT_URL)
    (dl / "index-windows.json").write_bytes(index)
    (dl / "trusted_root.json").write_bytes(trust)
    page = _get(f"{PYORG}/downloads/release/python-{version.replace('.', '')}/").decode("utf-8", "replace")
    flat = re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", page))
    man_sha = _sha(data["manifest"])
    if man_sha not in flat:
        raise RuntimeError("the release page does not list the SHA-256 of the downloaded manifest")
    ident, issuer = sigstore_identity(".".join(version.split(".")[:2]))
    sig = sigstore_min.verify_bundle(data["manifest"], json.loads(data["bundle"]), json.loads(trust), ident, issuer)
    zip_sha = _sha(data["zip"])

    def entry(doc: dict) -> dict | None:
        return next((v for v in doc.get("versions", []) if v.get("id") == "pythoncore-" + ".".join(version.split(".")[:2]) + "-64"
                     and v.get("sort-version") == version), None)
    m_entry, i_entry = entry(json.loads(data["manifest"])), entry(json.loads(index))
    for label, e in (("windows manifest", m_entry), ("index-windows.json", i_entry)):
        if not e or e.get("hash", {}).get("sha256", "").lower() != zip_sha or not e.get("url", "").endswith(names["zip"]):
            raise RuntimeError(f"{label} does not list the downloaded zip's SHA-256")
    return {"version": version, "zip": names["zip"], "zip_sha256": zip_sha, "zip_url": base + names["zip"],
            "manifest_sha256": man_sha, "release_page_lists_manifest": True, "sigstore": sig,
            "index_lists_zip": True, "trusted_root_sha256": _sha(trust), "sbom_sha256": _sha(data["sbom"])}


def _signatures(paths: list[Path]) -> dict[str, dict]:
    ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    tmp = Path(os.environ.get("TEMP", ".")) / f"nexus-pe-{os.getpid()}.txt"
    tmp.write_text("\n".join(str(p) for p in paths), encoding="utf-8")
    cmd = (f"Get-Content -LiteralPath '{tmp}' | ForEach-Object {{ $s = Get-AuthenticodeSignature -LiteralPath $_; "
           "[pscustomobject]@{ f = [string]$_; s = [string]$s.Status; c = [string]$s.SignerCertificate.Subject } } | ConvertTo-Json -Compress")
    try:
        out = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True,
                             creationflags=0x08000000, timeout=600).stdout
    finally:
        tmp.unlink(missing_ok=True)
    data = json.loads(out or "[]")
    return {d["f"]: {"status": d["s"], "subject": d["c"]} for d in (data if isinstance(data, list) else [data])}


def check_binaries(root: Path) -> dict:
    pe = [p for p in root.rglob("*") if p.suffix.lower() in (".exe", ".dll", ".pyd") and p.is_file()]
    sigs = _signatures(pe)
    counts, problems = {}, []
    for p in pe:
        rel = p.relative_to(root).as_posix()
        s = sigs.get(str(p), {"status": "missing", "subject": ""})
        signer = re.sub(r",.*", "", s["subject"])
        key = f"{s['status']} {signer}".strip()
        counts[key] = counts.get(key, 0) + 1
        if s["status"] == "Valid" and signer in ("CN=Python Software Foundation", "CN=Microsoft Windows",
                                                 "CN=Microsoft Corporation"):
            continue
        if s["status"] == "NotSigned" and UNSIGNED_ALLOWED.match(rel):
            continue
        problems.append(f"{rel}: {key}")
    if problems:
        raise RuntimeError(f"binary signature check failed: {problems[:5]}")
    return counts


def manifest_of(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and p.name != MANIFEST}


def provision(version: str, dl: Path, dest_root: Path | None = None) -> dict:
    """Verify, extract, check binaries, pre-compile, record and protect one runtime version."""
    dest_root = Path(dest_root) if dest_root else tools_root()
    dest = dest_root / version
    if dest.exists():
        v = verify(dest, full=True)
        if v["ok"]:
            return {"dest": str(dest), "reused": True}
        raise RuntimeError(f"{dest} exists but does not verify: {v['problems'][:5]}")
    evidence = fetch_and_verify(version, dl)
    stage = dest_root / f".staging-{version}-{os.getpid()}"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    with zipfile.ZipFile(dl / evidence["zip"]) as z:
        for n in z.namelist():
            parts = n.replace("\\", "/").split("/")
            if n.startswith(("/", "\\")) or ".." in parts or ":" in n:
                raise RuntimeError(f"unsafe path in the zip: {n!r}")
        z.extractall(stage)
    signers = check_binaries(stage)
    exe = stage / "python.exe"
    subprocess.run([str(exe), "-E", "-s", "-m", "compileall", "-q", "-j", "0", str(stage / "Lib")],
                   capture_output=True, creationflags=0x08000000, timeout=1800)  # pre-compiled: no writes at run time
    ver_out = subprocess.run([str(exe), "-E", "-c", "import sys; print(sys.version)"], capture_output=True, text=True,
                             creationflags=0x08000000).stdout.strip()
    if not ver_out.startswith(version):
        raise RuntimeError(f"extracted interpreter reports {ver_out!r}, expected {version}")
    files = manifest_of(stage)
    record = {**evidence, "provisioned_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sys_version": ver_out,
              "binary_signers": signers, "licence": "PSF License Version 2 (LICENSE.txt, copied verbatim); bundled "
              "components under their own licences listed there; private use, no distribution",
              "key_files": {k: files[k] for k in ("python.exe", f"python{version.split('.')[0]}{version.split('.')[1]}.dll",
                                                  "python3.dll") if k in files},
              "files": len(files), "manifest": files}
    (stage / MANIFEST).write_text(json.dumps(record, indent=1), encoding="utf-8")
    _replace_retry(stage, dest)
    lowil.set_label(dest, "ME", no_read_up=False, no_write_up=True)
    return {"dest": str(dest), "reused": False, "files": len(files), "signers": signers, "sigstore": evidence["sigstore"]}


def fetch_test_wheels(dl: Path) -> dict[str, dict]:
    """Download the pinned pytest wheels from PyPI, each verified against the SHA-256 PyPI publishes for it."""
    out = {}
    for name, ver in TEST_DEPS.items():
        meta = json.loads(_get(f"https://pypi.org/pypi/{name}/{ver}/json"))
        whl = next(u for u in meta["urls"] if u["packagetype"] == "bdist_wheel" and u["filename"].endswith("-none-any.whl")
                   and "py3" in u["filename"].split("-")[-3].split("."))
        p = dl / whl["filename"]
        if not p.exists():
            p.write_bytes(_get(whl["url"]))
        got = _sha(p.read_bytes())
        if got != whl["digests"]["sha256"]:
            raise RuntimeError(f"{whl['filename']}: SHA-256 {got} != PyPI {whl['digests']['sha256']}")
        out[name] = {"version": ver, "file": whl["filename"], "sha256": got, "url": whl["url"]}
    return out


def make_testenv(version: str, dl: Path, dest_root: Path | None = None) -> dict:
    """A protected site directory with exactly the hash-pinned test dependencies (installed offline with the runtime's
    own pip, --require-hashes). Used via PYTHONPATH with the base interpreter (see the module docstring)."""
    dest_root = Path(dest_root) if dest_root else tools_root()
    runtime, site = dest_root / version, dest_root / f"{version}-test"
    if not verify(runtime)["ok"]:
        raise RuntimeError("runtime does not verify; provision it first")
    wheels = fetch_test_wheels(dl)
    req = dl / "test-requirements.txt"
    req.write_text("".join(f"{n}=={w['version']} --hash=sha256:{w['sha256']}\n" for n, w in wheels.items()), encoding="utf-8")
    if site.exists():
        lowil.clear_label(site)
        shutil.rmtree(site)
    stage = dest_root / f".staging-{version}-test-{os.getpid()}"
    shutil.rmtree(stage, ignore_errors=True)
    r = subprocess.run([str(runtime / "python.exe"), "-E", "-s", "-m", "pip", "install", "--no-index", "--find-links",
                        str(dl), "--require-hashes", "--no-deps", "--disable-pip-version-check", "--no-compile",
                        "--target", str(stage), "-r", str(req)], capture_output=True, text=True, creationflags=0x08000000)
    if r.returncode != 0:
        raise RuntimeError(f"offline hash-pinned install failed: {r.stderr[-500:]}")
    subprocess.run([str(runtime / "python.exe"), "-E", "-s", "-m", "compileall", "-q", str(stage)], capture_output=True,
                   creationflags=0x08000000)
    files = manifest_of(stage)
    (stage / "nexus-testenv.json").write_text(json.dumps({"runtime": version, "dependencies": wheels,
                                                          "manifest": files}, indent=1), encoding="utf-8")
    _replace_retry(stage, site)
    lowil.set_label(site, "ME", no_read_up=False, no_write_up=True)
    return {"site": str(site), "dependencies": wheels, "files": len(files)}


def runtime_env(cfg: dict | None = None) -> dict:
    """Environment additions for running the adopted runtime: the test site on PYTHONPATH; no user site, no bytecode
    writes (the runtime is read-only to Low agents and pre-compiled)."""
    rt = current(cfg)
    if rt is None:
        return {}
    site = rt.parent / f"{rt.name}-test"
    env = {"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    if site.is_dir():
        env["PYTHONPATH"] = str(site)
    return env


def verify(dest: Path, full: bool = False) -> dict:
    dest = Path(dest)
    try:
        rec = json.loads((dest / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "problems": [f"manifest unreadable: {exc}"]}
    problems = []
    lab = lowil.label_of(dest)
    if "NW" not in lab or ";ME)" not in lab:
        problems.append(f"not labelled Medium no-write-up: {lab!r}")
    for rel, digest in (rec["manifest"] if full else rec["key_files"]).items():
        p = dest / rel
        if not p.is_file():
            problems.append(f"missing: {rel}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            problems.append(f"modified: {rel}")
    if full:
        problems += [f"unexpected file: {x}" for x in sorted(set(manifest_of(dest)) - set(rec["manifest"]))[:20]]
    return {"ok": not problems, "problems": problems, "version": rec.get("version")}


def current(cfg: dict | None = None, dest_root: Path | None = None) -> Path | None:
    """The adopted runtime: owner-configured `agent_python` (a version or a path); none by default (opt-in)."""
    v = (cfg or {}).get("agent_python")
    if not v:
        return None
    p = Path(v) if (os.sep in str(v) or "/" in str(v)) else (Path(dest_root) if dest_root else tools_root()) / str(v)
    return p if (p / MANIFEST).is_file() else None


def interpreter(cfg: dict | None = None) -> Path | None:
    """The adopted base interpreter (never a venv redirector), or None when no runtime is adopted."""
    rt = current(cfg)
    return rt / "python.exe" if rt is not None else None
