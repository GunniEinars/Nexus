"""D158: tests that need Medium integrity are skipped only in a suite that itself runs at Low (dcc-auto's merge gate,
which runs worker code at Low since D150). The canonical gate runs at Medium and must never skip them."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import conftest

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"


def test_the_canonical_suite_runs_at_medium_and_skips_nothing():
    assert conftest.running_at_low() is False


@pytest.mark.needs_medium
def test_a_needs_medium_test_runs_here():
    assert True  # if this were skipped at Medium the marker would hide real coverage


@pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")
@pytest.mark.needs_medium
def test_a_low_process_is_recognised_as_low(tmp_path):
    import lowil
    work = tmp_path / "w"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    probe = work / "probe.py"
    probe.write_text("import sys, ctypes; sys.path[:0] = [sys.argv[1], sys.argv[2]]\n"
                     "import conftest; open('level.txt', 'w').write(str(conftest.running_at_low()))\n", encoding="utf-8")
    p = lowil.spawn_low([sys.executable, str(probe), str(SRC), str(Path(__file__).parent)], cwd=str(work),
                        env=dict(os.environ))
    try:
        p.wait(60)
    finally:
        p.close()
    assert (work / "level.txt").read_text() == "True"
