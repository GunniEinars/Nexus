"""Evidence-validity ledger, slice 1: source-hash staleness (mission R13B; CONSOL §20).

Design: ``docs/research/100x/VERIFICATION.md`` §6 (evidence identity, source hashes, dependency-aware impact
analysis).  This module implements the first slice only:

* ``config/evidence_dependencies.json`` declares, per requirement id, the repository globs that requirement
  depends on.  The declaration is data, not runtime configuration: it is read from ``<repo>/config/``.
* :func:`fingerprint` hashes the repository files matched by a requirement's globs and returns
  ``{"files": {relative_path: sha256}, "digest": sha256}``.  Only working-tree files are hashed; git metadata,
  directories, symlinks and junctions are not.  No git process is started.
* :func:`status` compares a recorded digest with the current one and classifies the evidence as
  ``qualified``, ``evidence_stale`` or ``unknown_requirement``.  A requirement that currently matches no file
  cannot be qualified: an empty coverage set is reported as stale rather than silently accepted.
* :func:`impacted` maps a set of changed repository paths (for example a diff) to the sorted requirement ids
  whose declared globs match at least one changed path.

This slice deliberately does **not** hash configuration values, runtime versions, dependency versions, the
security profile, or command identities, and it does not persist anything in the store.  Those are slice 2 (see
the report ``reports/R13B.md``).  Nothing here writes state; the module exposes only read functions, so a worker
has no path to write evidence state through it.

The digest is a content identity, not a signature: equal digests mean equal declared source bytes, not who ran
what.  ``DIGEST_VERSION`` is mixed into the canonical payload so a future hashing change cannot accidentally
match an old digest.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

__all__ = [
    "CONFIG_RELPATH",
    "DIGEST_VERSION",
    "STATUS_QUALIFIED",
    "STATUS_STALE",
    "STATUS_UNKNOWN",
    "EvidenceConfigError",
    "EvidenceLedgerError",
    "UnknownRequirement",
    "fingerprint",
    "impacted",
    "load_dependencies",
    "status",
]

#: Requirement dependencies are read from this path below the repository root.
CONFIG_RELPATH = ("config", "evidence_dependencies.json")

#: Mixed into the canonical digest payload; bump when the hashing scheme changes.
DIGEST_VERSION = 1

STATUS_QUALIFIED = "qualified"
STATUS_STALE = "evidence_stale"
STATUS_UNKNOWN = "unknown_requirement"

#: Repository-internal directories that are never source coverage.
_IGNORED_PATH_PARTS = frozenset({".git"})

_HASH_CHUNK = 1024 * 1024


class EvidenceLedgerError(Exception):
    """Base error for the evidence ledger."""


class EvidenceConfigError(EvidenceLedgerError):
    """The dependency map is missing or malformed."""


class UnknownRequirement(EvidenceLedgerError, KeyError):
    """The requirement id is not declared in the dependency map."""

    def __init__(self, requirement: str):
        self.requirement = requirement
        super().__init__(requirement)


# ----------------------------------------------------------------------------------------------- paths
def _repo_path(repo: str | os.PathLike[str]) -> Path:
    try:
        path = Path(os.fspath(repo))
    except TypeError:
        raise EvidenceLedgerError("repo must be a filesystem path") from None
    if not path.is_dir():
        raise EvidenceLedgerError(f"repo is not a directory: {path}")
    return path


def _config_path(repo: Path) -> Path:
    return repo.joinpath(*CONFIG_RELPATH)


def _normalise_glob(raw: Any) -> str:
    """Validate one declared glob and return it in forward-slash form.

    Globs are repository-relative, use ``/`` as the separator and may not escape the repository or name git
    metadata.  These checks turn a bad declaration into a stable refusal instead of a hash of the wrong files.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise EvidenceConfigError("every dependency glob must be a non-empty string")
    text = raw.strip().replace("\\", "/")
    if text.startswith("/") or (len(text) > 1 and text[1] == ":"):
        raise EvidenceConfigError(f"dependency glob must be repo-relative: {raw!r}")
    parts: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise EvidenceConfigError(f"dependency glob may not escape the repository: {raw!r}")
        if part in _IGNORED_PATH_PARTS:
            raise EvidenceConfigError(f"dependency glob may not name git metadata: {raw!r}")
        parts.append(part)
    if not parts:
        raise EvidenceConfigError(f"dependency glob is empty after normalisation: {raw!r}")
    return "/".join(parts)


