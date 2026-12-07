"""Evidence-validity ledger, slices 1–2 (R13B/R14C; CONSOL §20; ``docs/research/100x/VERIFICATION.md`` §6).

Design: ``docs/research/100x/VERIFICATION.md`` §6 (evidence identity, source hashes, config/environment identity,
historical versus current evidence, dependency-aware impact analysis).  This module implements the read-only
ledger core; it never opens the store and never starts a process, so a worker has no way to write evidence state
through it.

Slice 1 (R13B)
    ``config/evidence_dependencies.json`` declares, per requirement id, the repository globs that requirement
    depends on.  The declaration is data, not runtime configuration: it is read from ``<repo>/config/``.

    :func:`fingerprint` hashes the repository files matched by a requirement's globs.
    :func:`status` compares a recorded identity with the current one; :func:`impacted` maps changed repository
    paths to the requirement ids whose declared globs match.

Slice 2 (R14C)
    * A declaration may also carry **config globs** (``{"files": [...], "config": [...]}``); the legacy list form
      means source globs only.  Source files and config files are hashed into separate maps but both are part of
      the identity digest.
    * The identity includes the **Python runtime version** and, when the caller supplies it, the **promoted runtime
      id**.  The runtime id is an argument only: this module never reads ``runtime/current.json`` or any other live
      state.
    * :func:`record` freezes the current identity into a historical entry.  :func:`status` classifies that entry
      against the current identity as ``current``, ``stale`` or ``never_qualified``.  A stale entry is never
      mutated or deleted; the caller keeps it as history and a later identical identity can make it current again.
    * ``DIGEST_VERSION`` is 2: the digest covers source files, config files, the Python version and the runtime id.
      A slice-1 digest can therefore never accidentally match.

The digest is a content identity, not a signature: equal digests mean equal declared inputs, not who ran what.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import platform
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

__all__ = [
    "CONFIG_RELPATH",
    "DIGEST_VERSION",
    "STATUS_CURRENT",
    "STATUS_NEVER_QUALIFIED",
    "STATUS_STALE",
    "Dependency",
    "EvidenceConfigError",
    "EvidenceLedgerError",
    "UnknownRequirement",
    "fingerprint",
    "impacted",
    "load_dependencies",
    "record",
    "status",
]

#: Requirement dependencies are read from this path below the repository root.
CONFIG_RELPATH = ("config", "evidence_dependencies.json")

#: Mixed into the canonical digest payload; bump when the hashing scheme changes.
DIGEST_VERSION = 2

STATUS_CURRENT = "current"
STATUS_STALE = "stale"
STATUS_NEVER_QUALIFIED = "never_qualified"

#: Repository-internal directories that are never source coverage.
_IGNORED_PATH_PARTS = frozenset({".git"})

_HASH_CHUNK = 1024 * 1024

_HEX_DIGEST = re.compile(r"\A[0-9a-f]{64}\Z")


class EvidenceLedgerError(Exception):
    """Base error for the evidence ledger."""


class EvidenceConfigError(EvidenceLedgerError):
    """The dependency map is missing or malformed."""


class UnknownRequirement(EvidenceLedgerError, KeyError):
    """The requirement id is not declared in the dependency map."""

    def __init__(self, requirement: str):
        self.requirement = requirement
        super().__init__(requirement)


@dataclass(frozen=True)
class Dependency:
    """The declared inputs of one requirement.

    ``files`` are the source globs; ``config`` are the config globs introduced by slice 2.  Both are
    repository-relative POSIX globs after validation.  A legacy list declaration produces
    ``Dependency(files=..., config=())``.
    """

    files: tuple[str, ...] = ()
    config: tuple[str, ...] = ()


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


def _glob_sequence(raw: Any, source: str, requirement: str, field: str) -> tuple[str, ...]:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence):
        raise EvidenceConfigError(
            f"{source}: {requirement}.{field} must be a list of globs"
        )
    return tuple(_normalise_glob(item) for item in raw)


def _dependency(raw: Any, source: str, requirement: str) -> Dependency:
    """Normalise one declaration: a legacy glob list or an object with ``files``/``config`` globs."""
    if isinstance(raw, Dependency):
        return raw                      # already validated; status() re-feeds a loaded map
    if isinstance(raw, Mapping):
        unknown = set(raw) - {"files", "source", "config"}
        if unknown:
            raise EvidenceConfigError(
                f"{source}: {requirement} has unknown declaration keys: {sorted(map(str, unknown))}"
            )
        if "files" in raw and "source" in raw:
            raise EvidenceConfigError(
                f"{source}: {requirement} may declare either 'files' or 'source', not both"
            )
        files_raw = raw.get("files", raw.get("source", []))
        config_raw = raw.get("config", [])
        files = _glob_sequence(files_raw, source, requirement, "files")
        config = _glob_sequence(config_raw, source, requirement, "config")
        return Dependency(files=files, config=config)
    return Dependency(files=_glob_sequence(raw, source, requirement, "files"), config=())


def _validate_mapping(raw: Any, source: str) -> dict[str, Dependency]:
    if not isinstance(raw, Mapping):
        raise EvidenceConfigError(f"{source}: top-level value must be an object of requirement ids to globs")
    out: dict[str, Dependency] = {}
    for requirement, declaration in raw.items():
        if not isinstance(requirement, str) or not requirement.strip():
            raise EvidenceConfigError(f"{source}: requirement ids must be non-empty strings")
        if requirement.startswith("_"):
            continue                      # documentation keys, as in config/command_center.example.json
        out[requirement] = _dependency(declaration, source, requirement)
    if not out:
        raise EvidenceConfigError(f"{source}: no requirements are declared")
    return out


def load_dependencies(
    repo: str | os.PathLike[str],
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Any] | None = None,
) -> dict[str, Dependency]:
    """Load and validate the requirement-to-glob map.

    ``dependencies`` bypasses the file (tests and callers with an in-memory map); otherwise ``config_path`` is
    used, defaulting to ``<repo>/config/evidence_dependencies.json``.  An explicit mapping is validated exactly
    like a file.  Each returned :class:`Dependency` carries the source globs and the optional config globs.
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


