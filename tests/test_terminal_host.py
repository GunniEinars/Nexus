"""D90: the task-sandbox terminal runs its shell at Low integrity in a clone of the task's committed HEAD, never in
the trusted worktree; the exit code is the shell's; the clone is removed afterwards; bad ids are refused."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Low integrity")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import terminal_host  # noqa: E402

SHELL = r'''
import os, subprocess, sys
w = os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe")
low = "Low Mandatory Level" in subprocess.run([w, "/groups"], capture_output=True, text=True).stdout
try:
    open(os.environ["TRUSTED_PROBE"], "w").write("x"); wrote = True
except (OSError, KeyError):
    wrote = False
secret = "DEEPSEEK_API_KEY" in os.environ
open("result.txt", "w").write(f"low={low} wrote={wrote} committed={os.path.exists('committed.txt')} secret={secret}")
import shutil; shutil.copy("result.txt", os.environ["OUT_COPY"]) if "OUT_COPY" in os.environ else None
sys.exit(7)
'''


def git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)


@pytest.mark.needs_medium
def test_task_sandbox_shell_runs_low_in_a_clone(tmp_path, monkeypatch):
    wt = tmp_path / "wt"
    wt.mkdir()
    git(wt, "init", "-q", "-b", "main")
    git(wt, "config", "user.email", "t@x.invalid")
    git(wt, "config", "user.name", "t")
    (wt / "shell.py").write_text(SHELL, encoding="utf-8")
    (wt / "committed.txt").write_text("c", encoding="utf-8")
    git(wt, "add", ".")
    git(wt, "commit", "-q", "-m", "c")
    (wt / "uncommitted.txt").write_text("u", encoding="utf-8")
    monkeypatch.setattr(terminal_host, "task_worktree", lambda d, p, t: (wt, "main"))
    probe = wt / "pwned.txt"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "must-not-pass")
    seen = {}
    import lowpreview
    real_env = lowpreview.low_env

    def env_spy(folder, extra):
        env = real_env(folder, extra)
        env["TRUSTED_PROBE"] = str(probe)
        seen["folder"] = folder
        return env

    monkeypatch.setattr(lowpreview, "low_env", env_spy)
    code = terminal_host.run("proj-x", "T1", tmp_path / "data", root=tmp_path / "terms",
                             argv=[sys.executable, "shell.py"], msys_dlls=[], inherit_console=False)
    assert code == 7                                            # the shell's own exit code
    assert not probe.exists()                                   # trusted worktree not writable from the sandbox
    assert not seen["folder"].exists()                          # clone removed afterwards
    assert (wt / "uncommitted.txt").exists()                    # the trusted worktree is untouched


def test_task_sandbox_result_is_low_and_without_credentials(tmp_path, monkeypatch):
    wt = tmp_path / "wt"
    wt.mkdir()
    git(wt, "init", "-q", "-b", "main")
    git(wt, "config", "user.email", "t@x.invalid")
    git(wt, "config", "user.name", "t")
    (wt / "shell.py").write_text(SHELL, encoding="utf-8")
    (wt / "committed.txt").write_text("c", encoding="utf-8")
    git(wt, "add", ".")
    git(wt, "commit", "-q", "-m", "c")
    monkeypatch.setattr(terminal_host, "task_worktree", lambda d, p, t: (wt, "main"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "must-not-pass")
    out = tmp_path / "out"
    out.mkdir()
    import lowil
    lowil.set_label(out, "LW", no_write_up=True)                  # a Low-writable place to report back
    import lowpreview
    real_env = lowpreview.low_env
    monkeypatch.setattr(lowpreview, "low_env", lambda f, e: {**real_env(f, e), "OUT_COPY": str(out / "r.txt")})
    terminal_host.run("proj-x", "T1", tmp_path / "data", root=tmp_path / "terms",
                      argv=[sys.executable, "shell.py"], msys_dlls=[], inherit_console=False)
    text = (out / "r.txt").read_text()
    assert "low=True" in text and "committed=True" in text and "secret=False" in text, text


@pytest.mark.parametrize("project,task", [("Bad", "T1"), ("proj", "../x"), ("proj", ".."), ("p", "T1")])
def test_invalid_ids_are_refused(project, task, tmp_path):
    with pytest.raises(ValueError):
        terminal_host.task_worktree(tmp_path, project, task)


def test_sweep_removes_only_clones_without_a_live_helper(tmp_path):
    root = tmp_path / "terms"
    (root / "dead" / "repo").mkdir(parents=True)
    (root / "dead.owner").write_text("4294967292 1", encoding="utf-8")       # helper gone (crash or kill)
    (root / "orphan" / "repo").mkdir(parents=True)                          # no marker at all
    (root / "live" / "repo").mkdir(parents=True)
    import orch
    (root / "live.owner").write_text(f"{os.getpid()} {orch.proc_start(os.getpid())}", encoding="utf-8")
    removed = sorted(terminal_host.sweep_stale(root))
    assert removed == ["dead", "orphan"]
    assert (root / "live" / "repo").exists() and (root / "live.owner").exists()   # an active sandbox is never touched
    assert not (root / "dead.owner").exists()
