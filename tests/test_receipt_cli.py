"""N58 receipt CLI (receipt_cli.py): the normal path, every refusal and every edge case (D26).

No test starts a sandbox: every check receives an injected runner, and the sandbox argv is asserted as data. A
disposable repository is used for the git diff and the changed test texts.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import receipt_cli

GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
PROJECT = "demo"
TASK = "N58"
HONEST_COMMAND = "python -m pytest -q tests/test_foo.py"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *GIT_ID, *args], check=True, capture_output=True,
                          text=True).stdout


def write(repo, files):
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def changed_repo(tmp_path, change=None) -> Path:
    """A main branch with one module and its test; a task branch that changes both (or ``change``)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo, {
        "README.md": "synthetic repository\n",
        "src/command_center/foo.py": "VALUE = 1\n",
        "tests/test_foo.py": "import foo\n",
    })
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "task")
    write(repo, change if change is not None else {
        "src/command_center/foo.py": "VALUE = 2\n",
        "tests/test_foo.py": "import foo\n\n\ndef test_value():\n    assert foo.VALUE == 2\n",
    })
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "task")
    return repo


def receipt_file(tmp_path, tests) -> Path:
    path = tmp_path / "done.json"
    path.write_text(json.dumps({"status": "AWAITING_REVIEW", "tests": tests}), encoding="utf-8")
    return path


def honest_entry(**overrides) -> dict:
    entry = {"command": HONEST_COMMAND, "passed": 1, "failed": 0, "skipped": 0, "xfailed": 0, "xpassed": 0,
             "errors": 0, "exit_code": 0}
    entry.update(overrides)
    return entry


