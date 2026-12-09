"""Per-user installation of the built NEXUS desktop app (task C4A; D11, D34, C1).

The built desktop executable is copied out of the repository into a versioned folder under the data root
(``<data root>/app/<version>/NEXUS.exe``). The current version is recorded in ``<data root>/app/current.json`` and
Start-menu and desktop ``.lnk`` shortcuts point at it. Everything is plain files and shortcuts: no installer, no
registry, no administrator rights, no service (D11). Shortcut folders are resolved from Windows itself
(``SHGetFolderPathW``), never hard-coded, following the D123 sign-in-start pattern in ``dcc.py``.

Only the standard library is used. Shortcut creation and reading go through PowerShell's ``WScript.Shell``; every
value is passed in environment variables, never interpolated into the script text.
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
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

_VERSION_RE = re.compile(r"[0-9a-f]{12}", re.ASCII)
_LABEL_MAX = 120
_SHORTCUT_NAME = "NEXUS.lnk"
_SHORTCUT_DESCRIPTION = "NEXUS command center"
#: CSIDL_PROGRAMS (Start menu > Programs) and CSIDL_DESKTOPDIRECTORY (the user's Desktop).
_CSIDL_PROGRAMS = 2
_CSIDL_DESKTOPDIRECTORY = 0x10
_CREATE_NO_WINDOW = 0x08000000


# --------------------------------------------------------------------------------------------- helpers
def app_root(data_root: Path) -> Path:
    """Where installed versions live: ``<data root>/app``."""
    return Path(data_root) / "app"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _check_version(version: str) -> str:
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        raise ValueError("version must be a 12-character lowercase hex commit id")
    return version


def _clean_label(label: str) -> str:
    """Strip control/format characters and surrounding whitespace; refuse an empty or over-long label."""
    if not isinstance(label, str):
        raise ValueError("label must be a string")
    cleaned = "".join(ch for ch in label if not unicodedata.category(ch).startswith("C")).strip()
    if not cleaned:
        raise ValueError("label must not be empty")
    if len(cleaned) > _LABEL_MAX:
        raise ValueError(f"label must be at most {_LABEL_MAX} characters")
    return cleaned


def _read_json(p: Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write_json_atomic(p: Path, data: dict) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _same_path(a: Path | str, b: Path | str) -> bool:
    try:
        return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))
    except (OSError, ValueError):
        return str(a) == str(b)


def protect(path: Path) -> None:
    """Owner mandate SIGN 4: no Low-integrity process (a worker) may write where the owner's app lives, or it could
    replace the program the owner launches. An explicit Medium no-write-up label, inherited by every version folder
    and file below a folder (an explicit label also overrides a Low label the data root might inherit)."""
    if sys.platform != "win32":
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import lowil
    lowil.set_label(path, "ME", no_write_up=True)


# ------------------------------------------------------------------------------------------ install core
def install(exe: Path, data_root: Path, version: str, label: str) -> dict:
    """Install ``exe`` as ``<data root>/app/<version>/NEXUS.exe`` and make that version current.

    Re-installing a version is allowed and idempotent: when the destination already has the same sha256 it is not
    copied again and its original ``installed_utc`` is kept.
    """
    version = _check_version(version)
    label = _clean_label(label)
    exe = Path(exe)
    root = app_root(data_root)
    root.mkdir(parents=True, exist_ok=True)
    protect(root)  # before anything is written below it, so every version folder inherits the label
    vdir = root / version
    vdir.mkdir(parents=True, exist_ok=True)
    dest = vdir / "NEXUS.exe"
    src_sha = _sha256(exe)

    existing: dict = {}
    version_json = vdir / "version.json"
    if version_json.is_file():
        try:
            existing = _read_json(version_json)
        except (OSError, ValueError):
            existing = {}

    if dest.is_file() and _sha256(dest) == src_sha:
        installed_utc = existing.get("installed_utc") or _now()
    else:
        tmp = vdir / f".NEXUS.exe.{os.getpid()}.tmp"
        try:
            shutil.copyfile(exe, tmp)
            if _sha256(tmp) != src_sha:  # SIGN 4: install exactly the build that was checked
                raise ValueError("the copied program does not match the build")
            os.replace(tmp, dest)
        finally:
            if tmp.exists():
                tmp.unlink()
        installed_utc = _now()

    _write_json_atomic(version_json, {"version": version, "label": label,
                                      "installed_utc": installed_utc, "sha256": src_sha})

    current_json = root / "current.json"
    cur = _read_json(current_json) if current_json.is_file() else {}
    if cur.get("version") == version:
        previous = cur.get("previous")
    else:
        previous = cur.get("version")
    _write_json_atomic(current_json, {"version": version, "previous": previous})

    return {"version": version, "path": str(dest), "previous": previous, "sha256": src_sha}


def select(data_root: Path, version: str) -> dict:
    """Make an already-installed version current (used by rollback); ``ValueError`` if it is not installed."""
    version = _check_version(version)
    root = app_root(data_root)
    dest = root / version / "NEXUS.exe"
    if not dest.is_file():
        raise ValueError(f"version not installed: {version}")

    current_json = root / "current.json"
    cur = _read_json(current_json) if current_json.is_file() else {}
    if cur.get("version") == version:
        previous = cur.get("previous")
    else:
        previous = cur.get("version")
    _write_json_atomic(current_json, {"version": version, "previous": previous})

    version_json = root / version / "version.json"
    record = _read_json(version_json) if version_json.is_file() else {}
    return {"version": version, "path": str(dest), "previous": previous,
            "sha256": record.get("sha256") or _sha256(dest)}


def current(data_root: Path) -> dict | None:
    """The parsed ``current.json`` merged with the current version's ``version.json``, or None when unset."""
    root = app_root(data_root)
    current_json = root / "current.json"
    if not current_json.is_file():
        return None
    try:
        cur = _read_json(current_json)
    except (OSError, ValueError):
        return None
    version = cur.get("version")
    record: dict = {}
    if isinstance(version, str):
        version_json = root / version / "version.json"
        if version_json.is_file():
            try:
                record = _read_json(version_json)
            except (OSError, ValueError):
                record = {}
    return {**record, **cur}


