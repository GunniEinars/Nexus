"""D167: a known_flaky test that fails once passes on its one tracked retry; an unlabelled failing test still fails;
a labelled test that fails twice still fails."""
import os
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent

CASES = """
import pytest
from pathlib import Path

COUNT = Path(__file__).with_name("count.txt")

def bump():
    n = int(COUNT.read_text()) if COUNT.exists() else 0
    COUNT.write_text(str(n + 1))
    return n + 1

@pytest.mark.known_flaky("demo")
def test_flaky_once():
    assert bump() > 1

@pytest.mark.known_flaky("demo")
def test_always_fails_even_when_labelled():
    assert False

def test_unlabelled_failure_is_not_retried():
    assert False
"""


def test_one_tracked_retry_only_for_labelled_tests(tmp_path):
    (tmp_path / "test_cases.py").write_text(CASES, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(TESTS), os.environ.get("PYTHONPATH", "")]))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "flaky_plugin", "-p", "no:cacheprovider",
                        "--rootdir", str(tmp_path), str(tmp_path / "test_cases.py")], capture_output=True, text=True,
                       env=env, timeout=120, cwd=str(tmp_path))
    out = r.stdout
    assert "2 failed, 1 passed" in out, out[-1500:]
    assert "test_flaky_once" not in out.split("short test summary")[-1]          # passed on its retry
