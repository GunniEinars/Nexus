"""Gated integration of a task branch into a target repository (owner mandate MORN §6; D102).

On 2026-12-07 the principal merged R13D into canonical with a plain `git merge` before checking the task's recorded
write-scope violation; the supervisor's own gate (`set MERGED` refuses an unaccepted violation, D72) was never on that
path. This module is the normal integration path for task branches, and the gate runs **before** the merge:

1. the task exists and its state is WORKER_DONE, ACCEPTED or MERGED (never RUNNING or a failed attempt);
2. the files the branch changes relative to the project base are recomputed from git (the task record is not
   trusted for this) and compared with the task's `write_scope`; `reports/<task>.md` is part of the done-file
   protocol. The comparison starts at `git merge-base <project base> <branch>` in the project repository, not at the
   target's HEAD: the project base can already contain other merged tasks, and those files must not be charged to
   this one (R19B). Any other out-of-scope file refuses the merge unless the owner accepted exactly that file
   (`approve scope:<task>`, which records the violation list; D72);
3. the target has no uncommitted changes to any file the merge touches.

Only then is the branch fetched from the project repository and merged with `--no-ff`. Nothing is pushed.
"""
from __future__ import annotations

import fnmatch
import json
import subprocess
from pathlib import Path

INTEGRABLE = ("WORKER_DONE", "ACCEPTED", "MERGED")


class Refused(RuntimeError):
    pass


def _git(repo: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=0x08000000 if subprocess._mswindows else 0)  # noqa: SLF001
    if check and r.returncode != 0:
        raise Refused(f"git {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def _norm(p: str) -> str:
    return p.replace("\\", "/").lstrip("./").lower()


def in_scope(path: str, patterns: list[str]) -> bool:
    """The same rule as orch.scope_violations (D72): glob patterns match with fnmatch, plain patterns as the path
    itself or a folder prefix; comparisons are case-insensitive (Windows)."""
    n = _norm(path)
    for raw in patterns:
        p = _norm(raw)
        if any(c in p for c in "*?["):
            if fnmatch.fnmatchcase(n, p):
                return True
        elif n == p or n.startswith(p.rstrip("/") + "/"):
            return True
    return False


def _rev(repo: Path, ref: str) -> str:
    """The commit `ref` resolves to in `repo`, or "" when it does not (no error: candidates are probes)."""
    return _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip()


def project_base(project_repo: Path, task: dict, branch: str) -> str:
    """The ref a task branch was cut from, resolved in the project repository (R19B).

    The recorded `base` is authoritative. Otherwise the project repository's current branch is used (its main
    checkout is the base branch), then its remote default branch, then `main`/`master`. A candidate equal to the task
    branch itself or one that does not resolve is skipped."""
    candidates = [task.get("base"),
                  _git(project_repo, "symbolic-ref", "--short", "-q", "HEAD", check=False).strip(),
                  _git(project_repo, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD", check=False).strip(),
                  "main", "master"]
    for ref in candidates:
        if ref and ref != branch and _rev(project_repo, ref):
            return ref
    raise Refused(f"no project base found for {branch} in {project_repo} (recorded base, HEAD, origin/HEAD, main "
                  f"and master do not resolve)")


def check(task: dict, tid: str, changed: list[str]) -> list[str]:
    """Return the refusal reasons (empty = integrable)."""
    why = []
    if task.get("state") not in INTEGRABLE:
        why.append(f"{tid} is {task.get('state')}, not one of {', '.join(INTEGRABLE)}")
    patterns = list(task.get("write_scope") or [])
    if not patterns:
        why.append(f"{tid} has no write_scope; a task branch without a declared scope is not integrated by this path")
        return why
    accepted = set()
    if task.get("scope_violation_accepted"):
        accepted = {_norm(f) for f in task.get("scope_violation") or []}
    report = _norm(f"reports/{tid}.md")
    out = [f for f in changed if not in_scope(f, patterns) and _norm(f) != report and _norm(f) not in accepted]
    if out:
        why.append(f"{len(out)} file(s) outside {tid}'s write scope without the owner's acceptance "
                   f"(approve scope:{tid}, D72): {', '.join(out[:10])}")
    return why


def integrate(tasks_file: Path, project_repo: Path, target: Path, tid: str, *, dry_run: bool = False,
              base: str | None = None) -> dict:
    tasks = json.loads(Path(tasks_file).read_text(encoding="utf-8"))
    if tid not in tasks:
        raise Refused(f"unknown task {tid}")
    task = tasks[tid]
    branch = task.get("branch")
    if not branch:
        raise Refused(f"{tid} has no branch")
    if not _rev(project_repo, branch):
        raise Refused(f"{tid} branch {branch} does not exist in the project repository")
    base_ref = base or project_base(project_repo, task, branch)
    fork = _git(project_repo, "merge-base", base_ref, branch, check=False).strip()
    if not fork:
        raise Refused(f"no common history between the project base {base_ref} and {branch}")
    ref = f"refs/integrate/{branch}"
    _git(target, "fetch", "-q", str(project_repo), f"+{branch}:{ref}")
    changed = [l for l in _git(target, "diff", "--name-only", f"{fork}..{ref}").splitlines() if l.strip()]
    why = check(task, tid, changed)
    dirty = {_norm(l[3:]) for l in _git(target, "status", "--porcelain").splitlines() if len(l) > 3}
    clash = [f for f in changed if _norm(f) in dirty]
    if clash:
        why.append(f"the target has uncommitted changes to {len(clash)} file(s) the merge touches: {', '.join(clash[:5])}")
    if why:
        raise Refused("; ".join(why))
    if subprocess.run(["git", "-C", str(target), "merge-base", "--is-ancestor", ref, "HEAD"],
                      capture_output=True).returncode == 0:
        return {"task": tid, "merged": False, "reason": "already integrated", "files": len(changed)}
    if dry_run:
        return {"task": tid, "merged": False, "dry_run": True, "files": len(changed)}
    _git(target, "merge", "--no-ff", "-q", "-m", f"Merge {branch} ({tid}) through the scope gate (D102)", ref)
    return {"task": tid, "merged": True, "head": _git(target, "rev-parse", "--short", "HEAD").strip(),
            "files": len(changed)}
