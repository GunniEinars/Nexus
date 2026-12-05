"""Safe integration of work from an UNTRUSTED agent clone (owner mandate ISO §5; D73; docs/security/SAFE_INTEGRATION.md).

An agent clone, including its `.git` (config, hooks, attributes, refs), is attacker-controlled in Mode 1. Git's own
guidance: never run Git commands inside an untrusted `.git`; `upload-pack` "tries to be safe" but its surface is large.

Procedure:
1. **fetch**: the supervisor's git (Medium) fetches one branch from the clone into a quarantine ref
   `refs/nexus/incoming/<task>`. The clone side (`upload-pack`) runs **at Low integrity** (lowil), so the clone's config
   and hooks can act only at Low. The Medium side parses the pack with fsck on. No hooks, no tags, no submodules.
2. **inspect**: changed paths are read from objects (`diff-tree`), never from a working tree. Refused: symlinks,
   gitlinks (submodules), `.gitmodules`, `.gitattributes`, `.lfsconfig`, `.git*` control files, paths outside the
   allowed write scope (if given), and unsafe path names.
3. **merge**: in the trusted checkout with hooks, fsmonitor, LFS/filters and submodule recursion disabled.

Nothing here executes code from the clone at Medium, and no agent-provided command is run at all.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Neutralize repository-driven execution in the TRUSTED repository's git invocations.
HARDENED = ["-c", "core.hooksPath=NUL", "-c", "core.fsmonitor=false", "-c", "submodule.recurse=false",
            "-c", "core.symlinks=false", "-c", "core.protectNTFS=true", "-c", "core.longpaths=true",
            "-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false",
            "-c", "fetch.fsckObjects=true", "-c", "transfer.fsckObjects=true", "-c", "protocol.file.allow=always",
            "-c", "diff.external=", "-c", "merge.renormalize=false"]

REFUSED_NAMES = {".gitmodules", ".gitattributes", ".lfsconfig", ".gitconfig", ".mailmap"}
_UNSAFE = re.compile(r"(^|/)(\.git|\.\.|\.)(/|$)|[\x00-\x1f:*?\"<>|\\]|(^|/)(con|prn|aux|nul|com\d|lpt\d)(\.|/|$)",
                     re.IGNORECASE)
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")


class IntegrationRefused(Exception):
    pass


def _env() -> dict:
    env = dict(os.environ)
    env.update(GIT_LFS_SKIP_SMUDGE="1", GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
              "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_EXTERNAL_DIFF"):
        env.pop(k, None)
    return env


def _git(repo: str | Path, *args: str, check: bool = True, timeout: float = 300) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *HARDENED, "-C", str(repo), *args], capture_output=True, text=True, errors="replace",
                       env=_env(), timeout=timeout, creationflags=0x08000000 if sys.platform == "win32" else 0)
    if check and r.returncode != 0:
        raise IntegrationRefused(f"git {args[0]} failed ({r.returncode}): {(r.stderr or r.stdout).strip()[:400]}")
    return r


def upload_pack_command() -> str:
    """The --upload-pack program: lowil's Low-integrity wrapper (run through git's shell, so quote both paths)."""
    py = sys.executable.replace("\\", "/")
    script = str(HERE / "lowil.py").replace("\\", "/")
    return f'"{py}" "{script}" upload-pack'


def fetch_untrusted(trusted: str | Path, clone: str | Path, branch: str, task: str) -> str:
    """Fetch `branch` from the untrusted clone into refs/nexus/incoming/<task>; return the fetched commit."""
    if not REF_RE.match(branch) or ".." in branch or not REF_RE.match(task):
        raise IntegrationRefused(f"unsafe branch or task name: {branch!r} / {task!r}")
    ref = f"refs/nexus/incoming/{task}"
    url = Path(clone).resolve().as_uri()
    _git(trusted, "fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head", "--force",
         f"--upload-pack={upload_pack_command()}", url, f"+refs/heads/{branch}:{ref}")
    return _git(trusted, "rev-parse", "--verify", ref + "^{commit}").stdout.strip()


def inspect(trusted: str | Path, base: str, ref: str, write_scope: list[str] | None = None) -> list[str]:
    """Problems with the incoming change base..ref, read from objects only. Empty list = acceptable."""
    problems = []
    mb = _git(trusted, "merge-base", base, ref, check=False).stdout.strip()
    if not mb:
        return [f"no common history with {base}"]
    r = _git(trusted, "diff-tree", "-r", "-z", "--no-renames", "--no-ext-diff", "--no-textconv", mb, ref)
    parts = r.stdout.split("\0")
    i = 0
    while i + 1 < len(parts):
        meta, path = parts[i], parts[i + 1]
        i += 2
        if not meta.startswith(":"):
            continue
        new_mode = meta[1:].split()[1]
        name = path.rsplit("/", 1)[-1]
        if new_mode == "120000":
            problems.append(f"symlink: {path}")
        elif new_mode == "160000":
            problems.append(f"submodule (gitlink): {path}")
        if name.lower() in REFUSED_NAMES:
            problems.append(f"repository control file: {path}")
        if _UNSAFE.search(path) or len(path) > 400:
            problems.append(f"unsafe path: {path!r}")
        if write_scope is not None:
            import scope
            try:
                inside = scope.in_scope(path, write_scope)
            except ValueError:
                inside = False
            if not inside:
                problems.append(f"outside write scope: {path}")
    commits = _git(trusted, "rev-list", f"{mb}..{ref}").stdout.split()
    if len(commits) > 200:
        problems.append(f"too many commits ({len(commits)})")
    return problems


def fast_forward(trusted_checkout: str | Path, ref: str) -> str:
    """Fast-forward a trusted checkout (e.g. the task's trusted worktree) to the inspected quarantine ref."""
    _git(trusted_checkout, "merge", "--ff-only", "--no-verify", ref)
    return _git(trusted_checkout, "rev-parse", "HEAD").stdout.strip()


def merge(trusted_checkout: str | Path, ref: str, message: str) -> str:
    """Merge the inspected quarantine ref into the trusted checkout's current branch; return the new HEAD."""
    _git(trusted_checkout, "merge", "--no-ff", "--no-edit", "--no-verify", "-m", message, ref)
    return _git(trusted_checkout, "rev-parse", "HEAD").stdout.strip()


def integrate(trusted_checkout: str | Path, clone: str | Path, branch: str, task: str, base: str,
              write_scope: list[str] | None = None) -> dict:
    """fetch -> inspect -> merge. Refuses (raises IntegrationRefused) with the problems; nothing merged then."""
    head = fetch_untrusted(trusted_checkout, clone, branch, task)
    ref = f"refs/nexus/incoming/{task}"
    problems = inspect(trusted_checkout, base, ref, write_scope)
    if problems:
        raise IntegrationRefused("; ".join(problems[:20]))
    return {"fetched": head, "merged": merge(trusted_checkout, ref, f"Merge {task} (safe integration)")}
