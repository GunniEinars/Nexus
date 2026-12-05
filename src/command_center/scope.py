"""Write-scope overlap detection (DCC-01 wave 1, package 4).

Pure functions that decide whether two tasks' declared write scopes may overlap, so the scheduler can later refuse
to run conflicting tasks concurrently. Standard library only; no filesystem access.

A *write scope* is a list of path patterns. Patterns are repository-relative and may contain the glob
metacharacters ``* ? [ {``. Normalization (see :func:`normalize_pattern`) makes the comparison platform
independent and canonical; the overlap rule (see :func:`overlap`) is deliberately conservative: when in doubt it
reports a conflict.

The policy is intentionally coarse. It never expands a glob against the filesystem, so it cannot prove that two
globs never match the same file unless one literal prefix is not a prefix of the other. That is the safe direction:
a false conflict only serializes work, while a missed conflict would let two writers touch one file.
"""
from __future__ import annotations

import os
import re

#: Task states whose declared write scope is still "live". A task in any other state (MERGED, PARKED,
#: AWAITING_REVIEW, ...) cannot conflict because it is not holding or waiting for the working copy.
ACTIVE_STATES = frozenset({"RUNNING", "CONTINUE", "READY"})

_GLOB_CHARS = "*?[{"
_DRIVE_LETTER = re.compile(r"^[A-Za-z]:")
_REPEATED_SLASHES = re.compile(r"/+")


def _is_case_insensitive(case_insensitive: bool | None) -> bool:
    """``None`` delegates to the platform: Windows paths are case-insensitive by default."""
    if case_insensitive is None:
        return os.name == "nt"
    return bool(case_insensitive)


def _literal_prefix(pattern: str) -> str:
    """Characters before the first glob metacharacter (the whole pattern when it is fully literal)."""
    for index, char in enumerate(pattern):
        if char in _GLOB_CHARS:
            return pattern[:index]
    return pattern


def _has_glob(pattern: str) -> bool:
    return any(char in _GLOB_CHARS for char in pattern)


def _wildcard(scope) -> bool:
    """A missing, ``None`` or empty scope means "may write anything"."""
    if scope is None:
        return True
    try:
        return len(scope) == 0
    except TypeError:
        return False


def normalize_pattern(p: str, *, case_insensitive: bool | None = None) -> str:
    """Return the canonical form of one write-scope pattern.

    Rejects (``ValueError``) anything that could escape the repository or that is not a path:
    non-strings, empty/whitespace-only strings, ``..`` segments and absolute patterns (``/x``, ``C:x``,
    ``C:/x``, UNC ``//server`` / ``\\\\server``). A trailing slash means "everything below", so ``dir/``
    becomes ``dir/**``.
    """
    if not isinstance(p, str):
        raise ValueError(f"write-scope pattern must be a string, got {type(p).__name__}")
    pattern = p.strip()
    if not pattern:
        raise ValueError("write-scope pattern must not be empty")
    pattern = pattern.replace("\\", "/")
    while pattern.startswith("./"):
        pattern = pattern[2:]
    if not pattern:
        raise ValueError(f"write-scope pattern {p!r} is empty after normalization")
    if pattern.startswith("/") or _DRIVE_LETTER.match(pattern):
        raise ValueError(f"write-scope pattern {p!r} must be repository-relative")
    if ".." in pattern.split("/"):
        raise ValueError(f"write-scope pattern {p!r} must not contain '..'")
    pattern = _REPEATED_SLASHES.sub("/", pattern)
    if pattern.endswith("/"):
        pattern = pattern[:-1] + "/**"
    if _is_case_insensitive(case_insensitive):
        pattern = pattern.lower()
    return pattern


def _pair_conflicts(a: str, b: str) -> bool:
    """Overlap test for two already-normalized patterns."""
    if not _has_glob(a) and not _has_glob(b):
        return a == b or a.startswith(b + "/") or b.startswith(a + "/")
    prefix_a = _literal_prefix(a)
    prefix_b = _literal_prefix(b)
    return prefix_a.startswith(prefix_b) or prefix_b.startswith(prefix_a)


def overlap(a: list[str], b: list[str], *, case_insensitive: bool | None = None) -> list[tuple[str, str]]:
    """Return every conflicting pair ``(pattern_from_a, pattern_from_b)`` in order of ``a`` then ``b``.

    Every pattern in both lists is validated first, so a single invalid pattern raises ``ValueError`` even when
    the other list is empty or the invalid pattern would not have produced a pair. Returned pairs keep the
    original (un-normalized) strings.
    """
    case_insensitive = _is_case_insensitive(case_insensitive)
    a = list(a)
    b = list(b)
    normalized_a = [normalize_pattern(p, case_insensitive=case_insensitive) for p in a]
    normalized_b = [normalize_pattern(p, case_insensitive=case_insensitive) for p in b]
    return [
        (original_a, original_b)
        for original_a, normal_a in zip(a, normalized_a)
        for original_b, normal_b in zip(b, normalized_b)
        if _pair_conflicts(normal_a, normal_b)
    ]


def conflicts(task: dict, others: list[dict], *, case_insensitive: bool | None = None) -> list[str]:
    """Return the ids in ``others`` whose live write scope overlaps ``task``'s own scope.

    Only tasks in :data:`ACTIVE_STATES` are considered, and a task whose id equals ``task["id"]`` is never
    returned (so a task cannot conflict with itself). A missing, ``None`` or empty ``write_scope`` on either
    side is treated as "everything", i.e. it conflicts with every active counterpart. ``task``'s own state is
    irrelevant. The result follows the order of ``others`` and contains no duplicate ids. Patterns belonging to
    inactive tasks are never inspected.
    """
    case_insensitive = _is_case_insensitive(case_insensitive)
    task_id = task.get("id")
    task_scope = task.get("write_scope")
    task_wildcard = _wildcard(task_scope)
    task_normalized = [] if task_wildcard else [
        normalize_pattern(p, case_insensitive=case_insensitive) for p in task_scope
    ]

    result: list[str] = []
    seen: set = set()
    for other in others:
        other_id = other.get("id")
        if other_id == task_id or other_id in seen:
            continue
        if other.get("state") not in ACTIVE_STATES:
            continue
        other_scope = other.get("write_scope")
        if task_wildcard or _wildcard(other_scope):
            hit = True
        else:
            other_normalized = [normalize_pattern(p, case_insensitive=case_insensitive) for p in other_scope]
            hit = any(_pair_conflicts(x, y) for x in task_normalized for y in other_normalized)
        if hit:
            seen.add(other_id)
            result.append(other_id)
    return result


def in_scope(path: str, write_scope: list[str], *, case_insensitive: bool | None = None) -> bool:
    """True when a changed path falls inside the write scope (same rule as the D72 scope check). Completion reports
    under `reports/` are part of the done-file protocol and always allowed."""
    import fnmatch
    nf = normalize_pattern(path, case_insensitive=case_insensitive)
    if nf.startswith("reports/"):
        return True
    for p in (normalize_pattern(x, case_insensitive=case_insensitive) for x in write_scope):
        if any(c in p for c in "*?["):
            if fnmatch.fnmatchcase(nf, p):
                return True
        elif nf == p or nf.startswith(p.rstrip("/") + "/"):
            return True
    return False