def _validate_mapping(raw: Any, source: str) -> dict[str, tuple[str, ...]]:
    if not isinstance(raw, Mapping):
        raise EvidenceConfigError(f"{source}: top-level value must be an object of requirement ids to globs")
    out: dict[str, tuple[str, ...]] = {}
    for requirement, globs in raw.items():
        if not isinstance(requirement, str) or not requirement.strip():
            raise EvidenceConfigError(f"{source}: requirement ids must be non-empty strings")
        if requirement.startswith("_"):
            continue                      # documentation keys, as in config/command_center.example.json
        if isinstance(globs, (str, bytes)) or not isinstance(globs, Sequence):
            raise EvidenceConfigError(f"{source}: {requirement} must map to a list of globs")
        normalised = tuple(_normalise_glob(item) for item in globs)
        out[requirement] = normalised
    if not out:
        raise EvidenceConfigError(f"{source}: no requirements are declared")
    return out


def load_dependencies(
    repo: str | os.PathLike[str],
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, tuple[str, ...]]:
    """Load and validate the requirement-to-glob map.

    ``dependencies`` bypasses the file (tests and callers with an in-memory map); otherwise ``config_path`` is
    used, defaulting to ``<repo>/config/evidence_dependencies.json``.  An explicit mapping is validated exactly
    like a file.
    """
    if dependencies is not None:
        return _validate_mapping(dependencies, "dependencies")
    repo_path = _repo_path(repo)
    path = Path(os.fspath(config_path)) if config_path is not None else _config_path(repo_path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise EvidenceConfigError(f"dependency map not found: {path}") from None
    except OSError as exc:
        raise EvidenceConfigError(f"dependency map is unreadable: {path}: {exc}") from None
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EvidenceConfigError(f"dependency map is not valid JSON: {path}: {exc}") from None
    return _validate_mapping(raw, str(path))


# ----------------------------------------------------------------------------------------------- matching
def _glob_match(path: str, pattern: str) -> bool:
    """Segment-aware glob match with ``**`` matching zero or more path segments.

    ``fnmatch`` alone lets ``*`` cross ``/``; ``pathlib.PurePath.match`` in Python 3.12 does not expand ``**``
    across directories.  This is the small explicit matcher both need to agree on.
    """
    return _match_parts(path.split("/"), pattern.split("/"))


def _match_parts(path_parts: Sequence[str], glob_parts: Sequence[str]) -> bool:
    if not glob_parts:
        return not path_parts
    head = glob_parts[0]
    if head == "**":
        if _match_parts(path_parts, glob_parts[1:]):
            return True
        return bool(path_parts) and _match_parts(path_parts[1:], glob_parts)
    if not path_parts:
        return False
    return fnmatch.fnmatch(path_parts[0], head) and _match_parts(path_parts[1:], glob_parts[1:])


def _relative_posix(repo: Path, value: str | os.PathLike[str]) -> str | None:
    """Return a changed path as a repo-relative POSIX path, or ``None`` when it is outside/invalid."""
    try:
        path = Path(os.fspath(value))
    except TypeError:
        return None
    if path.is_absolute():
        try:
            path = path.resolve().relative_to(repo.resolve())
        except (OSError, ValueError):
            return None
    elif path.drive:
        return None                       # drive-relative (``C:foo``) is not a repository path
    parts: list[str] = []
    for part in path.as_posix().split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            return None
        parts.append(part)
    return "/".join(parts) or None


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_HASH_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _regular_files(repo: Path, globs: Sequence[str]) -> list[Path]:
    """Expand the declared globs to regular files inside the repository, without following links."""
    found: dict[str, Path] = {}
    root = repo.resolve()
    for pattern in globs:
        try:
            candidates = repo.glob(pattern)
        except (OSError, ValueError) as exc:
            raise EvidenceConfigError(f"dependency glob cannot be expanded: {pattern!r}: {exc}") from None
        for candidate in candidates:
            try:
                if candidate.is_symlink() or (hasattr(candidate, "is_junction") and candidate.is_junction()):
                    continue
                if not candidate.is_file():
                    continue
            except OSError:
                continue
            if not _is_relative_to(candidate.resolve(), root):
                continue
            relative = candidate.relative_to(repo).as_posix()
            if any(part in _IGNORED_PATH_PARTS for part in relative.split("/")):
                continue
            found[relative] = candidate
    return [found[name] for name in sorted(found)]


def _digest(files: Mapping[str, str]) -> str:
    payload = json.dumps(
        {"version": DIGEST_VERSION, "files": dict(files)},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------------------------- API
def fingerprint(
    repo: str | os.PathLike[str],
    req: str,
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    """Hash the repository files a requirement depends on.

    Returns ``{"files": {relative_posix_path: sha256_hex}, "digest": sha256_hex}`` with ``files`` sorted by
    path.  Raises :class:`UnknownRequirement` when ``req`` is not declared and :class:`EvidenceConfigError`
    when the map is missing/malformed.  Unreadable files raise :class:`EvidenceLedgerError` (fail closed); a
    file removed between expansion and reading is simply no longer part of the current identity.
    """
    repo_path = _repo_path(repo)
    if not isinstance(req, str) or not req.strip():
        raise UnknownRequirement(str(req))
    declared = load_dependencies(repo_path, config_path=config_path, dependencies=dependencies)
    if req not in declared:
        raise UnknownRequirement(req)
    files: dict[str, str] = {}
    for path in _regular_files(repo_path, declared[req]):
        relative = path.relative_to(repo_path).as_posix()
        try:
            files[relative] = _sha256_file(path)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise EvidenceLedgerError(f"cannot hash dependency file {relative}: {exc}") from None
    return {"files": files, "digest": _digest(files)}


def status(
    repo: str | os.PathLike[str],
    req: str,
    recorded_digest: str | None,
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Sequence[str]] | None = None,
) -> str:
    """Classify recorded evidence for one requirement.

    ``qualified`` means the current file identity equals the recorded digest and at least one file is covered;
    ``evidence_stale`` means the bytes changed, a covered file is gone, or no digest was recorded; an
    undeclared requirement is ``unknown_requirement``.  Stale never satisfies a gate by default.
    """
    repo_path = _repo_path(repo)
    declared = load_dependencies(repo_path, config_path=config_path, dependencies=dependencies)
    if req not in declared:
        return STATUS_UNKNOWN
    if not isinstance(recorded_digest, str) or not recorded_digest:
        return STATUS_STALE
    current = fingerprint(repo_path, req, config_path=config_path, dependencies=declared)
    if not current["files"]:
        return STATUS_STALE
    return STATUS_QUALIFIED if current["digest"] == recorded_digest else STATUS_STALE


def impacted(
    repo: str | os.PathLike[str],
    changed_paths: Iterable[str | os.PathLike[str]] | str | os.PathLike[str],
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Sequence[str]] | None = None,
) -> list[str]:
    """Return the sorted requirement ids whose declared globs match at least one changed path.

    Paths may be absolute or relative to ``repo``; paths outside the repository, escapes and unreadable
    entries are ignored.  The result is conservative in one direction only: a path that matches a declared
    glob marks the requirement affected; an undeclared path marks nothing.
    """
    repo_path = _repo_path(repo)
    declared = load_dependencies(repo_path, config_path=config_path, dependencies=dependencies)
    if isinstance(changed_paths, (str, os.PathLike)):
        values: Iterable[str | os.PathLike[str]] = [changed_paths]
    else:
        values = changed_paths
    changes: list[str] = []
    seen: set[str] = set()
    for value in values:
        relative = _relative_posix(repo_path, value)
        if relative is not None and relative not in seen:
            seen.add(relative)
            changes.append(relative)
    affected: list[str] = []
    for requirement, globs in declared.items():
        if any(_glob_match(change, pattern) for change in changes for pattern in globs):
            affected.append(requirement)
    return sorted(affected)
