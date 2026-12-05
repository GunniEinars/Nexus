"""Finding N6 (D77): a Store-Python program started from a worker's shell is not in the worker's job; termination of the
owned job must also end such escaped descendants, and must never touch unrelated processes (D26, D34)."""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows job objects")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import ownedjob  # noqa: E402

CMD = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")


def alive(pid: int) -> bool:
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k.WaitForSingleObject(wintypes.HANDLE(h), 0) == 0x102
    finally:
        k.CloseHandle(wintypes.HANDLE(h))


def start_sleeper(tmp_path: Path, name: str) -> Path:
    pidf = tmp_path / f"{name}.pid"
    script = tmp_path / f"{name}.py"
    script.write_text(f"import os, time\nopen(r'{pidf}', 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
    return script


def wait_pid(pidf: Path) -> int:
    for _ in range(150):
        if pidf.exists() and pidf.read_text():
            return int(pidf.read_text())
        time.sleep(0.1)
    raise AssertionError(f"{pidf} not written")


def test_escaped_store_python_grandchild_is_terminated_with_the_job(tmp_path):
    script = start_sleeper(tmp_path, "esc")
    outsider_script = start_sleeper(tmp_path, "outsider")
    outsider = subprocess.Popen([sys.executable, str(outsider_script)])             # unrelated: must survive
    job = ownedjob.OwnedJob()
    try:
        job.spawn([CMD, "/c", sys.executable, str(script)], cwd=str(tmp_path), stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL)
        pid = wait_pid(tmp_path / "esc.pid")
        opid = wait_pid(tmp_path / "outsider.pid")
        assert pid in [p for p, _ in job.escaped_descendants()] or job._in_job(pid)  # escaped (or kept, if fixed upstream)
        job.terminate()
        time.sleep(1.0)
        assert not alive(pid)
        assert alive(opid) and outsider.poll() is None                              # never touches outsiders
    finally:
        job.close()
        outsider.kill()


def test_job_without_escapees_terminates_normally(tmp_path):
    job = ownedjob.OwnedJob()
    try:
        p = job.spawn([CMD, "/c", "ping", "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
        time.sleep(0.5)
        assert job.escaped_descendants() == []
        assert job.terminate()
        assert p.wait(10) is not None and job.escaped_terminated == 0
    finally:
        job.close()