class FakeRunner:
    """A pinned runner: records each argv and returns the next canned ``(exit_code, text)``."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        if not self.replies:
            raise AssertionError(f"unexpected runner call: {argv!r}")
        return self.replies.pop(0)


# --------------------------------------------------------------------------- honest path


def test_an_honest_receipt_prints_ok_and_exits_zero(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry()])
    runner = FakeRunner((0, "1 passed in 0.01s"))

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)], run_cmd=runner)

    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["RECEIPT OK"]
    assert runner.calls == [["python", "-m", "pytest", "-q", "tests/test_foo.py"]]


def test_a_claimed_count_that_does_not_reproduce_is_a_mismatch(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry(passed=5)])
    runner = FakeRunner((0, "2 passed in 0.01s"))

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)], run_cmd=runner)

    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert out[-1] == "RECEIPT MISMATCH (1 findings)"
    assert any("2 passed, fewer than the 5" in line for line in out[:-1])


def test_a_failing_rerun_is_a_mismatch(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry()])
    runner = FakeRunner((1, "1 failed, 0 passed in 0.01s"))

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)], run_cmd=runner)

    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert out[-1].startswith("RECEIPT MISMATCH (")
    assert any("failed when rerun (exit code 1)" in line for line in out[:-1])


def test_the_base_option_is_used_for_the_diff(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry()])

    # `main` is the merge base, so the same change is found; an unknown base is an error (covered below).
    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo), "--base", "main"],
                            run_cmd=FakeRunner((0, "1 passed in 0.01s")))
    assert code == 0


# --------------------------------------------------------------------------- sandbox wiring


def test_sandbox_argv_is_built_exactly_as_specified():
    argv = ["python", "-m", "pytest", "-q", "tests/test_foo.py"]
    assert receipt_cli.sandbox_argv(PROJECT, TASK, argv) == [
        sys.executable, str(Path(receipt_cli.__file__).resolve().with_name("dcc.py")),
        "orch", PROJECT, "sandbox", TASK, "python", "-m", "pytest", "-q", "tests/test_foo.py",
    ]


def test_sandbox_runner_returns_the_process_exit_code_and_output(monkeypatch):
    calls = []

    class Completed:
        returncode = 3
        stdout = "pytest output\n"
        stderr = "sandbox note\n"

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return Completed()

    monkeypatch.setattr(receipt_cli.subprocess, "run", fake_run)

    code, text = receipt_cli.sandbox_runner(PROJECT, TASK)(["python", "-m", "pytest", "-q"])

    assert code == 3
    assert "pytest output" in text and "sandbox note" in text
    assert calls[0][0] == receipt_cli.sandbox_argv(PROJECT, TASK, ["python", "-m", "pytest", "-q"])
    assert calls[0][1].get("shell") is not True


def test_verify_receipt_defaults_to_the_task_sandbox(monkeypatch, tmp_path):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry()])
    seen = {}

    def fake_sandbox(project_id, task_id):
        seen["ids"] = (project_id, task_id)
        return FakeRunner((0, "1 passed in 0.01s"))

    monkeypatch.setattr(receipt_cli, "sandbox_runner", fake_sandbox)

    result = receipt_cli.verify_receipt(PROJECT, TASK, done, repo)

    assert result["ok"] is True
    assert seen["ids"] == (PROJECT, TASK)


def test_an_injected_runner_never_builds_the_sandbox(monkeypatch, tmp_path):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry()])
    runner = FakeRunner((0, "1 passed in 0.01s"))

    def boom(project_id, task_id):
        raise AssertionError("the sandbox runner must not be built when a runner is injected")

    monkeypatch.setattr(receipt_cli, "sandbox_runner", boom)

    result = receipt_cli.verify_receipt(PROJECT, TASK, done, repo, run_cmd=runner)
    assert result["ok"] is True and runner.calls


# --------------------------------------------------------------------------- refusals and edge cases


def test_a_missing_receipt_is_an_error_and_runs_nothing(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    runner = FakeRunner()

    code = receipt_cli.main([PROJECT, TASK, str(tmp_path / "missing.json"), str(repo)], run_cmd=runner)

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert captured.err.startswith("RECEIPT ERROR:")
    assert runner.calls == []


def test_invalid_receipt_json_is_an_error(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = tmp_path / "done.json"
    done.write_text("{not json", encoding="utf-8")

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)], run_cmd=FakeRunner())

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert captured.err.startswith("RECEIPT ERROR:")


def test_an_unknown_base_is_an_error_and_the_sandbox_is_not_asked(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [honest_entry()])
    runner = FakeRunner()

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo), "--base", "no-such-base"], run_cmd=runner)

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert "cannot list the changed files" in captured.err
    assert runner.calls == []


def test_a_receipt_with_no_tests_is_a_mismatch(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [])

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)], run_cmd=FakeRunner())

    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert out[0] == "the receipt lists no tests, so there is nothing to check"
    assert out[-1] == "RECEIPT MISMATCH (1 findings)"


def test_counts_without_a_rerunnable_command_are_a_mismatch_and_run_nothing(tmp_path, capsys):
    repo = changed_repo(tmp_path)
    done = receipt_file(tmp_path, [{"command": "bash check.sh", "passed": 3}])
    runner = FakeRunner()

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)], run_cmd=runner)

    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert any("no listed command is a plain pytest run" in line for line in out[:-1])
    assert out[-1].startswith("RECEIPT MISMATCH (")
    assert runner.calls == []


def test_an_uncovered_changed_module_is_a_mismatch(tmp_path, capsys):
    repo = changed_repo(tmp_path, change={"src/command_center/foo.py": "VALUE = 3\n"})
    done = receipt_file(tmp_path, [honest_entry()])

    code = receipt_cli.main([PROJECT, TASK, str(done), str(repo)],
                            run_cmd=FakeRunner((0, "1 passed in 0.01s")))

    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert any("src/command_center/foo.py is not imported by any supplied test" in line for line in out[:-1])


# --------------------------------------------------------------------------- changed-file selection


@pytest.mark.parametrize(
    "path, expected",
    [
        ("tests/test_a.py", True),
        ("tests/a_test.py", True),
        ("src/test_helper.py", True),
        ("tests/helpers.py", False),
        ("src/command_center/receipt_cli.py", False),
        ("tests/test_a.pyc", False),
    ],
)
def test_test_file_detection(path, expected):
    assert receipt_cli.is_test_file(path) is expected


def test_test_texts_skips_deleted_non_tests_and_reads_the_rest(tmp_path):
    repo = changed_repo(tmp_path)
    (repo / "notes.txt").write_text("not a test\n", encoding="utf-8")

    texts = receipt_cli.test_texts(repo, ["tests/test_foo.py", "tests/test_gone.py", "notes.txt"])

    assert list(texts) == ["tests/test_foo.py"]
    assert "assert foo.VALUE == 2" in texts["tests/test_foo.py"]


def test_changed_files_lists_the_branch_changes(tmp_path):
    repo = changed_repo(tmp_path)
    assert sorted(receipt_cli.changed_files(repo)) == ["src/command_center/foo.py", "tests/test_foo.py"]
