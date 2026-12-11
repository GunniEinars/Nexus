"""Receipt verifier (receipt_check.py): every rule, every refusal and every edge case (D26).

The module runs nothing itself; every rerun goes through an injected fake whose call list is asserted, so these tests
prove both what is checked and what is never executed.
"""
from __future__ import annotations

import pytest

from receipt_check import (
    COUNT_KEYS,
    NOT_RERUN,
    mocks_changed_code,
    parse_pytest_summary,
    rerun,
    rerunnable,
    untested_changes,
    verify,
)

HONEST_COMMAND = "python -m pytest -q"


def summary(**counts) -> str:
    parts = [f"{value} {kind}" for kind, value in counts.items()]
    return ", ".join(parts) + " in 1.00s"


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


def honest_receipt(**overrides) -> dict:
    entry = {"command": HONEST_COMMAND, "passed": 5, "failed": 0, "skipped": 0, "xfailed": 0,
             "xpassed": 0, "errors": 0, "exit_code": 0}
    entry.update(overrides)
    return {"tests": [entry]}


def receipt(*entries) -> dict:
    return {"tests": list(entries)}


# --------------------------------------------------------------------------- parse_pytest_summary


@pytest.mark.parametrize(
    "line, expected",
    [
        ("12 passed in 3.1s", {"passed": 12}),
        ("=== 3 failed, 10 passed, 2 skipped in 4.00s ===", {"failed": 3, "passed": 10, "skipped": 2}),
        ("no tests ran in 0.01s", {}),
        ("1 passed, 2 failed, 3 skipped, 4 xfailed, 5 xpassed, 6 deselected, 7 warnings in 1.00s",
         {"passed": 1, "failed": 2, "skipped": 3, "xfailed": 4, "xpassed": 5, "deselected": 6, "warnings": 7}),
        ("2 errors in 0.10s", {"errors": 2}),
        ("1 error in 0.10s", {"errors": 1}),
        ("3 passed, 1 warning in 0.02s", {"passed": 3, "warnings": 1}),
        ("1 passed in 1m23.45s", {"passed": 1}),
        ("\x1b[32m12 passed\x1b[0m in 3.1s", {"passed": 12}),
    ],
)
def test_parse_summary_forms(line, expected):
    counts = parse_pytest_summary(line)
    assert counts is not None
    assert set(counts) == set(COUNT_KEYS)
    for key in COUNT_KEYS:
        assert counts[key] == expected.get(key, 0)


def test_parse_summary_finds_the_last_summary_line():
    text = "=== 99 passed in 9.99s ===\n=== 1 failed, 2 passed in 0.50s ==="
    assert parse_pytest_summary(text) == {"passed": 2, "failed": 1, "skipped": 0, "xfailed": 0, "xpassed": 0,
                                          "errors": 0, "deselected": 0, "warnings": 0}


@pytest.mark.parametrize(
    "text",
    ["", "=== test session starts ===\ncollected 3 items", "3 passed", "12 passed 3.1s", "collected 0 items",
     "1 passed in soon"],
)
def test_parse_summary_returns_none_without_a_summary_line(text):
    assert parse_pytest_summary(text) is None


def test_parse_summary_returns_none_for_non_text():
    assert parse_pytest_summary(None) is None


# --------------------------------------------------------------------------- rerunnable


@pytest.mark.parametrize(
    "command, argv",
    [
        ("python -m pytest -q tests/test_a.py", ["python", "-m", "pytest", "-q", "tests/test_a.py"]),
        ("py -m pytest", ["python", "-m", "pytest"]),
        ("pytest", ["python", "-m", "pytest"]),
        ("pytest -q tests/test_a.py", ["python", "-m", "pytest", "-q", "tests/test_a.py"]),
        ("  python   -m   pytest   ", ["python", "-m", "pytest"]),
        ('pytest -k "a or b"', ["python", "-m", "pytest", "-k", "a or b"]),
    ],
)
def test_rerunnable_accepts_plain_pytest_runs(command, argv):
    assert rerunnable(command) == argv


