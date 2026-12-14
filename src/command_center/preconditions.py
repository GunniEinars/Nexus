"""Task preconditions checked before dispatch (FINISH_PLAN package P1; lesson of R01/R03).

Pure read-only filesystem checks, standard library only, no network and no file contents read. The supervisor
calls :func:`check` with a task's ``requires`` list and the named roots it may point into. Each requirement is
either a repository-relative path string (checked under ``roots["repo"]``) or a mapping::

    {"path": "research", "root": "research", "kind": "dir", "min_files": 3}

Every refusal is reported as a plain-English problem in the result instead of raising, so one bad entry never
hides the others. Paths are confined to their named root: absolute paths, drive letters, ``..`` segments and any
path that resolves (after following symlinks and junctions) outside the root are refused.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

_DRIVE_LETTER = re.compile(r"^[A-Za-z]:")


def _count_files(directory: Path, minimum: int) -> int:
    """Count files below ``directory`` recursively, skipping ``.git`` folders and stopping at ``minimum``."""
    if minimum <= 0:
        return 0
    count = 0
    for _current, dirs, files in os.walk(directory, topdown=True, followlinks=False, onerror=lambda _e: None):
        if ".git" in dirs:
            dirs.remove(".git")
        count += len(files)
        if count >= minimum:
            return count
    return count


def _problem(entry, reason: str) -> dict:
    return {"requires": entry, "reason": reason}


def _validate_relative(raw_path, entry) -> tuple[str | None, dict | None]:
    """Check the path syntax; return ``(normalized, problem)``."""
    if not isinstance(raw_path, str):
        return None, _problem(entry, "the path must be a string")
    if not raw_path.strip():
        return None, _problem(entry, "the path is empty")
    if "\x00" in raw_path:
        return None, _problem(entry, "the path contains a NUL character")
    normalized = raw_path.replace("\\", "/")
    if _DRIVE_LETTER.match(normalized):
        return None, _problem(entry, f"the path {raw_path!r} has a drive letter and must be relative to its root")
    if normalized.startswith("/"):
        return None, _problem(entry, f"the path {raw_path!r} is absolute and must be relative to its root")
    if ".." in normalized.split("/"):
        return None, _problem(entry, f"the path {raw_path!r} contains a '..' segment and must stay inside its root")
    return normalized, None


def _check_entry(entry, roots: dict) -> dict | None:
    """Check one requirement; return a problem dict or ``None`` when it is satisfied."""
    if isinstance(entry, str):
        raw_path = entry
        root_name = "repo"
        kind = None
        min_files = 0
    elif isinstance(entry, dict):
        if "path" not in entry:
            return _problem(entry, "the requirement has no 'path'")
        raw_path = entry["path"]
        root_name = entry.get("root", "repo")
        kind = entry.get("kind")
        min_files = entry.get("min_files", 0)
    else:
        return _problem(entry, "a requirement must be a path string or an object")

    if not isinstance(root_name, str):
        return _problem(entry, "the root name must be a string")
    if kind not in (None, "file", "dir"):
        return _problem(entry, f"unknown kind {kind!r}; expected 'file' or 'dir'")
    if isinstance(min_files, bool) or not isinstance(min_files, int) or min_files < 0:
        return _problem(entry, "min_files must be a non-negative whole number")

    relative, problem = _validate_relative(raw_path, entry)
    if problem is not None:
        return problem

    if root_name not in roots:
        known = ", ".join(sorted(roots)) or "none"
        return _problem(entry, f"unknown root {root_name!r}; known roots are: {known}")
    try:
        root = Path(roots[root_name]).resolve()
        target = (root / relative).resolve()
    except (OSError, ValueError) as exc:
        return _problem(entry, f"the path could not be resolved safely: {exc}")
    try:
        target.relative_to(root)
    except ValueError:
        return _problem(entry, f"the path {raw_path!r} resolves outside its root {root_name!r}")

    if not target.exists():
        return _problem(entry, f"the path {raw_path!r} does not exist under root {root_name!r}")
    if kind == "file" and not target.is_file():
        return _problem(entry, f"the path {raw_path!r} is not a file")
    if kind == "dir" and not target.is_dir():
        return _problem(entry, f"the path {raw_path!r} is not a folder")
    if target.is_dir() and min_files > 0:
        found = _count_files(target, min_files)
        if found < min_files:
            return _problem(
                entry,
                f"the folder {raw_path!r} holds {found} file(s), fewer than the {min_files} required",
            )
    return None


def check(requires: list, roots: dict[str, Path]) -> dict:
    """Check every requirement against the named roots; never raises.

    Returns ``{"ok": bool, "missing": [{"requires": entry, "reason": str}], "checked": n}`` where ``ok`` is true
    only when ``missing`` is empty and ``checked`` is the number of entries examined.
    """
    if not isinstance(requires, (list, tuple)):
        return {"ok": False, "checked": 0,
                "missing": [_problem(requires, "the requirements must be a list")]}
    missing: list[dict] = []
    for entry in requires:
        try:
            problem = _check_entry(entry, roots)
        except Exception as exc:  # defensive: a requirement must never crash dispatch
            problem = _problem(entry, f"the requirement could not be checked: {exc}")
        if problem is not None:
            missing.append(problem)
    return {"ok": not missing, "missing": missing, "checked": len(requires)}