def _hash_globs(repo_path: Path, globs: Sequence[str]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in _regular_files(repo_path, globs):
        relative = path.relative_to(repo_path).as_posix()
        try:
            hashes[relative] = _sha256_file(path)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise EvidenceLedgerError(f"cannot hash dependency file {relative}: {exc}") from None
    return hashes


def _normalise_text(value: Any, name: str) -> str | None:
    """Return a stripped non-empty string, ``None`` for absence, or raise for a wrong type."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise EvidenceLedgerError(f"{name} must be a string or None")
    value = value.strip()
    return value or None


def _normalise_runtime_id(runtime_id: Any) -> str | None:
    return _normalise_text(runtime_id, "runtime_id")


def _current_python_version() -> str:
    return platform.python_version()


def _digest(
    files: Mapping[str, str],
    config: Mapping[str, str],
    python_version: str,
    runtime_id: str | None,
) -> str:
    payload = json.dumps(
        {
            "version": DIGEST_VERSION,
            "files": dict(files),
            "config": dict(config),
            "python_version": python_version,
            "runtime_id": runtime_id,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _recorded_digest(recorded: Any) -> str | None:
    """Extract a valid recorded identity digest from an entry, a digest string, or nothing."""
    if recorded is None:
        return None
    if isinstance(recorded, Mapping):
        candidate = recorded.get("digest")
        if candidate is None:
            identity = recorded.get("identity")
            if isinstance(identity, Mapping):
                candidate = identity.get("digest")
    elif isinstance(recorded, str):
        candidate = recorded
    else:
        return None
    if isinstance(candidate, str) and _HEX_DIGEST.fullmatch(candidate):
        return candidate
    return None


# ----------------------------------------------------------------------------------------------- API
def fingerprint(
    repo: str | os.PathLike[str],
    req: str,
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Any] | None = None,
    runtime_id: str | None = None,
    python_version: str | None = None,
) -> dict[str, Any]:
    """Hash the repository inputs and environment a requirement depends on.

    Returns ``{"files": {relative_posix_path: sha256_hex}, "config": {...},
    "python_version": str, "runtime_id": str | None, "digest": sha256_hex}``.  ``files`` and ``config`` are
    sorted by path; the digest is canonical over all of them plus ``DIGEST_VERSION``.

    ``runtime_id`` is the promoted runtime id when the caller knows it; it is never read from live state.
    ``python_version`` defaults to the interpreter running this module and exists so a caller can record the
    runtime it actually used (and tests can vary it deterministically).  Raises :class:`UnknownRequirement` when
    ``req`` is not declared and :class:`EvidenceConfigError` when the map is missing/malformed.  Unreadable files
    raise :class:`EvidenceLedgerError` (fail closed); a file removed between expansion and reading is simply no
    longer part of the current identity.
    """
    repo_path = _repo_path(repo)
    if not isinstance(req, str) or not req.strip():
        raise UnknownRequirement(str(req))
    declared = load_dependencies(repo_path, config_path=config_path, dependencies=dependencies)
    if req not in declared:
        raise UnknownRequirement(req)
    declaration = declared[req]
    files = _hash_globs(repo_path, declaration.files)
    config = _hash_globs(repo_path, declaration.config)
    py_version = _normalise_text(python_version, "python_version") or _current_python_version()
    rid = _normalise_runtime_id(runtime_id)
    return {
        "files": files,
        "config": config,
        "python_version": py_version,
        "runtime_id": rid,
        "digest": _digest(files, config, py_version, rid),
    }


def record(
    repo: str | os.PathLike[str],
    req: str,
    evidence_ref: str,
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Any] | None = None,
    runtime_id: str | None = None,
    python_version: str | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Freeze the current identity of ``req`` into a historical entry.

    The returned entry is a plain dict; the ledger never mutates or deletes it.  A later :func:`status` call with
    the same entry compares the current identity against this frozen one, so a stale requirement keeps its
    historical record and a bit-for-bit restored identity becomes current again.  ``evidence_ref`` is an opaque
    non-empty reference to the evidence this entry stands for (for example ``reports/R14C.md#tests``).

    ``recorded_at`` is metadata, not identity: it defaults to the current UTC time.
    """
    if not isinstance(evidence_ref, str) or not evidence_ref.strip():
        raise EvidenceLedgerError("evidence_ref must be a non-empty string")
    identity = fingerprint(
        repo,
        req,
        config_path=config_path,
        dependencies=dependencies,
        runtime_id=runtime_id,
        python_version=python_version,
    )
    when = recorded_at
    if when is None:
        when = datetime.now(timezone.utc).isoformat(timespec="seconds")
    elif not isinstance(when, str) or not when.strip():
        raise EvidenceLedgerError("recorded_at must be a non-empty string or None")
    return {
        "requirement": req,
        "evidence_ref": evidence_ref.strip(),
        "recorded_at": when,
        "python_version": identity["python_version"],
        "runtime_id": identity["runtime_id"],
        "identity": identity,
        "digest": identity["digest"],
    }


def status(
    repo: str | os.PathLike[str],
    req: str,
    recorded: Mapping[str, Any] | str | None,
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Any] | None = None,
    runtime_id: str | None = None,
    python_version: str | None = None,
) -> str:
    """Classify recorded evidence for one declared requirement.

    ``recorded`` may be an entry returned by :func:`record`, a raw recorded digest, or ``None``.

    * ``current`` — a valid record exists and the current identity (source files, config files, Python version,
      runtime id) equals the recorded one, with at least one covered input.
    * ``stale`` — a valid record exists but the identity changed, a covered input is gone, or the requirement
      currently matches no input.  The historical entry is untouched.
    * ``never_qualified`` — no valid record was supplied (``None``, empty, or not a SHA-256 hex digest).

    An undeclared requirement raises :class:`UnknownRequirement`: that is a configuration error, not a
    qualification state.  Stale and never-qualified evidence never satisfy a gate by default.
    """
    repo_path = _repo_path(repo)
    declared = load_dependencies(repo_path, config_path=config_path, dependencies=dependencies)
    if req not in declared:
        raise UnknownRequirement(req)
    digest = _recorded_digest(recorded)
    if digest is None:
        return STATUS_NEVER_QUALIFIED
    current = fingerprint(
        repo_path,
        req,
        config_path=config_path,
        dependencies=declared,
        runtime_id=runtime_id,
        python_version=python_version,
    )
    if not current["files"] and not current["config"]:
        return STATUS_STALE
    return STATUS_CURRENT if current["digest"] == digest else STATUS_STALE


def impacted(
    repo: str | os.PathLike[str],
    changed_paths: Iterable[str | os.PathLike[str]] | str | os.PathLike[str],
    *,
    config_path: str | os.PathLike[str] | None = None,
    dependencies: Mapping[str, Any] | None = None,
) -> list[str]:
    """Return the sorted requirement ids whose source or config globs match a changed path.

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
    for requirement, declaration in declared.items():
        globs = declaration.files + declaration.config
        if any(_glob_match(change, pattern) for change in changes for pattern in globs):
            affected.append(requirement)
    return sorted(affected)
