"""Read-only Git state of a registered project for the project card (CP2 / READY R1).

The function ``state()`` answers, in plain data, the questions the owner sees on a project card:

- which branch is checked out (or that HEAD is detached, with the short commit);
- how many files have uncommitted changes (untracked included);
- the ``origin`` remote with a safe display URL (no embedded credentials);
- the current branch's upstream and how far it is ahead/behind it;
- whether ``main`` and the integration branch exist, and how they differ from each other;
- when the repository was last fetched.

Design constraints (from the task and the repository's AGENTS.md):

- standard library only; the ``git`` CLI is called through ``subprocess`` with a list of arguments,
  ``creationflags=0x08000000`` on Windows and a timeout on every call;
- **read-only**: no ``fetch``, ``pull`` or any network call, and ``git --no-optional-locks`` so the index is not
  refreshed behind the owner's back;
- ``state()`` never raises for a missing remote, a missing branch, an empty repository or a directory that is not a
  repository: the condition is reported through the returned fields and ``errors``.

``display_url()`` is public so tests (and the card) can clean a URL without contacting anything.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

__all__ = ["display_url", "state"]

#: CREATE_NO_WINDOW: the card is rendered by the desktop app and must never flash a console.
_CREATE_NO_WINDOW = 0x08000000
#: Every git call is local and bounded; a hung git must not hang the UI.
_TIMEOUT_SECONDS = 20
#: Remove optional index/stat-cache refreshes so a status query does not write into the repository.
_GLOBAL_OPTS = ("--no-optional-locks",)


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    """Run one local git command. Never raises: a launch/timeout failure becomes a non-zero result."""
    cmd = ["git", *_GLOBAL_OPTS, *args]
    kwargs: dict = {
        "cwd": str(repo),
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": _TIMEOUT_SECONDS,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = _CREATE_NO_WINDOW
    try:
        return subprocess.run(cmd, **kwargs)
    except (OSError, subprocess.SubprocessError) as exc:
        # Keep the same shape as a normal result; caller checks returncode == 0.
        return subprocess.CompletedProcess(cmd, 1, "", f"{type(exc).__name__}: {exc}")


def _short(message: str, limit: int = 300) -> str:
    text = " ".join(str(message).split())
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def _error(errors: list[str], action: str, result: subprocess.CompletedProcess) -> None:
    detail = _short(result.stderr or result.stdout or "unknown failure")
    errors.append(f"{action} failed: {detail}")


def display_url(url: str) -> str:
    """Return ``url`` safe to show: credentials removed from http(s) URLs, ssh forms left intact.

    ``https://user:token@host/owner/repo.git`` becomes ``https://host/owner/repo.git``. SSH addresses such as
    ``git@github.com:owner/repo.git`` or ``ssh://git@host/repo.git`` are returned unchanged, because the user part
    there is the login name, not a secret.
    """
    if not url:
        return url
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if parts.scheme.lower() in ("http", "https") and "@" in parts.netloc:
        netloc = parts.netloc.rsplit("@", 1)[1]
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    return url


def _count_status(porcelain_z: str) -> int:
    """Count changed files from ``git status --porcelain -z`` (rename/copy entries have a second path record)."""
    records = porcelain_z.split("\0")
    count = 0
    index = 0
    while index < len(records):
        record = records[index]
        if not record:
            index += 1
            continue
        count += 1
        # A rename/copy record (first status column R or C) is followed by the original path record.
        index += 2 if record[0] in ("R", "C") else 1
    return count


def _ref_commit(repo: Path, ref: str) -> bool:
    """Whether ``ref`` resolves to a commit."""
    result = _run(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return result.returncode == 0 and bool(result.stdout.strip())


def _counts(repo: Path, left: str, right: str, errors: list[str], action: str):
    """Return (left-only, right-only) commit counts for ``git rev-list --left-right --count left...right``."""
    result = _run(repo, "rev-list", "--left-right", "--count", f"{left}...{right}")
    if result.returncode != 0:
        _error(errors, action, result)
        return None, None
    fields = result.stdout.split()
    if len(fields) != 2 or not all(field.lstrip("-").isdigit() for field in fields):
        errors.append(f"{action} returned unexpected output: {_short(result.stdout)}")
        return None, None
    return int(fields[0]), int(fields[1])


def _git_dir(repo: Path) -> Path | None:
    """The repository's git directory (works for worktrees too), or None when git cannot report it."""
    result = _run(repo, "rev-parse", "--absolute-git-dir")
    if result.returncode != 0:
        return None
    text = result.stdout.strip()
    return Path(text) if text else None


