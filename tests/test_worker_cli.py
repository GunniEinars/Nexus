"""D116 (SD44): workers reach only the lane locks, through a small entry point the content-free guard can judge by what
actually runs; the legitimate lane request works and every other supervisor command is refused."""
import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"


def run(e, *args):
    env = dict(os.environ, ADCC_CONFIG=str(e.config_file))
    return subprocess.run([sys.executable, str(SRC / "worker_cli.py"), *args], capture_output=True, text=True,
                          env=env, timeout=60)


def test_lane_commands_work_and_nothing_else_is_reachable(env):
    r = run(env, "heavy", "acquire", "--package", "T1", "--summary", "suite")
    assert r.returncode == 0, r.stderr
    assert run(env, "heavy", "show").returncode == 0
    assert run(env, "heavy", "release", "--package", "T1").returncode == 0
    for denied in (["status"], ["set", "T1", "MERGED"], ["resume"], ["gate"], []):
        r = run(env, *denied)
        assert r.returncode == 2 and "only `heavy" in r.stderr, denied


def test_the_entry_point_contains_no_folder_walking_code():
    text = (SRC / "worker_cli.py").read_text(encoding="utf-8")
    for needle in ("os.walk", "rglob", "scandir", "Path.home", "expanduser", "copytree", "listdir"):
        assert needle not in text


def test_worker_prompts_name_the_entry_point(env):
    import make_task  # noqa: F401 - the placeholder table lives in make_task.main
    src = (SRC / "make_task.py").read_text(encoding="utf-8")
    assert '"ORCH": (here / "worker_cli.py")' in src
