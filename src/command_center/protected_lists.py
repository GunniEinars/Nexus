"""D152 (owner mandate PROTLIST): NEXUS workers refuse the locations another project protects.

The owner names protected-locations lists (`<data root>/config.json` `protected_lists`, e.g. another project's
`tools/privacy/protected_roots.json`). Each list has `roots` (folders; any path under them is refused) and `markers`
(lower-case path fragments, %VAR% and $env: spellings included; any path or command containing one is refused).

The names in those lists may name clients or projects, so they never reach a worker, a log or a model:
* the supervisor (Medium, outside every worker) reads the lists and writes, per run, only salted SHA-256 hashes of
  the normalized roots and markers plus the marker lengths (`NEXUS_PROTECTED_FILE`);
* the worker's path-boundary plugin hashes each parent folder of a path it is asked about, and each substring of a
  command or path argument with a marker's length, and refuses a match with a message that names nothing;
* the supervisor re-reads a list when it changes and refreshes the files of running workers; the plugin re-reads its
  file when it changes. A configured list that cannot be read refuses dispatch (fail closed).
Nothing here prints or records a root or a marker; only counts.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path


def norm(p: str) -> str:
    """The plugin's path normalization (nexus-path-boundary.js `norm`): forward slashes, no trailing slash, lower."""
    s = str(p).replace("\\", "/")
    s = re.sub(r"^//[?.]/(unc/)?", lambda m: "//" if m.group(1) else "", s, flags=re.I)
    s = re.sub(r"^//(?:localhost|127\.0\.0\.1|\[?::1\]?)/([a-z])\$(?=/|$)", lambda m: m.group(1) + ":", s, flags=re.I)
    s = re.sub(r"^/([a-z])(?=/|$)", lambda m: m.group(1) + ":", s, flags=re.I)
    s = re.sub(r"/+$", "", s)
    if re.fullmatch(r"[a-z]:", s, flags=re.I):
        s += "/"
    return s.lower()


def tnorm(s: str) -> str:
    """Text normalization for markers (the plugin's `tnorm`): forward slashes, lower case."""
    return str(s).replace("\\", "/").lower()


def _expand(v: str) -> str:
    return os.path.expandvars(os.path.expanduser(v))


def sources(root: Path | None) -> list[str]:
    if root is None:
        return []
    f = Path(root) / "config.json"
    try:
        cfg = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        return []
    return [str(p) for p in (cfg.get("protected_lists") or []) if isinstance(p, str) and p.strip()]


#: Folder variables whose spellings a command may use instead of the expanded path (%VAR%, $env:VAR, ~).
SPELLED_VARS = ("USERPROFILE", "HOMEPATH", "ONEDRIVE", "ONEDRIVECOMMERCIAL", "ONEDRIVECONSUMER", "APPDATA",
                "LOCALAPPDATA", "TEMP", "TMP", "PUBLIC", "PROGRAMDATA")


def _spellings(path_norm: str) -> list[str]:
    """Unexpanded spellings of a normalized absolute path (as lower-case markers): %VAR%/rest, $env:VAR/rest, ~/rest."""
    out = []
    for v in SPELLED_VARS:
        val = os.environ.get(v)
        if not val:
            continue
        pre = norm(val)
        if path_norm == pre or path_norm.startswith(pre.rstrip("/") + "/"):
            rest = path_norm[len(pre):]
            out += [f"%{v.lower()}%{rest}", f"$env:{v.lower()}{rest}"]
            if v == "USERPROFILE":
                out.append(f"~{rest}")
    return [o for o in out if len(o) > 3]


def load(paths: list[str]) -> tuple[list[str], list[str]]:
    """(normalized roots, normalized markers) from the owner's lists, plus each list file itself as a root (PROTLIST 2:
    a worker never reads the list). Markers are kept raw and expanded; roots also yield their %VAR%/$env:/~ spellings
    as markers. Raises OSError/ValueError if a list is missing, unreadable or malformed (fail closed, PROTLIST 1)."""
    roots, markers = [], []
    for p in paths:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("roots", []), list)                 or not isinstance(data.get("markers", []), list):
            raise ValueError("protected-locations list is malformed (roots and markers must be lists)")
        roots.append(norm(os.path.abspath(p)))
        for r in data.get("roots") or []:
            if isinstance(r, str) and r.strip() and not r.startswith("<"):
                roots.append(norm(_expand(r)))
        for m in data.get("markers") or []:
            if isinstance(m, str) and m.strip() and not m.startswith("<"):
                markers.append(tnorm(m))
                expanded = tnorm(os.path.expandvars(m)) if ("%" in m or "$" in m) else None
                if expanded and expanded != tnorm(m) and "%" not in expanded:
                    markers.append(expanded)
    for r in list(roots):
        markers += _spellings(r)
    return sorted(set(roots)), sorted(set(markers))


def _h(salt: str, s: str) -> str:
    return hashlib.sha256((salt + "\n" + s).encode("utf-8")).hexdigest()


def hashed(roots: list[str], markers: list[str], salt: str | None = None) -> dict:
    salt = salt or secrets.token_hex(16)
    return {"schema": 1, "salt": salt, "roots": sorted(_h(salt, r) for r in roots),
            "markers": sorted(_h(salt, m) for m in markers), "marker_lengths": sorted({len(m) for m in markers}),
            "counts": {"roots": len(roots), "markers": len(markers)}, "generated": time.time()}


def write_for_run(dest: Path, data_root: Path | None) -> dict | None:
    """Write (or refresh, keeping its salt) a run's hashed file. None when no list is configured. Raises when a
    configured list cannot be read (the caller refuses dispatch)."""
    srcs = sources(data_root)
    if not srcs:
        return None
    roots, markers = load(srcs)
    salt = None
    if dest.exists():
        try:
            salt = json.loads(dest.read_text(encoding="utf-8")).get("salt")
        except (OSError, ValueError):
            salt = None
    out = hashed(roots, markers, salt)
    out["source_mtime"] = max(os.path.getmtime(s) for s in srcs)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    os.replace(tmp, dest)
    return out["counts"]


def refresh(dest: Path, data_root: Path | None) -> bool:
    """Re-read the lists for a running worker when they changed since its file was written. True if rewritten.
    A list that has become unreadable keeps the last good file (never weaker than before)."""
    srcs = sources(data_root)
    if not srcs or not dest.exists():
        return False
    try:
        cur = json.loads(dest.read_text(encoding="utf-8")).get("source_mtime", 0)
        newest = max(os.path.getmtime(s) for s in srcs)
    except (OSError, ValueError):
        return False
    if newest <= cur:
        return False
    try:
        write_for_run(dest, data_root)
    except (OSError, ValueError):
        return False
    return True
