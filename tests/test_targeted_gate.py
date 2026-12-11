"""G2: the targeted merge gate runs the tests selected for the merge's changes, the full suite for core changes, and
fails when any step fails."""
import subprocess
import sys
from pathlib import Path

import targeted_gate as tg

GID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), *GID, *a], check=True, capture_output=True)


def write(repo, files):
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")


def merged_repo(tmp_path, change: dict) -> Path:
    """main with a module, its test and the smoke files; a task branch with `change`, merged --no-ff."""
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo, {"src/command_center/foo.py": "X = 1\n", "src/command_center/bar.py": "Y = 1\n",
                 "tests/test_foo.py": "import foo\n", "tests/test_bar.py": "import bar\n",
                 "tests/test_docs_integrity.py": "", "tests/test_mutation_catalogue.py": "",
                 "apps/desktop/src/x/Panel.tsx": "export const P = 1\n",
                 "apps/desktop/src/x/Panel.test.tsx": 'import { P } from "./Panel";\n'})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "task")
    write(repo, change)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "task")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "task", "-m", "merge")
    return repo


def test_a_module_change_runs_its_tests_and_the_smoke_set_only(tmp_path):
    repo = merged_repo(tmp_path, {"src/command_center/foo.py": "X = 2\n"})
    steps, reason = tg.plan(repo, python="py")
    assert steps == [["py", *tg.PYTEST, "tests/test_docs_integrity.py", "tests/test_foo.py",
                      "tests/test_mutation_catalogue.py"]]
    assert "targeted" in reason


def test_a_core_change_runs_the_full_suite(tmp_path):
    repo = merged_repo(tmp_path, {"src/command_center/orch.py": "Z = 1\n"})
    steps, reason = tg.plan(repo, python="py")
    assert steps == [["py", *tg.PYTEST]] and "full test suite" in reason


def test_a_desktop_change_runs_vitest_for_it_and_tsc(tmp_path):
    repo = merged_repo(tmp_path, {"apps/desktop/src/x/Panel.tsx": "export const P = 2\n"})
    steps, _ = tg.plan(repo, python="py")
    assert steps[1][0] == "@apps/desktop" and steps[1][2:] == ["test", "--", "src/x/Panel.test.tsx", "--fsModuleCache=false"]
    assert steps[2][0] == "@apps/desktop" and steps[2][2:] == ["tsc", "--noEmit"]


def test_any_failing_step_fails_the_gate_and_a_passing_run_passes(tmp_path):
    ok = [sys.executable, "-c", "pass"]
    bad = [sys.executable, "-c", "raise SystemExit(3)"]
    assert tg.run(tmp_path, [ok, ok]) == 0                     # D26: the legitimate path passes
    assert tg.run(tmp_path, [ok, bad, ok]) == 3
    assert tg.run(tmp_path, [bad, ok]) == 3                    # a later pass never hides an earlier failure
