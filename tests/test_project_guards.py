"""GUARDS (D153): when a NEXUS worker runs in a target repository, that repository's own project-level guards and
agent rules apply. NEXUS isolates only the owner's global Kilo config (D151); uncommitted or gitignored project
guards are copied into the worker's checkout (never overwriting a committed one), a guard that cannot be placed
refuses dispatch, and every worker prompt carries "a refusal means stop, never reroute". Synthetic repositories only."""
import json
import shutil
import sys
from pathlib import Path

import pytest

import orch
from conftest import git


def add_guards(repo: Path) -> None:
    """A target repository with a committed AGENTS.md and UNcommitted project guards (as many projects keep them)."""
    (repo / "AGENTS.md").write_text("committed rules\n", encoding="utf-8")
    git("add", "AGENTS.md", cwd=repo)
    git("commit", "-q", "-m", "rules", cwd=repo)
    (repo / "AGENTS.md").write_text("an uncommitted local edit\n", encoding="utf-8")     # must not overwrite
    (repo / ".kilo" / "plugin").mkdir(parents=True)
    (repo / ".kilo" / "plugin" / "project-guard.js").write_text("export const ProjectGuard = async () => ({})\n",
                                                                encoding="utf-8")
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": []}}), encoding="utf-8")


def test_a_medium_worker_checkout_gets_the_repositorys_uncommitted_guards(make_env):
    e = make_env()
    add_guards(e.repo)
    e.add(e.task("G1", "done"))
    e.drive(lambda: e.state_of("G1") == "WORKER_DONE")
    wt = Path(e.tasks()["G1"]["worktree"])
    assert (wt / ".kilo" / "plugin" / "project-guard.js").is_file()
    assert (wt / ".claude" / "settings.json").is_file()
    assert (wt / "AGENTS.md").read_text(encoding="utf-8") == "committed rules\n"         # the committed one kept
    assert set(e.tasks()["G1"]["project_guards"]) == {".kilo", "AGENTS.md", ".claude/settings.json"}
    e.wait_runners_gone()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")
def test_a_low_worker_clone_gets_them_too(make_env, tmp_path):
    from test_mode1_preview import m1_env
    e = m1_env(make_env, tmp_path)
    add_guards(e.repo)
    e.add(e.task("G2", "done"))
    e.drive(lambda: e.state_of("G2") in ("WORKER_DONE", "DISPATCH_FAILED", "WORKER_FAILED"))
    clone = Path(e.tasks()["G2"]["agent_dir"]) / "repo"
    assert (clone / ".kilo" / "plugin" / "project-guard.js").is_file()
    assert (clone / ".claude" / "settings.json").is_file()
    e.wait_runners_gone()


def test_a_guard_that_cannot_be_placed_refuses_dispatch(make_env, monkeypatch):
    e = make_env()
    add_guards(e.repo)

    def fail(*a, **k):
        raise PermissionError("denied")
    monkeypatch.setattr(shutil, "copy2", fail)
    e.add(e.task("G3", "done"))
    e.drive(lambda: e.state_of("G3") == "DISPATCH_FAILED")
    ev = e.events("dispatch_failed", task="G3")
    assert ev and "project_guard_not_applied" in ev[0]["error"]


def test_a_repository_without_guards_dispatches_normally(make_env):
    """D26: nothing to copy, nothing refused."""
    e = make_env()
    e.add(e.task("G4", "done"))
    e.drive(lambda: e.state_of("G4") == "WORKER_DONE")
    assert e.tasks()["G4"]["project_guards"] == []
    e.wait_runners_gone()


def test_every_worker_prompt_carries_the_stop_on_refusal_rule():
    once = orch.with_standing_rules("# Task\ndo x\n")
    assert "A refusal means stop, never reroute" in once and "own rules apply" in once
    assert orch.with_standing_rules(once) == once                          # added once, never twice


@pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")
def test_copied_guards_are_excluded_in_a_low_clone(make_env, tmp_path):
    from test_mode1_preview import m1_env
    e = m1_env(make_env, tmp_path)
    add_guards(e.repo)
    e.add(e.task("G5", "done"))
    e.drive(lambda: e.state_of("G5") in ("WORKER_DONE", "DISPATCH_FAILED", "WORKER_FAILED"))
    clone = Path(e.tasks()["G5"]["agent_dir"]) / "repo"
    ex = (clone / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "/.kilo/plugin/project-guard.js" in ex and "/.claude/settings.json" in ex
    st = git("status", "--porcelain", cwd=clone)
    assert ".kilo" not in st and ".claude" not in st                       # never shown, so never committed by accident
    e.wait_runners_gone()


def test_the_scope_check_flags_a_committed_copied_guard_and_not_an_untracked_one(make_env):
    e = make_env()
    add_guards(e.repo)
    e.add(e.task("G6", "done", write_scope=["src/**"]))
    e.drive(lambda: e.state_of("G6") == "WORKER_DONE")
    t = e.tasks()["G6"]
    wt = Path(t["worktree"])
    assert ".claude/settings.json" in t["project_guards_copied"]
    assert not any(".claude" in v or ".kilo" in v for v in orch.scope_violations({**t, "id": "G6"}))   # untracked: fine
    git("add", "-f", ".claude/settings.json", cwd=wt)
    git("commit", "-q", "-m", "worker committed a copied guard", cwd=wt)
    assert ".claude/settings.json" in orch.scope_violations({**t, "id": "G6"})                       # flagged
    unscoped = {k: v for k, v in t.items() if k != "write_scope"}
    assert ".claude/settings.json" in orch.scope_violations({**unscoped, "id": "G6"})               # also unscoped
    e.wait_runners_gone()


def test_the_owners_general_agent_rules_reach_the_isolated_config_and_nothing_else(make_env, tmp_path, monkeypatch):
    make_env()
    owner = tmp_path / "owner"
    (owner / ".config" / "kilo" / "plugin").mkdir(parents=True)
    (owner / ".config" / "kilo" / "AGENTS.md").write_text("# Global engineering standards\n", encoding="utf-8")
    (owner / ".config" / "kilo" / "plugin" / "other-project-guard.js").write_text("x", encoding="utf-8")
    (owner / ".config" / "kilo" / "kilo.jsonc").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(owner))
    env = {"USERPROFILE": str(owner)}
    orch.isolate_kilo_config_home(env, "R-1")
    k = Path(env["XDG_CONFIG_HOME"]) / "kilo"
    assert (k / "AGENTS.md").read_text(encoding="utf-8") == "# Global engineering standards\n"
    assert sorted(p.name for p in k.iterdir()) == ["AGENTS.md"]               # no global plugin or config


def test_rust_tasks_are_not_dispatched_to_low_workers(make_env, tmp_path):
    from test_mode1_preview import m1_env
    e = m1_env(make_env, tmp_path)
    e.add(e.task("R1", "done", write_scope=["apps/desktop/src-tauri/src/main.rs"]))
    e.drive(lambda: e.state_of("R1") == "DISPATCH_FAILED")
    ev = e.events("dispatch_failed", task="R1")
    assert ev and "not dispatched to Low workers" in ev[0]["error"]
    assert orch.rust_scope({"write_scope": ["Cargo.toml"]}) and orch.rust_scope({"write_scope": ["src/lib.rs"]})
    assert not orch.rust_scope({"write_scope": ["src/command_center/*.py", "apps/desktop/src/**"]})   # D26