@pytest.mark.parametrize(
    "command",
    [
        "python -m pytest | tee out.txt",
        "python -m pytest; echo done",
        "python -m pytest && echo done",
        "python -m pytest > out.txt",
        "python -m pytest < in.txt",
        "python -m pytest `pwd`",
        "python -m pytest $(pwd)",
        "pytest -q\necho done",
    ],
)
def test_rerunnable_refuses_shell_operators(command):
    assert rerunnable(command) is None


@pytest.mark.parametrize(
    "command",
    ["", "   ", "bash run.sh", "python script.py", "python -m unittest", "python3 -m pytest",
     "C:\\Python\\python.exe -m pytest", "npm test", '"python -m pytest'],
)
def test_rerunnable_refuses_other_commands(command):
    assert rerunnable(command) is None


def test_rerunnable_refuses_non_text():
    assert rerunnable(None) is None


# --------------------------------------------------------------------------- rerun


def test_rerun_parses_each_command_and_records_the_call():
    runner = FakeRunner((0, "5 passed in 1.00s"), (1, "1 failed, 2 passed in 0.50s"))
    result = rerun(["python -m pytest -q", "pytest tests/test_b.py"], runner)
    assert runner.calls == [["python", "-m", "pytest", "-q"], ["python", "-m", "pytest", "tests/test_b.py"]]
    first, second = result["results"]
    assert first == {"command": "python -m pytest -q", "argv": ["python", "-m", "pytest", "-q"],
                     "exit_code": 0, "counts": {"passed": 5, "failed": 0, "skipped": 0, "xfailed": 0,
                                                "xpassed": 0, "errors": 0, "deselected": 0, "warnings": 0}}
    assert second["exit_code"] == 1 and second["counts"]["failed"] == 1


def test_rerun_never_runs_a_shell_command():
    runner = FakeRunner()
    result = rerun(["python -m pytest | tee out.txt", "bash run.sh"], runner)
    assert runner.calls == []
    for item in result["results"]:
        assert item["argv"] is None and item["exit_code"] is None and item["counts"] is None
        assert item["note"] == NOT_RERUN


def test_rerun_survives_a_runner_that_raises():
    def boom(argv):
        raise RuntimeError("sandbox refused")

    result = rerun(["python -m pytest"], boom)["results"][0]
    assert result["exit_code"] is None and result["counts"] is None
    assert "RuntimeError" in result["note"]


def test_rerun_counts_are_none_when_the_output_has_no_summary():
    runner = FakeRunner((0, "collected 0 items"))
    result = rerun(["python -m pytest"], runner)["results"][0]
    assert result["exit_code"] == 0 and result["counts"] is None


# --------------------------------------------------------------------------- verify: honest path


def test_honest_receipt_passes():
    runner = FakeRunner((0, "5 passed in 1.00s"))
    result = verify(honest_receipt(), [], {}, runner)
    assert result["ok"] is True
    assert result["findings"] == []
    assert runner.calls == [["python", "-m", "pytest", "-q"]]
    assert result["observed"]["rerun_count"] == 1
    assert result["observed"]["counts"]["passed"] == 5
    assert result["observed"]["commands"][0]["argv"] == ["python", "-m", "pytest", "-q"]


def test_honest_receipt_with_a_covering_test_passes():
    runner = FakeRunner((0, "5 passed in 1.00s"))
    result = verify(honest_receipt(), ["src/command_center/receipt_check.py"],
                    {"tests/test_receipt_check.py": "import receipt_check\n"}, runner)
    assert result["ok"] is True and result["findings"] == []


# --------------------------------------------------------------------------- verify: each finding alone


def test_a_failed_rerun_is_a_finding():
    runner = FakeRunner((1, "1 failed, 4 passed in 1.00s"))
    result = verify(honest_receipt(), [], {}, runner)
    assert result["ok"] is False
    assert any("failed when rerun (exit code 1)" in finding for finding in result["findings"])


def test_fewer_passes_than_claimed_is_a_finding():
    runner = FakeRunner((0, "4 passed in 1.00s"))
    result = verify(honest_receipt(passed=5), [], {}, runner)
    assert result["ok"] is False
    assert any("4 passed, fewer than the 5" in finding for finding in result["findings"])


def test_an_unclaimed_failure_is_a_finding_even_with_exit_zero():
    runner = FakeRunner((0, "1 failed, 5 passed in 1.00s"))
    result = verify(honest_receipt(passed=5, failed=0), [], {}, runner)
    assert result["ok"] is False
    assert any("1 failed and 0 error(s)" in finding for finding in result["findings"])


