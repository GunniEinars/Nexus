"""D200 (owner, disk clean-up 2026-12-16): the janitor's disk retention and the low-disk alert.

Worktree retention. A task's worktree is removed only when ALL hold:
  1. the task is finished (MERGED or CANCELLED) — never RUNNING, HOLD, ACCEPTED or anything still in play;
  2. its branch head is already in the task's base or the project's base branch (`git merge-base --is-ancestor`),
     so no commit exists only in that worktree; an unmerged branch (a cancelled attempt) keeps its worktree;
  3. it has no uncommitted or untracked changes (`git status --porcelain`); ignored build output does not count;
  4. its last commit is older than `worktree_retention_days` (default 2; 0 turns retention off);
  5. it is a worktree of the project's repository (`git worktree list`), inside the project's worktree folder, and
     neither the repository nor the main checkout.
Removal unlinks junctions and symlinks first (a worktree links folders such as node_modules from the main checkout;
the link goes, its target stays), then runs `git worktree remove` WITHOUT --force, so git itself refuses a worktree
that changed since the check. The branch is kept: a removed worktree is recreated by `ensure_worktree` on demand.

Low-disk alert (raised by the keeper, once per host, every 5 minutes). Free space on the data root's drive below `disk_warn_free_gb` raises a warning alert `disk-low`,
below `disk_action_free_gb` an action alert; it clears only above the warning level plus a 2 GB margin, so it
cannot flap around the threshold (the D197 lesson).

Never terminates processes; never touches anything but the listed worktrees and the alert.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

TERMINAL = frozenset({"MERGED", "CANCELLED"})
DEFAULTS = {"worktree_retention_days": 2, "retention_every_s": 3600, "disk_warn_free_gb": 25,
            "disk_action_free_gb": 10}
CLEAR_MARGIN_GB = 2.0
ALERT_ID = "disk-low"


CREATE_NO_WINDOW = 0x08000000  # SILENT (D93): from a windowless parent, a console child would open a terminal tab


def _git(repo, *args, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                          creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)


def _norm(p) -> str:
    return os.path.normcase(os.path.abspath(str(p))).replace("\\", "/").rstrip("/")


def registered_worktrees(repo) -> set[str]:
    """Normalised paths of the repository's linked worktrees (the main worktree excluded)."""
    r = _git(repo, "worktree", "list", "--porcelain")
    paths = [line[9:] for line in r.stdout.splitlines() if line.startswith("worktree ")]
    return {_norm(p) for p in paths[1:]} if r.returncode == 0 else set()


def select(rows: list[dict], now: float, min_age_s: float) -> list[dict]:
    """Pure selection. A row: {task, state, path, registered, inside, merged, dirty, last_commit}. Returns the rows
    whose worktree may be removed; every condition of the module docstring must hold."""
    out = []
    for r in rows:
        if r.get("state") not in TERMINAL:
            continue
        if not (r.get("registered") and r.get("inside")):
            continue
        if r.get("merged") is not True or r.get("dirty") is not False:
            continue
        last = r.get("last_commit")
        if not isinstance(last, (int, float)) or now - last < min_age_s:
            continue
        out.append(r)
    return out


def facts(tasks: dict, repo, bases: list[str], parent, protected: list, now: float, min_age_s: float) -> list[dict]:
    """Git facts for each finished task whose worktree exists, cheapest checks first (age, then merged, then dirty);
    a row stops being examined as soon as it cannot qualify."""
    registered = registered_worktrees(repo)
    parent_n = _norm(parent) + "/"
    keep = {_norm(p) for p in protected if p}
    rows = []
    for tid, t in sorted(tasks.items()):
        wt = t.get("worktree")
        if t.get("state") not in TERMINAL or not isinstance(wt, str) or not Path(wt).is_dir():
            continue
        n = _norm(wt)
        row = {"task": tid, "state": t["state"], "path": wt, "registered": n in registered,
               "inside": n.startswith(parent_n) and n not in keep, "merged": None, "dirty": None, "last_commit": None}
        rows.append(row)
        if not (row["registered"] and row["inside"]):
            continue
        head = _git(wt, "rev-parse", "HEAD")
        ct = _git(wt, "log", "-1", "--format=%ct")
        if head.returncode or ct.returncode or not ct.stdout.strip().isdigit():
            continue
        row["last_commit"] = int(ct.stdout.strip())
        if now - row["last_commit"] < min_age_s:
            continue
        sha = head.stdout.strip()
        cand = [b for b in dict.fromkeys([t.get("base"), *bases]) if b]
        row["merged"] = any(_git(repo, "merge-base", "--is-ancestor", sha, b).returncode == 0 for b in cand)
        if not row["merged"]:
            continue
        st = _git(wt, "status", "--porcelain", "--untracked-files=normal")
        row["dirty"] = None if st.returncode else bool(st.stdout.strip())
    return rows