def prune(data_root: Path, keep: int = 3) -> list[str]:
    """Remove old version folders beyond the newest ``keep`` by ``installed_utc``.

    The current and previous versions are never removed. A folder whose ``NEXUS.exe`` cannot be deleted (a running
    executable on Windows) is skipped and reported on stderr. Returns the versions that were removed.
    """
    keep = max(0, int(keep))
    root = app_root(data_root)
    if not root.is_dir():
        return []

    current_json = root / "current.json"
    try:
        cur = _read_json(current_json) if current_json.is_file() else {}
    except (OSError, ValueError):
        cur = {}
    protected = {cur.get("version"), cur.get("previous")}

    entries: list[tuple[str, Path]] = []
    for d in root.iterdir():
        if not d.is_dir() or not _VERSION_RE.fullmatch(d.name):
            continue
        utc = ""
        version_json = d / "version.json"
        if version_json.is_file():
            try:
                utc = str(_read_json(version_json).get("installed_utc") or "")
            except (OSError, ValueError):
                utc = ""
        entries.append((utc, d))

    entries.sort(key=lambda e: e[0], reverse=True)
    removed: list[str] = []
    for index, (_utc, d) in enumerate(entries):
        if index < keep or d.name in protected:
            continue
        exe = d / "NEXUS.exe"
        try:
            if exe.exists():
                exe.unlink()
        except OSError as exc:
            print(f"appinstall: cannot prune {d.name}: {exc}", file=sys.stderr)
            continue
        try:
            for f in list(d.iterdir()):
                if f.is_file():
                    f.unlink()
            d.rmdir()
        except OSError as exc:
            print(f"appinstall: cannot prune {d.name}: {exc}", file=sys.stderr)
            continue
        removed.append(d.name)
    return removed


# -------------------------------------------------------------------------------------------- shortcuts
def _powershell() -> Path:
    return (Path(os.environ.get("SystemRoot", r"C:\Windows"))
            / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def _run_powershell(script: str, env: dict[str, str]) -> str:
    if sys.platform != "win32":
        raise RuntimeError("shortcuts are implemented for Windows")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", _CREATE_NO_WINDOW)
    r = subprocess.run([str(_powershell()), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                        "-Command", script],
                       env=env, capture_output=True, text=True, timeout=60, creationflags=flags)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip()
        raise RuntimeError(f"powershell shortcut command failed: {detail[-300:] or r.returncode}")
    return r.stdout


def shortcut_dirs() -> dict[str, Path]:
    """The current user's Start-menu and Desktop folders, as Windows reports them (never a hard-coded path)."""
    if sys.platform != "win32":
        raise RuntimeError("shortcut folders are resolved on Windows")
    import ctypes

    def resolve(csidl: int) -> Path:
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) != 0:
            raise RuntimeError(f"could not resolve shell folder {csidl}")
        return Path(buf.value)

    return {"start_menu": resolve(_CSIDL_PROGRAMS), "desktop": resolve(_CSIDL_DESKTOPDIRECTORY)}


def write_shortcut(lnk: Path, target: Path, workdir: Path, description: str,
                   icon: Path | None = None) -> None:
    """Create or replace ``lnk`` pointing at ``target``; every value travels in an environment variable."""
    lnk = Path(lnk)
    lnk.parent.mkdir(parents=True, exist_ok=True)
    script = ("$ws=New-Object -ComObject WScript.Shell;"
              "$s=$ws.CreateShortcut($env:NX_LNK);"
              "$s.TargetPath=$env:NX_PROG;"
              "$s.WorkingDirectory=$env:NX_CWD;"
              "$s.Description=$env:NX_DESC;"
              "$s.WindowStyle=1;"
              "if($env:NX_ICON){$s.IconLocation=$env:NX_ICON};"
              "$s.Save()")
    env = dict(os.environ, NX_LNK=str(lnk), NX_PROG=str(target), NX_CWD=str(workdir),
               NX_DESC=str(description), NX_ICON=str(icon) if icon is not None else "")
    _run_powershell(script, env)