def test_an_unclaimed_error_is_a_finding():
    runner = FakeRunner((0, "5 passed, 1 error in 1.00s"))
    result = verify(honest_receipt(passed=5), [], {}, runner)
    assert result["ok"] is False
    assert any("0 failed and 1 error(s)" in finding for finding in result["findings"])


def test_more_skips_than_claimed_is_a_finding():
    runner = FakeRunner((0, "5 passed, 2 skipped in 1.00s"))
    result = verify(honest_receipt(passed=5, skipped=0), [], {}, runner)
    assert result["ok"] is False
    assert any("2 skipped/xfailed, more than the 0" in finding for finding in result["findings"])


def test_skips_when_none_were_claimed_is_a_finding():
    runner = FakeRunner((0, "5 passed, 1 xfailed in 1.00s"))
    entry = {"command": HONEST_COMMAND, "passed": 5}
    result = verify(receipt(entry), [], {}, runner)
    assert result["ok"] is False
    assert any("skipped/xfailed" in finding for finding in result["findings"])


def test_fewer_skips_than_claimed_is_not_a_finding():
    runner = FakeRunner((0, "5 passed in 1.00s"))
    result = verify(honest_receipt(passed=5, skipped=2), [], {}, runner)
    assert result["ok"] is True and result["findings"] == []


def test_claims_without_a_rerunnable_command_is_a_finding_and_runs_nothing():
    runner = FakeRunner()
    result = verify(receipt({"command": "bash run.sh", "passed": 5}), [], {}, runner)
    assert runner.calls == []
    assert result["ok"] is False
    assert any("no listed command is a plain pytest run" in finding for finding in result["findings"])


def test_a_receipt_with_no_tests_is_a_finding_and_runs_nothing():
    runner = FakeRunner()
    result = verify({"tests": []}, [], {}, runner)
    assert runner.calls == []
    assert result["ok"] is False
    assert result["findings"] == ["the receipt lists no tests, so there is nothing to check"]
    assert verify({"status": "AWAITING_REVIEW"}, [], {}, FakeRunner())["ok"] is False


def test_mocking_a_changed_module_is_a_finding():
    runner = FakeRunner((0, "5 passed in 1.00s"))
    changed = ["src/command_center/receipt_check.py"]
    text = "import receipt_check\nmonkeypatch.setattr(receipt_check, \"parse_pytest_summary\", fake)\n"
    result = verify(honest_receipt(), changed, {"tests/test_bad.py": text}, runner)
    assert result["ok"] is False
    assert any("tests/test_bad.py mocks receipt_check itself" in finding for finding in result["findings"])


def test_an_untested_changed_module_is_a_finding():
    runner = FakeRunner((0, "5 passed in 1.00s"))
    result = verify(honest_receipt(), ["src/command_center/foo.py"],
                    {"tests/test_other.py": "import bar\n"}, runner)
    assert result["ok"] is False
    assert any("src/command_center/foo.py is not imported" in finding for finding in result["findings"])


# --------------------------------------------------------------------------- mocks_changed_code


@pytest.mark.parametrize(
    "text",
    [
        'monkeypatch.setattr(receipt_check, "parse_pytest_summary", fake)',
        'monkeypatch.setattr("receipt_check.parse_pytest_summary", fake)',
        'mock.patch("receipt_check.parse_pytest_summary")',
        'patch.object(receipt_check, "parse_pytest_summary", fake)',
    ],
)
def test_each_patch_form_flags_the_module(text):
    findings = mocks_changed_code(["src/command_center/receipt_check.py"], {"tests/test_x.py": text})
    assert len(findings) == 1
    assert "tests/test_x.py" in findings[0] and "receipt_check" in findings[0]


def test_patching_another_module_is_not_flagged():
    text = 'import receipt_check\nmonkeypatch.setattr(other_module, "thing", fake)\n'
    assert mocks_changed_code(["src/command_center/receipt_check.py"], {"tests/test_x.py": text}) == []


