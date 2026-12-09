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



def test_escapee_of_an_exited_launcher_is_still_found_by_pinning(tmp_path):
    """N6/D80: the launching shell exits immediately ('start /b'); the escaped Store-Python process is orphaned.
    Pinning the shell while it was alive keeps its pid as a stable parent identity, so tracking still finds the
    escapee and terminate() ends it. An unrelated process is untouched."""
    script = start_sleeper(tmp_path, "orphan")
    outsider_script = start_sleeper(tmp_path, "outsider2")
    outsider = subprocess.Popen([sys.executable, str(outsider_script)])
    job = ownedjob.OwnedJob()
    try:
        launcher = job.spawn([CMD, "/c", "start", "", "/b", sys.executable, str(script)], cwd=str(tmp_path),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + 15
        pid = None
        while time.time() < end:                                   # the runner calls track() every second
            job.track()
            if (tmp_path / "orphan.pid").exists() and (tmp_path / "orphan.pid").read_text():
                pid = int((tmp_path / "orphan.pid").read_text())
                break
            time.sleep(0.2)
        assert pid
        launcher.wait(10)                                          # the launcher has exited
        info = job.track()
        packaged = "WindowsApps" in sys.executable                  # Store Python escapes; a plain interpreter stays
        assert pid in job.pinned and job.pinned[pid][2] is packaged
        assert info["escaped_alive"] >= (1 if packaged else 0)
        opid = wait_pid(tmp_path / "outsider2.pid")
        assert opid not in job.pinned
        job.terminate()
        time.sleep(1.0)
        assert not alive(pid) and job.escaped_terminated >= (1 if packaged else 0)
        assert alive(opid)
    finally:
        job.close()
        outsider.kill()
    assert job.pinned == {} and job.port is None                   # handles released


def test_members_are_pinned_from_notifications(tmp_path):
    job = ownedjob.OwnedJob()
    try:
        p = job.spawn([CMD, "/c", "ping", "-n", "3", "127.0.0.1"], stdout=subprocess.DEVNULL)
        time.sleep(0.5)
        info = job.track()
        assert p.pid in job.pinned and job.pinned[p.pid][2] is False and info["new_escapees"] == 0
        p.wait(20)
    finally:
        job.close()



@pytest.mark.needs_medium
@pytest.mark.parametrize("profile", ["mode0", "restricted-workers"])
def test_supervisor_cancel_ends_an_escaped_orphan(make_env, tmp_path, profile):
    """N6/D80 through the real supervisor cancellation path: the worker leaves an orphaned Store-Python process
    (its launching shell has exited); cancel ends the worker and the escapee; a bystander survives."""
    import json
    import orch
    rt = {} if profile == "mode0" else {
        "security_profile": profile, "agents_root": str(tmp_path / "agents"),
        "msys_dlls": [str(tmp_path / "fake-git" / "usr" / "bin" / "msys-2.0.dll")]}
    e = make_env(runtime=rt)
    bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(40)"])
    try:
        e.add(e.task("EX", "escape 60"))

        def pidfile():
            t = e.tasks().get("EX", {})
            base = Path(t["agent_dir"]) / "repo" if t.get("agent_dir") else Path(t.get("worktree", "."))
            return base / "escapee-EX.pid"
        e.drive(lambda: pidfile().exists() and pidfile().read_text() != "", timeout=60)
        pid = int(pidfile().read_text())
        time.sleep(2.5)                                       # the runner's tracking loop pins it (1 s period)
        assert alive(pid)
        r = e.cli("cancel", "EX", "--reason", "N6 qualification")
        assert r.returncode == 0, r.stderr
        e.drive(lambda: e.state_of("EX") == "CANCELLED", timeout=60)
        time.sleep(1.0)
        assert not alive(pid), "escaped orphan survived cancellation"
        assert bystander.poll() is None                       # unrelated process untouched
        rec = json.loads(Path(e.tasks()["EX"]["run_record"]).read_text(encoding="utf-8"))
        assert rec["terminated_reason"] == "cancelled"
    finally:
        bystander.kill()