def read_shortcut(lnk: Path) -> dict | None:
    """Read ``target``, ``workdir`` and ``description`` from a shortcut, or None when it does not exist."""
    lnk = Path(lnk)
    if not lnk.is_file():
        return None
    script = ("$ws=New-Object -ComObject WScript.Shell;"
              "$s=$ws.CreateShortcut($env:NX_LNK);"
              "[pscustomobject]@{target=$s.TargetPath;workdir=$s.WorkingDirectory;"
              "description=$s.Description}|ConvertTo-Json -Compress")
    env = dict(os.environ, NX_LNK=str(lnk))
    out = _run_powershell(script, env)
    line = next((ln.strip() for ln in out.splitlines() if ln.strip().startswith("{")), out.strip())
    try:
        data = json.loads(line)
    except ValueError as exc:
        raise RuntimeError(f"could not read shortcut {lnk}: {exc}") from exc
    return {"target": data.get("target") or "", "workdir": data.get("workdir") or "",
            "description": data.get("description") or ""}


def ensure_shortcuts(data_root: Path, dirs: dict[str, Path] | None = None) -> dict:
    """Write ``NEXUS.lnk`` in each folder pointing at the current version. A missing folder is reported, not raised."""
    if dirs is None:
        dirs = shortcut_dirs()
    root = app_root(data_root)
    cur = current(data_root)
    exe = None
    if cur and isinstance(cur.get("version"), str):
        candidate = root / cur["version"] / "NEXUS.exe"
        if candidate.is_file():
            exe = candidate

    results: dict[str, dict] = {}
    for name in ("start_menu", "desktop"):
        folder = Path(dirs[name])
        lnk = folder / _SHORTCUT_NAME
        entry: dict = {"path": str(lnk), "target": str(exe) if exe is not None else None, "ok": False}
        if exe is None:
            entry["reason"] = "no current version installed"
        elif not folder.is_dir():
            entry["reason"] = f"folder does not exist: {folder}"
        else:
            try:
                write_shortcut(lnk, exe, exe.parent, _SHORTCUT_DESCRIPTION, icon=exe)
                protect(lnk)  # SIGN 4: a Low process cannot repoint the shortcut the owner clicks
                entry["ok"] = True
            except (OSError, RuntimeError) as exc:
                entry["reason"] = str(exc)[-300:]
        results[name] = entry
    return results


def remove_shortcuts(dirs: dict[str, Path]) -> dict[str, bool]:
    """Remove only the ``NEXUS.lnk`` files this module creates; return whether each existed and was removed."""
    removed: dict[str, bool] = {}
    for name in ("start_menu", "desktop"):
        lnk = Path(dirs[name]) / _SHORTCUT_NAME
        if not lnk.is_file():
            removed[name] = False
            continue
        for attempt in range(10):  # a fresh shortcut is briefly held by Explorer or the virus scanner
            try:
                lnk.unlink()
                removed[name] = True
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.25)
    return removed


# ----------------------------------------------------------------------------------------------- status
def status(data_root: Path, dirs: dict[str, Path] | None = None) -> dict:
    """Current and previous versions, installed versions with labels, and whether each shortcut points at current."""
    if dirs is None:
        dirs = shortcut_dirs()
    root = app_root(data_root)
    cur = current(data_root)

    installed: list[dict] = []
    if root.is_dir():
        for d in root.iterdir():
            if not d.is_dir():
                continue
            version_json = d / "version.json"
            if not version_json.is_file():
                continue
            try:
                record = _read_json(version_json)
            except (OSError, ValueError):
                continue
            installed.append({**record, "path": str(d / "NEXUS.exe")})
    installed.sort(key=lambda r: str(r.get("installed_utc") or ""), reverse=True)

    current_exe = None
    if cur and isinstance(cur.get("version"), str):
        current_exe = root / cur["version"] / "NEXUS.exe"

    shortcuts: dict[str, dict] = {}
    for name in ("start_menu", "desktop"):
        lnk = Path(dirs[name]) / _SHORTCUT_NAME
        short: dict = {"path": str(lnk), "exists": lnk.is_file(), "target": None, "points_at_current": False}
        if short["exists"]:
            try:
                sc = read_shortcut(lnk)
            except (OSError, RuntimeError, ValueError):
                sc = None
            if sc is not None:
                short["target"] = sc.get("target") or None
        if short["target"] and current_exe is not None:
            short["points_at_current"] = _same_path(short["target"], current_exe)
        shortcuts[name] = short

    return {"current": cur,
            "previous": (cur or {}).get("previous"),
            "installed": installed,
            "shortcuts": shortcuts}