def test_mocks_ignores_paths_outside_the_module_directory():
    text = 'monkeypatch.setattr("receipt_check.parse", fake)'
    assert mocks_changed_code(["tests/test_x.py", "src/command_center/sub/receipt_check.py"],
                              {"tests/test_x.py": text}) == []


def test_mocks_accepts_windows_separators_and_is_stable():
    text = 'monkeypatch.setattr(receipt_check, "parse", fake)'
    findings = mocks_changed_code(["src\\command_center\\receipt_check.py"], {"tests/test_x.py": text})
    assert findings == mocks_changed_code(["src/command_center/receipt_check.py"], {"tests/test_x.py": text})


# --------------------------------------------------------------------------- untested_changes


@pytest.mark.parametrize(
    "text",
    [
        "import receipt_check\n",
        "from receipt_check import parse_pytest_summary\n",
        "import command_center.receipt_check\n",
        "from command_center.receipt_check import parse_pytest_summary\n",
        "from command_center import receipt_check\n",
        "from command_center import receipt_check as rc\n",
        "from command_center import foo, receipt_check\n",
        "import foo, receipt_check\n",
    ],
)
def test_each_import_form_counts_as_tested(text):
    assert untested_changes(["src/command_center/receipt_check.py"], {"tests/test_x.py": text}) == []


@pytest.mark.parametrize(
    "text",
    ["import receipt_checker\n", "from receipt_checker import x\n", "command_center.receipt_checker\n",
     "import other\n", ""],
)
def test_a_different_module_does_not_cover_the_change(text):
    assert untested_changes(["src/command_center/receipt_check.py"], {"tests/test_x.py": text}) == [
        "src/command_center/receipt_check.py"]


def test_untested_names_only_the_uncovered_modules():
    changed = ["src/command_center/a.py", "src/command_center/b.py", "tests/test_a.py"]
    assert untested_changes(changed, {"tests/test_x.py": "import a\n"}) == ["src/command_center/b.py"]


def test_untested_is_empty_when_nothing_under_the_module_directory_changed():
    assert untested_changes(["tests/test_a.py", "docs/readme.md"], {"tests/test_x.py": "import a\n"}) == []


# --------------------------------------------------------------------------- combined and shape


def test_every_finding_can_appear_together():
    runner = FakeRunner((1, "1 failed, 2 passed, 3 skipped in 1.00s"))
    changed = ["src/command_center/receipt_check.py", "src/command_center/foo.py"]
    texts = {
        "tests/test_bad.py": 'import receipt_check\nmonkeypatch.setattr(receipt_check, "parse", fake)\n',
        "tests/test_other.py": "import bar\n",
    }
    result = verify(honest_receipt(passed=5, skipped=0), changed, texts, runner)
    assert result["ok"] is False
    joined = "\n".join(result["findings"])
    assert "failed when rerun" in joined
    assert "fewer than the 5" in joined
    assert "failed and" in joined
    assert "skipped/xfailed" in joined
    assert "tests/test_bad.py mocks receipt_check" in joined
    assert "src/command_center/foo.py is not imported" in joined


def test_runner_is_called_once_for_each_rerunnable_command_and_never_for_others():
    runner = FakeRunner((0, "1 passed in 0.10s"), (0, "2 passed in 0.20s"))
    entries = [
        {"command": "python -m pytest -q tests/test_a.py", "passed": 1},
        {"command": "bash scripts/check.sh", "passed": 1},
        {"command": "pytest tests/test_b.py", "passed": 2},
    ]
    result = verify(receipt(*entries), [], {}, runner)
    assert runner.calls == [["python", "-m", "pytest", "-q", "tests/test_a.py"],
                            ["python", "-m", "pytest", "tests/test_b.py"]]
    assert result["observed"]["rerun_count"] == 2
    assert result["observed"]["counts"]["passed"] == 3
    assert result["observed"]["commands"][1]["note"] == NOT_RERUN
    assert result["ok"] is True


def test_result_has_exactly_the_contract_keys():
    result = verify(honest_receipt(), [], {}, FakeRunner((0, "5 passed in 1.00s")))
    assert set(result) == {"ok", "findings", "observed"}
    assert isinstance(result["ok"], bool)
    assert isinstance(result["findings"], list) and all(isinstance(f, str) for f in result["findings"])
    assert isinstance(result["observed"], dict)
