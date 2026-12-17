"""R14E: the mutation pilot copies the repository, never writes it, reports a known-killed mutant as killed, and
refuses a target path outside its temporary copy."""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

# A development tool, not runtime: runtime snapshots (dcc SNAPSHOT_PATHS) do not ship tools/, so promotion skips this.
mp = pytest.importorskip("mutation_pilot", reason="tools/ is not part of a runtime snapshot")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


def _status() -> str:
    return _git("status", "--porcelain", "--untracked-files=all")


@pytest.fixture(scope="module")
def pilot_run():
    """One pilot run shared by the isolation and kill assertions (the nested pytest run is the expensive part)."""
    before = _status()
    report = mp.run_pilot(
        repo_root=ROOT,
        targets=[{"module": "integrate", "function": "check", "test": "tests/test_integrate.py"}],
        max_mutants=1,
        timeout_seconds=600,  # 180 s timed out once under a loaded gate (13 Dec); the verdict, not the speed, is tested
        total_seconds=900,
    )
    after = _status()
    return report, before, after


def test_the_repository_is_unchanged_after_a_run(pilot_run):
    report, before, after = pilot_run
    assert report["mutants"], "the pilot executed no mutant"
    assert report["mutants"][0]["status"] == "killed"
    assert after == before, "the mutation pilot changed the repository (git status differs)"


def test_a_known_killed_mutant_is_reported_killed(pilot_run):
    report, _, _ = pilot_run
    first = report["mutants"][0]
    # Flipping `not in INTEGRABLE` (integrate.check:000) breaks the legitimate integration path.
    assert first["operator"] == "flip_comparison"
    assert first["status"] == "killed"
    assert isinstance(first["exit_code"], int) and first["exit_code"] != 0
    assert report["summary"]["killed"] == 1 and report["summary"]["kill_rate"] == 1.0


def test_the_runner_refuses_a_target_outside_the_temporary_copy(tmp_path):
    with pytest.raises(mp.PilotError, match="outside the temporary copy"):
        mp.run_pilot(repo_root=ROOT, workdir=tmp_path, max_mutants=1,
                     targets=[{"module": "../escape", "function": "check", "test": "tests/test_integrate.py"}])
    with pytest.raises(mp.PilotError, match="outside the temporary copy"):
        mp.run_pilot(repo_root=ROOT, workdir=tmp_path, max_mutants=1,
                     targets=[{"module": str(ROOT / "src" / "command_center" / "integrate.py"),
                               "function": "check", "test": "tests/test_integrate.py"}])
    with pytest.raises(mp.PilotError, match="outside the temporary copy"):
        mp.run_pilot(repo_root=ROOT, workdir=tmp_path, max_mutants=1,
                     targets=[{"module": "integrate", "function": "check", "test": "../test_integrate.py"}])


def test_the_copy_working_directory_must_be_outside_the_repository():
    with pytest.raises(mp.PilotError, match="outside the repository"):
        mp.run_pilot(repo_root=ROOT, workdir=ROOT / "tools", max_mutants=1)


def test_mutations_are_single_span_and_parse():
    source = (ROOT / "src" / "command_center" / "integrate.py").read_text(encoding="utf-8")
    mutations = mp.mutations_for("integrate", "check", source, ast.parse(source))
    assert {m.operator for m in mutations} <= {"flip_comparison", "negate_condition", "boolean_return",
                                               "delete_guard"}
    for mutation in mutations:
        mutated = mp.apply_mutation(source, mutation)
        assert mutated != source
        ast.parse(mutated)


def test_all_four_operators_are_generated_for_a_synthetic_function():
    source = (
        "def f(x):\n"
        "    if x < 0:\n"
        "        raise ValueError('negative')\n"
        "    if not x:\n"
        "        return True\n"
        "    return False\n"
    )
    mutations = mp.mutations_for("synthetic", "f", source, ast.parse(source))
    operators = {m.operator for m in mutations}
    assert {"flip_comparison", "negate_condition", "boolean_return", "delete_guard"} <= operators
    for mutation in mutations:
        ast.parse(mp.apply_mutation(source, mutation))
