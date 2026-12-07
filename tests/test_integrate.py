"""D102 (MORN §6): the scope gate runs before integration. An out-of-scope change cannot be merged through the normal
integration path without the owner's acceptance of exactly that file; the legitimate path (in-scope changes plus the
task report, or an accepted violation) merges (D26)."""
import json
import subprocess
from pathlib import Path

import pytest

import integrate as ig
from conftest import git

GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git("init", "-q", "-b", "main", str(path))
    (path / "src").mkdir()
    (path / "src" / "app.py").write_text("x = 1\n")
    (path / "README.md").write_text("readme\n")
    git("add", "-A", cwd=path)
    git(*GIT_ID, "commit", "-q", "-m", "init", cwd=path)
    return path


def _setup(tmp_path, files: dict[str, str], state="WORKER_DONE", scope=("src/feature.py",), **extra):
    project = _repo(tmp_path / "project")
    target = tmp_path / "target"
    subprocess.run(["git", "clone", "-q", str(project), str(target)], check=True)
    git("checkout", "-q", "-b", "t1-branch", cwd=project)
    for rel, text in files.items():
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_text(text)
    git("add", "-A", cwd=project)
    git(*GIT_ID, "commit", "-q", "-m", "work", cwd=project)
    git("checkout", "-q", "main", cwd=project)
    tasks = tmp_path / "tasks.json"
    tasks.write_text(json.dumps({"T1": {"state": state, "branch": "t1-branch", "write_scope": list(scope), **extra}}))
    return tasks, project, target


def _head(repo):
    return git("rev-parse", "HEAD", cwd=repo).strip()


def test_out_of_scope_change_is_refused_before_any_merge(tmp_path):
    tasks, project, target = _setup(tmp_path, {"src/feature.py": "ok\n", "README.md": "changed\n"})
    before = _head(target)
    with pytest.raises(ig.Refused, match="outside T1's write scope.*README.md"):
        ig.integrate(tasks, project, target, "T1")
    assert _head(target) == before                                          # nothing merged


def test_the_owners_acceptance_of_exactly_that_file_lets_it_merge(tmp_path):
    tasks, project, target = _setup(tmp_path, {"src/feature.py": "ok\n", "README.md": "changed\n"},
                                    scope_violation=["README.md"], scope_violation_accepted={"by": "cli"})
    out = ig.integrate(tasks, project, target, "T1")
    assert out["merged"] and (target / "README.md").read_text() == "changed\n"


def test_a_recorded_violation_without_acceptance_and_an_unlisted_file_are_both_refused(tmp_path):
    tasks, project, target = _setup(tmp_path, {"src/feature.py": "ok\n", "README.md": "changed\n"},
                                    scope_violation=["README.md"])            # recorded, not accepted
    with pytest.raises(ig.Refused):
        ig.integrate(tasks, project, target, "T1")
    tasks2, project2, target2 = _setup(tmp_path / "b", {"src/feature.py": "ok\n", "src/app.py": "x = 2\n"},
                                       scope_violation=["README.md"], scope_violation_accepted={"by": "cli"})
    with pytest.raises(ig.Refused, match="src/app.py"):                     # acceptance covers only listed files
        ig.integrate(tasks2, project2, target2, "T1")


def test_in_scope_work_and_its_report_merge(tmp_path):
    tasks, project, target = _setup(tmp_path, {"src/feature.py": "ok\n", "reports/T1.md": "report\n"})
    assert ig.integrate(tasks, project, target, "T1", dry_run=True) == {"task": "T1", "merged": False,
                                                                         "dry_run": True, "files": 2}
    out = ig.integrate(tasks, project, target, "T1")
    assert out["merged"] and (target / "src" / "feature.py").exists()
    assert ig.integrate(tasks, project, target, "T1")["reason"] == "already integrated"


@pytest.mark.parametrize("state", ["RUNNING", "WORKER_FAILED", "READY"])
def test_unfinished_or_failed_tasks_are_refused(tmp_path, state):
    tasks, project, target = _setup(tmp_path, {"src/feature.py": "ok\n"}, state=state)
    with pytest.raises(ig.Refused, match=state):
        ig.integrate(tasks, project, target, "T1")


def test_uncommitted_target_changes_to_merged_files_are_refused(tmp_path):
    tasks, project, target = _setup(tmp_path, {"src/feature.py": "ok\n"})
    (target / "src" / "feature.py").write_text("local edit\n")
    git("add", "src/feature.py", cwd=target)
    with pytest.raises(ig.Refused, match="uncommitted"):
        ig.integrate(tasks, project, target, "T1")
