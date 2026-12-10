"""Merge engine for integration branch -> main (CP3, R13; D137).

The owner's approval in the app merges the project's integration branch (e.g. ``nexus/integration``) into ``main``
in the owner's local repository. This module performs that merge and can never overwrite the owner's own work:

1. Both branch names are validated with ``git check-ref-format --branch`` and a leading ``-`` is refused;
2. conflicts are detected *first* with ``git merge-tree --write-tree -z --name-only``, which only computes a tree and
   never touches the index or the worktree (git >= 2.38 is required; older git is refused clearly);
3. a dirty checkout of ``main`` is refused before anything is built;
4. the merge commit is built with ``merge-tree`` plus ``commit-tree -p <main> -p <integration>``, with the caller's
   message, trailers (through ``git interpret-trailers``) and author/committer identities;
5. ``main`` is advanced with ``git update-ref refs/heads/<main> <new> <expected-old>``, a compare-and-swap: if the
   owner moved ``main`` meanwhile the update fails and nothing is lost;
6. when ``main`` is checked out and clean, the working files are brought up to date with
   ``git read-tree -m -u <old> <new>`` *after* the ref moved. ``git merge --ff-only <new>`` is wrong here because the
   ref already points at the merge commit; ``read-tree`` updates index and worktree from the old tree to the new one
   and refuses on its own if local changes would be overwritten. If it fails (the checkout changed after the dirty
   check), the index and working files are left exactly as they are and only the ref is moved back with the
   compare-and-swap ``git update-ref refs/heads/<main> <old> <new>``; nothing is ever reset, so an owner edit made
   in between is never destroyed. If that compare-and-swap also fails (``main`` moved again), nothing is touched and
   the refusal says ``main`` was left at the merge commit and the checkout needs the owner's attention.

Every refusal returns ``{"merged": False, "reason": ..., "conflicts": [...]}``; it never resets the index or a working
file. Refs are left untouched except when ``main`` had already been advanced before a failed working-tree update (then
the engine moves it back) or that compare-and-swap also failed (documented above).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

CREATIONFLAGS = 0x08000000 if os.name == "nt" else 0
MIN_GIT = (2, 38)


class Refused(RuntimeError):
    """A request this engine will not perform; the message is shown to the owner."""


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", "surrogateescape")


def _git(repo: Path, *args: str, input_bytes: bytes | None = None,
         env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, input=input_bytes, env=env,
                          creationflags=CREATIONFLAGS)


def _checked(repo: Path, *args: str, input_bytes: bytes | None = None,
             env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    r = _git(repo, *args, input_bytes=input_bytes, env=env)
    if r.returncode != 0:
        raise Refused(f"git {args[0]} failed (exit {r.returncode}): {_decode(r.stderr).strip()[:300]}")
    return r


def check_ref(name: str) -> str:
    """Return ``name`` when it is a valid branch name, else raise ``Refused``.

    ``git check-ref-format --branch`` rejects names that are not usable as a branch. A leading ``-`` is refused
    before git sees it, so a caller-controlled name can never be read as an option.
    """
    if not isinstance(name, str) or not name or name.startswith("-") or name != name.strip():
        raise Refused(f"invalid branch name: {name!r}")
    r = subprocess.run(["git", "check-ref-format", "--branch", name], capture_output=True,
                       creationflags=CREATIONFLAGS)
    if r.returncode != 0:
        raise Refused(f"invalid branch name: {name!r}")
    return name


def _git_version() -> tuple[int, int]:
    r = subprocess.run(["git", "--version"], capture_output=True, text=True, creationflags=CREATIONFLAGS)
    m = re.search(r"(\d+)\.(\d+)", r.stdout or "")
    if r.returncode != 0 or not m:
        raise Refused("could not determine the git version")
    return int(m.group(1)), int(m.group(2))


def _require_merge_tree() -> None:
    version = _git_version()
    if version < MIN_GIT:
        raise Refused(f"merge-tree --write-tree needs git >= {MIN_GIT[0]}.{MIN_GIT[1]} "
                      f"(found {version[0]}.{version[1]})")


def _resolve(repo: Path, name: str) -> str | None:
    r = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}^{{commit}}")
    return _decode(r.stdout).strip() or None if r.returncode == 0 else None


def _head_ref(repo: Path) -> str:
    r = _git(repo, "symbolic-ref", "-q", "HEAD")
    return _decode(r.stdout).strip() if r.returncode == 0 else ""


def _porcelain(repo: Path) -> str:
    return _decode(_git(repo, "status", "--porcelain").stdout)


def _merge_tree(repo: Path, main_oid: str, integration_oid: str) -> tuple[list[str], str]:
    """Run ``merge-tree --write-tree``; return (conflicted file names, merged tree OID).

    The ``-z`` output starts with the toplevel tree OID, then the conflicted file names, each NUL-terminated, then an
    empty field that ends the section, then informational messages. Exit 0 is clean, 1 has conflicts.
    """
    r = _git(repo, "merge-tree", "--write-tree", "-z", "--name-only", main_oid, integration_oid)
    if r.returncode not in (0, 1):
        raise Refused(f"git merge-tree failed (exit {r.returncode}): {_decode(r.stderr).strip()[:300]}")
    fields = r.stdout.split(b"\0")
    tree = _decode(fields[0]).strip()
    conflicts: list[str] = []
    if r.returncode == 1:
        for field in fields[1:]:
            if field == b"":
                break
            conflicts.append(_decode(field))
    return conflicts, tree


def _changed_files(repo: Path, old: str, new: str) -> list[str]:
    r = _git(repo, "diff-tree", "-r", "--no-commit-id", "--name-only", "-z", old, new, "--")
    if r.returncode != 0:
        raise Refused(f"git diff-tree failed: {_decode(r.stderr).strip()[:300]}")
    return [_decode(field) for field in r.stdout.split(b"\0") if field]


def _message_with_trailers(repo: Path, message: str, trailers: dict[str, str]) -> bytes:
    text = message if message.endswith("\n") else message + "\n"
    if not trailers:
        return text.encode("utf-8")
    args = ["interpret-trailers"]
    for key, value in trailers.items():
        key, value = str(key), str(value)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", key):
            raise Refused(f"invalid trailer name: {key!r}")
        if any(c in value for c in "\r\n\0"):
            raise Refused(f"trailer {key!r} value must be a single line")
        args += ["--trailer", f"{key}: {value}"]
    r = _git(repo, *args, input_bytes=text.encode("utf-8"))
    if r.returncode != 0:
        raise Refused(f"git interpret-trailers failed: {_decode(r.stderr).strip()[:300]}")
    return r.stdout


def _refusal(reason: str, conflicts: list[str] | None = None) -> dict:
    return {"merged": False, "reason": reason, "conflicts": list(conflicts or [])}


def status(repo: Path, integration: str, main: str = "main") -> dict:
    """Report ahead/behind, checkout state and conflicts without changing anything."""
    repo = Path(repo)
    check_ref(integration)
    check_ref(main)
    _require_merge_tree()
    main_oid = _resolve(repo, main)
    integration_oid = _resolve(repo, integration)
    if not main_oid:
        raise Refused(f"branch {main!r} does not exist in {repo}")
    if not integration_oid:
        raise Refused(f"branch {integration!r} does not exist in {repo}")
    counts = _decode(_checked(repo, "rev-list", "--left-right", "--count",
                              f"{main_oid}...{integration_oid}").stdout).split()
    if len(counts) != 2:
        raise Refused(f"unexpected rev-list output for {main}...{integration}")
    behind, ahead = int(counts[0]), int(counts[1])
    conflicts, _tree = _merge_tree(repo, main_oid, integration_oid)
    return {"main": main, "integration": integration, "main_head": main_oid,
            "integration_head": integration_oid, "ahead": ahead, "behind": behind,
            "main_checked_out": _head_ref(repo) == f"refs/heads/{main}",
            "dirty": bool(_porcelain(repo).strip()), "conflicts": conflicts}


def merge(repo: Path, integration: str, main: str = "main", *, message: str,
          author_name: str, author_email: str, committer_name: str, committer_email: str,
          trailers: dict[str, str], expected_main: str | None = None) -> dict:
    """Merge ``integration`` into ``main`` locally; see the module docstring for the safety ordering.

    ``expected_main`` optionally names the main commit the caller saw when it checked; if ``main`` no longer points
    there, the merge is refused before anything is built (a stale expectation). Even without it, the final
    ``update-ref`` is a compare-and-swap against the resolved old value, so a move during the merge also refuses.
    """
    repo = Path(repo)
    try:
        check_ref(integration)
        check_ref(main)
        _require_merge_tree()
        old = _resolve(repo, main)
        integration_oid = _resolve(repo, integration)
    except Refused as exc:
        return _refusal(str(exc))
    if not old:
        return _refusal(f"branch {main!r} does not exist in {repo}")
    if not integration_oid:
        return _refusal(f"branch {integration!r} does not exist in {repo}")
    if expected_main is not None and expected_main != old:
        return _refusal(f"{main} moved since the check (expected {expected_main}, now {old}); nothing was changed")

    try:
        conflicts, tree = _merge_tree(repo, old, integration_oid)
    except Refused as exc:
        return _refusal(str(exc))
    if conflicts:
        return _refusal(f"merge conflicts in {len(conflicts)} file(s): {', '.join(conflicts[:10])}", conflicts)

    checked_out = _head_ref(repo) == f"refs/heads/{main}"
    if checked_out and _porcelain(repo).strip():
        return _refusal("your checkout of main has uncommitted changes")

    try:
        body = _message_with_trailers(repo, message, trailers)
        env = dict(os.environ)
        env.update({"GIT_AUTHOR_NAME": author_name, "GIT_AUTHOR_EMAIL": author_email,
                    "GIT_COMMITTER_NAME": committer_name, "GIT_COMMITTER_EMAIL": committer_email})
        r = _git(repo, "commit-tree", tree, "-p", old, "-p", integration_oid, "-F", "-",
                 input_bytes=body, env=env)
        if r.returncode != 0:
            return _refusal(f"git commit-tree failed: {_decode(r.stderr).strip()[:300]}")
        new = _decode(r.stdout).strip()
        updated = _git(repo, "update-ref", f"refs/heads/{main}", new, old)
        if updated.returncode != 0:
            return _refusal(f"{main} moved while merging; nothing was changed")
    except Refused as exc:
        return _refusal(str(exc))

    files_changed = _changed_files(repo, old, new)
    if checked_out:
        regenerated = _git(repo, "read-tree", "-m", "-u", old, new)
        if regenerated.returncode != 0:
            reverted = _git(repo, "update-ref", f"refs/heads/{main}", old, new)
            if reverted.returncode != 0:
                return _refusal(f"the checkout of {main} changed during the merge, so its working tree was left "
                                f"untouched; {main} could not be moved back and is still at the merge commit {new} "
                                f"- the checkout needs the owner's attention")
            return _refusal(f"the checkout of {main} changed during the merge (the working tree was not updated); "
                            f"nothing was overwritten: {_decode(regenerated.stderr).strip()[:300]}")
    return {"merged": True, "commit": new, "files_changed": files_changed}