def _last_fetch_utc(git_dir: Path | None) -> str | None:
    if git_dir is None:
        return None
    try:
        stat = (git_dir / "FETCH_HEAD").stat()
    except OSError:
        return None
    return datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def state(repo: Path, integration_branch: str = "nexus/integration") -> dict:
    """Return the read-only Git state of ``repo`` in plain data; see the module docstring for the fields."""
    repo = Path(repo)
    errors: list[str] = []
    result: dict = {
        "branch": None,
        "head": None,
        "dirty_files": None,
        "remote": {"name": None, "url": None},
        "upstream": None,
        "ahead": None,
        "behind": None,
        "main": {"exists": False, "ahead_of_integration": None, "behind_integration": None},
        "integration": {"exists": False, "ahead": None, "behind": None},
        "last_fetch_utc": None,
        "errors": errors,
    }

    if not repo.is_dir():
        errors.append(f"not a Git repository: {repo}")
        return result

    probe = _run(repo, "rev-parse", "--git-dir")
    if probe.returncode != 0:
        errors.append(f"not a Git repository: {repo}")
        return result

    git_dir = _git_dir(repo)
    result["last_fetch_utc"] = _last_fetch_utc(git_dir)

    has_commit = _ref_commit(repo, "HEAD")

    # Branch: an attached symbolic ref, otherwise a detached head with the short commit. A fresh, unborn branch
    # still has a symbolic ref (e.g. "main") even though HEAD does not resolve to a commit.
    symbolic = _run(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    if symbolic.returncode == 0 and symbolic.stdout.strip():
        result["branch"] = symbolic.stdout.strip()
    else:
        short = _run(repo, "rev-parse", "--short", "HEAD")
        if short.returncode == 0 and short.stdout.strip():
            result["branch"] = "detached"
            result["head"] = short.stdout.strip()
    if has_commit:
        short = _run(repo, "rev-parse", "--short", "HEAD")
        if short.returncode == 0 and short.stdout.strip():
            result["head"] = short.stdout.strip()
    else:
        errors.append("repository has no commits yet")

    # Working tree: porcelain v1, untracked files expanded to individual paths, NUL separated to survive
    # unusual file names.
    status = _run(repo, "status", "--porcelain", "-z", "--untracked-files=all")
    if status.returncode == 0:
        result["dirty_files"] = _count_status(status.stdout)
    else:
        _error(errors, "git status", status)

    # origin remote, credentials stripped from the display URL.
    remote = _run(repo, "remote", "get-url", "origin")
    if remote.returncode == 0 and remote.stdout.strip():
        result["remote"] = {"name": "origin", "url": display_url(remote.stdout.strip())}

    # Upstream and ahead/behind for the current branch.
    if result["branch"] and result["branch"] != "detached" and has_commit:
        upstream = _run(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
        if upstream.returncode == 0 and upstream.stdout.strip():
            result["upstream"] = upstream.stdout.strip()
            behind, ahead = _counts(repo, result["upstream"], "HEAD", errors, "ahead/behind of upstream")
            result["ahead"], result["behind"] = ahead, behind

    # main and the integration branch relative to each other.
    main_exists = _ref_commit(repo, "main")
    integration_ref = f"refs/heads/{integration_branch}"
    integration_exists = _ref_commit(repo, integration_ref)
    result["main"]["exists"] = main_exists
    result["integration"]["exists"] = integration_exists
    if main_exists and integration_exists:
        main_only, integration_only = _counts(
            repo, "main", integration_ref, errors, "main versus integration branch")
        result["main"]["ahead_of_integration"] = main_only
        result["main"]["behind_integration"] = integration_only
        result["integration"]["ahead"] = integration_only
        result["integration"]["behind"] = main_only

    return result
