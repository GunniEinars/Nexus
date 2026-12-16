"""D195: the update/rollback restart step turns the keeper off while it restarts services and back on afterwards; the
intent survives a hard kill of the step (an interrupted rollback left the keeper disabled for a day on 14-15 Dec)."""
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
sys.path.insert(0, str(SRC))
import dcc  # noqa: E402


def fake(calls, kd):
    def launcher(*args, timeout=300):
        calls.append(args)
        if args == ("keeper", "disable"):
            (kd / "enabled").unlink(missing_ok=True)
        if args == ("keeper", "enable"):
            (kd / "enabled").write_text("x", encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, "", "")
    return launcher


def setup(tmp_path, monkeypatch, calls):
    kd = tmp_path / "keeper"
    kd.mkdir()
    monkeypatch.setattr(dcc, "keeper_dir", lambda: kd)
    monkeypatch.setattr(dcc, "data_root", lambda: tmp_path)
    monkeypatch.setattr(dcc, "all_projects", lambda: [])
    monkeypatch.setattr(dcc, "_launcher", fake(calls, kd))
    return kd


def test_the_keeper_comes_back_after_a_normal_restart(tmp_path, monkeypatch):
    calls = []
    kd = setup(tmp_path, monkeypatch, calls)
    (kd / "enabled").write_text("x", encoding="utf-8")
    dcc._restart_services({})
    assert ("keeper", "disable") in calls and calls[-1] == ("keeper", "enable")
    assert (kd / "enabled").exists() and not (kd / "restore-after-restart").exists()


def test_an_interrupted_restart_still_brings_the_keeper_back_next_time(tmp_path, monkeypatch):
    calls = []
    kd = setup(tmp_path, monkeypatch, calls)
    (kd / "restore-after-restart").write_text("interrupted", encoding="utf-8")   # killed mid-step: keeper left off
    dcc._restart_services({})
    assert calls[-1] == ("keeper", "enable") and (kd / "enabled").exists()


def test_a_keeper_the_owner_turned_off_stays_off(tmp_path, monkeypatch):
    """D26: without the marker, an owner-disabled keeper is left alone."""
    calls = []
    kd = setup(tmp_path, monkeypatch, calls)
    dcc._restart_services({})
    assert ("keeper", "enable") not in calls and not (kd / "enabled").exists()
