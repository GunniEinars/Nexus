"""D118 (R18A R1/R4): a task's worktree is validated at creation and again at launch and in the runner. A relative,
empty, broad-root or protected-tree worktree is refused before any worktree, runner or agent exists; a normal absolute
worktree under the project's worktree parent passes (D26)."""
import pytest

import orch


@pytest.mark.parametrize("bad", ["", ".", "../x", "relative/dir", "C:/", "C:\\", "C:/Users", "C:/Users/tester",
                                 "C:/Users/tester/OneDrive - Corp/proj", "C:/Users/tester/Documents/proj",
                                 "C:/Users/tester/Desktop", "\\\\server\\share", None])
def test_unconfined_worktrees_are_refused(bad):
    assert orch.worktree_refusal(bad) and orch.worktree_refusal(bad).startswith("worktree_not_confined")


def test_the_profile_root_is_refused_and_normal_worktrees_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert orch.worktree_refusal(str(tmp_path / "home")) is not None
    assert orch.worktree_refusal(str(tmp_path / "ws" / "wt-r1-feature")) is None
    assert orch.worktree_refusal("C:/Users/tester/Build/proj/worktrees/wt-a") is None
    assert orch.worktree_refusal("D:/work/nexus/wt-a") is None


def test_add_task_refuses_before_anything_exists_and_accepts_a_normal_task(env):
    t = env.task("W1", "done")
    bad = dict(t, id="W2", worktree=".")
    with pytest.raises(SystemExit, match="worktree_not_confined"):
        orch.add_task(bad)
    assert "W2" not in env.tasks()
    env.add(t)                                                     # the legitimate path
    env.drive(lambda: env.state_of("W1") == "MERGED" or env.state_of("W1") in ("WORKER_DONE", "ACCEPTED"))
    env.wait_runners_gone()


def test_a_tampered_task_record_is_refused_at_launch(env):
    t = env.task("W3", "done")
    env.add(t)
    tasks = env.tasks()
    import json
    tasks["W3"]["worktree"] = "C:/"
    (env.state / "tasks.json").write_text(json.dumps(tasks, indent=2), encoding="utf-8")
    env.drive(lambda: env.state_of("W3") not in ("READY", "RUNNING"))
    assert env.state_of("W3") in ("DISPATCH_FAILED", "FAILED", "BLOCKED", "RETRY_WAIT")
    reasons = [json.dumps(ev) for ev in env.events(task="W3") if ev["kind"] in ("dispatch_failed", "worker_failed")]
    assert any("worktree_not_confined" in r for r in reasons), reasons       # D146: refused for this reason
    env.wait_runners_gone()
