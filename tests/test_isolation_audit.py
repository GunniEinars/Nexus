"""R16A: regression coverage for test isolation from live NEXUS resources (GROQ §7, D110).

The audit and the per-path status table live in ``docs/operations/TEST_ISOLATION.md``. These tests are the negative
controls: a default test must see a disposable home and no credentials or live data root; the name-only hash check
proves a write to ``~/.dcc/slots`` lands in that disposable home; and the reasoned ``real_home`` opt-out must expose
the genuine home to the tests that need it.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import dcc
import orch


def _listing_hash(folder: Path) -> str:
    """Hash of the folder's entry *names* only. Contents are never opened or printed (R16A privacy bound)."""
    try:
        names = sorted(p.name for p in folder.iterdir())
    except OSError:
        return hashlib.sha256(b"<unreadable>").hexdigest()
    return hashlib.sha256("\x00".join(names).encode("utf-8")).hexdigest()


def test_every_test_gets_a_disposable_home():
    home = Path.home()
    assert home == Path(os.environ["USERPROFILE"])
    assert home == Path(os.environ["HOME"])
    assert home == Path(os.environ["APPDATA"]).parent.parent
    assert home == Path(os.environ["LOCALAPPDATA"]).parent.parent
    assert home.is_dir()
    assert home != conftest.REAL_HOME


def test_writing_home_slots_never_touches_the_real_home():
    """Negative control: with the fixture active, ``~/.dcc/slots/x.json`` stays inside the temporary home.

    The real slots folder is compared by a hash of its entry names before and after; names are read, contents are
    not, and nothing is printed. (A concurrent live supervisor could legitimately change the real listing during
    the comparison window; the suite runs without live dispatches, so that is the only remaining external race.)
    """
    real_slots = conftest.REAL_HOME / ".dcc" / "slots"
    before = _listing_hash(real_slots)

    slots = Path.home() / ".dcc" / "slots"
    slots.mkdir(parents=True)
    probe = slots / "isolation-audit-probe.json"
    probe.write_text("{}", encoding="utf-8")

    after = _listing_hash(real_slots)
    assert probe.is_file()
    assert before == after
    assert Path.home() != conftest.REAL_HOME


def test_no_live_data_root_is_visible():
    assert "DCC_DATA_ROOT" not in os.environ
    assert orch._data_root() is None
    assert dcc.data_root() == (Path.home() / ".dcc").resolve()


def test_provider_credentials_are_absent_in_every_test():
    present = sorted(name for name in os.environ if name.upper() in conftest._CREDENTIAL_UPPER)
    assert present == []


_PROBE_ENV = "R16A_CREDENTIAL_PROBE"


def test_credentials_from_the_outer_environment_are_removed():
    """Negative control: credentials set in an *outer* environment are absent inside the test.

    The outer environment cannot be changed from within the already-running test, so the test re-enters pytest once
    in a child process with four provider credentials set. The child loads this same conftest, and the probe branch
    asserts the fixture removed them. ``_PROBE_ENV`` prevents a second recursion.
    """
    if os.environ.get(_PROBE_ENV) == "1":
        for name in ("DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"):
            assert name not in os.environ
        assert not any(name.upper() in conftest._CREDENTIAL_UPPER for name in os.environ)
        return

    env = {**os.environ,
           _PROBE_ENV: "1",
           "DEEPSEEK_API_KEY": "outer-deepseek",
           "ANTHROPIC_API_KEY": "outer-anthropic",
           "OPENAI_API_KEY": "outer-openai",
           "GROQ_API_KEY": "outer-groq"}
    env.pop("PYTEST_CURRENT_TEST", None)
    node = f"{Path(__file__)}::test_credentials_from_the_outer_environment_are_removed"
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", node],
                       cwd=conftest.ROOT, env=env, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.real_home("R16A negative control: the reasoned opt-out must expose the genuine user home")
def test_real_home_marker_sees_the_real_user_home():
    assert Path.home() == conftest.REAL_HOME
    assert Path(os.environ["USERPROFILE"]) == conftest.REAL_HOME
    # The opt-out only restores the home; credentials stay scrubbed.
    assert "DEEPSEEK_API_KEY" not in os.environ