def _is_link(entry: os.DirEntry) -> bool:
    try:
        return entry.is_symlink() or bool(getattr(entry, "is_junction", lambda: False)())
    except OSError:
        return False


def unlink_links(root) -> int:
    """Remove every junction and symlink inside `root` (the link only, never its target). Returns how many."""
    n, stack = 0, [str(root)]
    while stack:
        d = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            if _is_link(e):
                for op in (os.rmdir, os.unlink):  # a directory link goes with rmdir (link only), a file link with unlink
                    try:
                        op(e.path)
                        n += 1
                        break
                    except OSError:
                        continue
            elif e.is_dir(follow_symlinks=False) and e.name != ".git":
                stack.append(e.path)
    return n


def remove_worktree(repo, path) -> str | None:
    """Unlink links, then `git worktree remove` (no --force). Returns None on success, else git's reason."""
    unlink_links(path)
    r = _git(repo, "worktree", "remove", str(path), timeout=600)
    if r.returncode:
        return (r.stderr or r.stdout).strip()[:300] or f"git exit {r.returncode}"
    return None


def run_worktrees(tasks: dict, repo, bases: list[str], parent, protected: list, cfg: dict, emit,
                  apply: bool = True, now: float | None = None, lock=None, confirm=None) -> dict:
    """One worktree retention pass. Emits `worktree_removed` / `worktree_remove_failed` per worktree and returns
    {"removed": [...], "failed": [...], "kept": [...], "candidates": [...]} (task ids). With `lock` (a context
    manager factory, the project's state lock) and `confirm` (task id -> still finished?), each removal re-checks the
    task under the lock, so a task reopened since the facts were read keeps its worktree."""
    cfg = {**DEFAULTS, **(cfg or {})}
    days = float(cfg["worktree_retention_days"])
    out = {"removed": [], "failed": [], "kept": [], "candidates": []}
    if days <= 0 or repo is None:
        return out
    now = time.time() if now is None else now
    rows = facts(tasks, repo, bases, parent, protected, now, days * 86400)
    chosen = select(rows, now, days * 86400)
    ids = {r["task"] for r in chosen}
    out["kept"] = [r["task"] for r in rows if r["task"] not in ids]
    for r in chosen:
        out["candidates"].append(r["task"])
        if not apply:
            continue
        with (lock() if lock else contextlib.nullcontext()):
            if confirm is not None and not confirm(r["task"]):
                out["kept"].append(r["task"])
                continue
            why = remove_worktree(repo, r["path"])
        if why is None:
            out["removed"].append(r["task"])
            emit("worktree_removed", r["task"], reason=f"{r['state']}, merged, clean, last commit "
                 f"{round((now - r['last_commit']) / 86400, 1)} days ago (D200)")
        else:
            out["failed"].append(r["task"])
            emit("worktree_remove_failed", r["task"], error=why)
    return out


def due(state_file: Path, every_s: float, now: float) -> bool:
    try:
        last = float(json.loads(state_file.read_text(encoding="utf-8")).get("last_worktree_pass", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        last = 0.0
    return now - last >= every_s


def mark(state_file: Path, now: float) -> None:
    try:
        cur = json.loads(state_file.read_text(encoding="utf-8"))
        cur = cur if isinstance(cur, dict) else {}
    except (OSError, ValueError):
        cur = {}
    cur["last_worktree_pass"] = now
    state_file.write_text(json.dumps(cur), encoding="utf-8")


def disk_level(free_gb: float, active: bool, cfg: dict) -> str | None:
    """Pure: "action", "warning", None (clear) or "keep" (inside the hysteresis band while raised)."""
    cfg = {**DEFAULTS, **(cfg or {})}
    warn, act = float(cfg["disk_warn_free_gb"]), float(cfg["disk_action_free_gb"])
    if warn <= 0:
        return None
    if free_gb < act:
        return "action"
    if free_gb < warn:
        return "warning"
    if active and free_gb < warn + CLEAR_MARGIN_GB:
        return "keep"
    return None


def check_disk(data_root, cfg: dict, free_gb: float | None = None) -> str | None:
    """Raise, keep or clear the `disk-low` alert for the data root's drive. Returns the level applied."""
    if data_root is None:
        return None
    import alerts
    if free_gb is None:
        free_gb = shutil.disk_usage(str(data_root)).free / 1e9
    active = any(a.get("id") == ALERT_ID for a in alerts.active(Path(data_root)))
    level = disk_level(free_gb, active, cfg)
    if level in ("action", "warning"):
        drive = Path(data_root).drive or "the data drive"
        alerts.raise_alert(Path(data_root), ALERT_ID,
                           f"Disk space low: {free_gb:.1f} GB free on {drive}. NEXUS removes finished, merged "
                           "worktrees by itself; build caches and installers are the owner's to clear.",
                           severity=level)
    elif level is None and active:
        alerts.clear(Path(data_root), ALERT_ID)
    return level
