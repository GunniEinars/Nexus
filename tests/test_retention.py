"""D200: the janitor's worktree retention and the low-disk alert. Real git repositories (synthetic), real junctions;
every refusal is shown next to the legitimate removal (D26)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import alerts
import orch
import retention
from conftest import git

DAY = 86400
OLD = {"GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z"}


def _commit(wt: Path, name: str, old: bool = True) -> None:
    (wt / name).write_text(name + "\n", encoding="utf-8")
    env = dict(os.environ, **(OLD if old else {}))
    hidden = retention.CREATE_NO_WINDOW if os.name == "nt" else 0  # D93: never a visible console
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "add", name], cwd=wt, check=True,
                   capture_output=True, env=env, creationflags=hidden)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", name], cwd=wt,
                   check=True, capture_output=True, env=env, creationflags=hidden)


def _task(env, tid: str, state: str, merged: bool = True, old: bool = True) -> dict:
    t = env.task(tid)
    orch.ensure_worktree(t)
    wt = Path(t["worktree"])
    _commit(wt, f"{tid.lower()}.txt", old=old)
    if merged:
        git("merge", "-q", "--no-ff", "-m", f"merge {tid}", t["branch"], cwd=env.repo)
    t["state"] = state
    return t


def _run(env, tasks: list[dict], apply: bool = True, now: float | None = None, confirm=None, days: int = 2):
    events = []
    out = retention.run_worktrees({t["id"]: t for t in tasks}, env.repo, ["main"], env.ws, [env.repo],
                                  {"worktree_retention_days": days}, lambda *a, **k: events.append((a, k)),
                                  apply=apply, now=now, confirm=confirm)
    return out, events


# ---------------------------------------------------------------- pure selection

ROW = {"task": "T", "state": "MERGED", "path": "C:/ws/wt-t", "registered": True, "inside": True, "merged": True,
       "dirty": False, "last_commit": 0}


def test_select_takes_a_finished_merged_clean_old_worktree():
    assert retention.select([dict(ROW)], 3 * DAY, 2 * DAY) == [ROW]
    assert retention.select([dict(ROW, state="CANCELLED")], 3 * DAY, 2 * DAY)


@pytest.mark.parametrize("change", [
    {"state": "RUNNING"}, {"state": "HOLD"}, {"state": "ACCEPTED"}, {"state": "READY"}, {"state": "NEEDS_FIX"},
    {"merged": False}, {"merged": None}, {"dirty": True}, {"dirty": None}, {"registered": False},
    {"inside": False}, {"last_commit": None}, {"last_commit": 2 * DAY},
])
def test_select_keeps_anything_not_all_conditions(change):
    assert retention.select([dict(ROW, **change)], 3 * DAY, 2 * DAY) == []


# ---------------------------------------------------------------- real git

def test_merged_clean_old_worktree_is_removed_and_its_branch_kept(env):
    t = _task(env, "RA", "MERGED")
    out, events = _run(env, [t])
    assert out["removed"] == ["RA"]
    assert not Path(t["worktree"]).exists()
    assert git("branch", "--list", t["branch"], cwd=env.repo).strip()  # the branch survives
    assert retention._norm(t["worktree"]) not in retention.registered_worktrees(env.repo)
    assert events and events[0][0][0] == "worktree_removed"
    orch.ensure_worktree(t)  # recreated on demand from the kept branch
    assert (Path(t["worktree"]) / "ra.txt").is_file()


def test_unmerged_dirty_running_and_young_worktrees_are_kept(env):
    unmerged = _task(env, "RB", "CANCELLED", merged=False)
    dirty = _task(env, "RC", "MERGED")
    (Path(dirty["worktree"]) / "notes.txt").write_text("uncommitted\n", encoding="utf-8")
    running = _task(env, "RD", "RUNNING")
    young = _task(env, "RE", "MERGED", old=False)
    out, _ = _run(env, [unmerged, dirty, running, young])
    assert out["removed"] == [] and out["candidates"] == []
    for t in (unmerged, dirty, running, young):
        assert Path(t["worktree"]).is_dir(), t["id"]


def test_dry_run_lists_without_removing(env):
    t = _task(env, "RF", "MERGED")
    out, events = _run(env, [t], apply=False)
    assert out["candidates"] == ["RF"] and out["removed"] == [] and events == []
    assert Path(t["worktree"]).is_dir()


def test_a_task_reopened_before_removal_keeps_its_worktree(env):
    t = _task(env, "RG", "MERGED")
    out, _ = _run(env, [t], confirm=lambda tid: False)
    assert out["removed"] == [] and "RG" in out["kept"]
    assert Path(t["worktree"]).is_dir()


def test_zero_days_turns_retention_off(env):
    t = _task(env, "RH", "MERGED")
    out, _ = _run(env, [t], days=0)
    assert out == {"removed": [], "failed": [], "kept": [], "candidates": []}
    assert Path(t["worktree"]).is_dir()


def test_a_worktree_outside_the_project_folder_is_never_touched(env, tmp_path):
    t = env.task("RI")
    t["worktree"] = str(tmp_path / "elsewhere" / "wt-ri")
    git("worktree", "add", "-q", "-b", t["branch"], t["worktree"], "main", cwd=env.repo)
    t["state"] = "MERGED"
    out, _ = _run(env, [t], now=time.time() + 30 * DAY)
    assert out["removed"] == [] and Path(t["worktree"]).is_dir()


@pytest.mark.skipif(sys.platform != "win32", reason="directory junctions")
def test_a_junctioned_folder_is_unlinked_and_its_target_survives(env, tmp_path):
    t = _task(env, "RJ", "MERGED")
    target = tmp_path / "shared_node_modules"
    (target / "pkg").mkdir(parents=True)
    (target / "pkg" / "index.js").write_text("keep me\n", encoding="utf-8")
    link = Path(t["worktree"]) / "node_modules"
    comspec = os.environ.get("ComSpec", "C:/Windows/System32/cmd.exe")
    subprocess.run([comspec, "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True,
                   creationflags=retention.CREATE_NO_WINDOW)
    assert link.is_junction()
    (Path(env.repo) / ".git" / "info" / "exclude").write_text("node_modules\n", encoding="utf-8")  # as in a project
    out, _ = _run(env, [t])
    assert out["removed"] == ["RJ"]
    assert (target / "pkg" / "index.js").read_text(encoding="utf-8") == "keep me\n"


def test_supervisor_retention_pass_removes_and_reports(env):
    t = _task(env, "RK", "MERGED")
    orch.add_task(dict(env.task("RK")))
    with orch.StateLock():
        tasks = orch.load_tasks()
        tasks["RK"]["state"] = "MERGED"
        orch.save_tasks(tasks)
    dry = env.cli("retention")
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout)["candidates"] == ["RK"] and Path(t["worktree"]).is_dir()
    done = env.cli("retention", "--apply")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["removed"] == ["RK"]
    assert not Path(t["worktree"]).exists()
    assert env.events("worktree_removed", "RK")


# ---------------------------------------------------------------- low-disk alert

def test_disk_levels_have_hysteresis():
    cfg = {"disk_warn_free_gb": 25, "disk_action_free_gb": 10}
    assert retention.disk_level(5, False, cfg) == "action"
    assert retention.disk_level(20, False, cfg) == "warning"
    assert retention.disk_level(26, True, cfg) == "keep"  # inside the margin: no flapping
    assert retention.disk_level(26, False, cfg) is None
    assert retention.disk_level(28, True, cfg) is None
    assert retention.disk_level(1, False, {"disk_warn_free_gb": 0}) is None


def test_disk_alert_raises_holds_and_clears(tmp_path):
    cfg = {"disk_warn_free_gb": 25, "disk_action_free_gb": 10}
    ids = lambda: [a["id"] for a in alerts.active(tmp_path)]  # noqa: E731
    assert retention.check_disk(tmp_path, cfg, free_gb=100) is None and ids() == []  # healthy: nothing raised
    assert retention.check_disk(tmp_path, cfg, free_gb=8) == "action"
    assert ids() == ["disk-low"] and alerts.active(tmp_path)[0]["severity"] == "action"
    assert retention.check_disk(tmp_path, cfg, free_gb=26) == "keep" and ids() == ["disk-low"]
    assert retention.check_disk(tmp_path, cfg, free_gb=30) is None and ids() == []
