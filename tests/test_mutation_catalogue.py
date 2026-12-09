"""D146 (owner mandate MUTATE): the mutation catalogue stays applicable, and the harness tells a killed mutation from
a survivor. A check counts as evidence only once `dcc gate mutate` has shown its test fail against the catalogued
breakage."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import mutation

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not a Git checkout (runtime snapshot)")
def test_every_catalogued_mutation_applies_exactly_once_and_names_its_tests():
    assert mutation.check_catalogue(ROOT) == []
    entries = mutation.load(ROOT)
    assert len(entries) >= 10                                            # the safety areas of D146
    for m in entries:
        for t in m["tests"]:
            assert (ROOT / t.split("::")[0]).is_file(), (m["id"], t)


def _repo(tmp_path: Path, test_body: str) -> Path:
    repo = tmp_path / "r"
    (repo / "tests").mkdir(parents=True)
    (repo / "guard.py").write_text("def allowed(x):\n    return x != 'bad'\n", encoding="utf-8")
    (repo / "tests" / "test_guard.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
        "import guard\n\n" + test_body, encoding="utf-8")
    (repo / "tests" / "mutations.json").write_text(json.dumps({"mutations": [
        {"id": "M1", "guards": "the bad value is refused", "file": "guard.py", "old": "x != 'bad'", "new": "True",
         "tests": ["tests/test_guard.py"]}]}), encoding="utf-8")
    for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit",
                                             "-q", "-m", "init"]):
        subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
    return repo


def _env():
    env = dict(os.environ)
    site = Path(sys.executable).parent.parent / f"{Path(sys.executable).parent.name}-test"
    if site.is_dir():
        env.update(PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
    return env


def test_a_check_that_notices_the_breakage_is_killed(tmp_path):
    repo = _repo(tmp_path, "def test_refuses():\n    assert not guard.allowed('bad')\n    assert guard.allowed('ok')\n")
    rec = mutation.run(repo, tmp_path / "out", _env())
    assert rec["verdict"] == "passed" and rec["results"][0]["verdict"] == "killed"
    assert rec["results"][0]["baseline"]["exit"] == 0 and rec["results"][0]["mutated"]["exit"] != 0
    assert not (tmp_path / "out" / "wt").exists()                         # the worktree is removed
    assert (repo / "guard.py").read_text(encoding="utf-8").count("x != 'bad'") == 1   # the repo is untouched


def test_a_vacuous_check_survives_and_fails_the_run(tmp_path):
    repo = _repo(tmp_path, "def test_vacuous():\n    for v in []:\n        assert not guard.allowed(v)\n")
    rec = mutation.run(repo, tmp_path / "out", _env())
    assert rec["verdict"] == "failed" and rec["results"][0]["verdict"] == "survived"


def test_a_stale_catalogue_entry_is_reported(tmp_path):
    repo = _repo(tmp_path, "def test_refuses():\n    assert not guard.allowed('bad')\n")
    (repo / "guard.py").write_text("def allowed(x):\n    return x not in ('bad',)\n", encoding="utf-8")
    assert any("occurs 0 times" in p for p in mutation.check_catalogue(repo))
