"""D99 (MXCOMNI §2): the keeper restarts NEXUS services that ended unexpectedly, never after an intentional stop, within
a bounded budget; supervisors and the keeper recover each other. Stub workers only."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

import dcc
import keeper as kp
from test_dcc import droot, init, make_repo, make_source  # noqa: F401 - fixture reuse
from conftest import STUBS, git


# ------------------------------------------------------------------------------------------ decision rules
def test_only_an_unexpected_end_of_a_started_supervisor_is_restarted():
    dead = {"running": False, "stop_requested": False}
    assert kp.supervisor_needs_restart(dead, started_before=True, archived=False)
    assert kp.supervisor_needs_restart({**dead, "stop_requested": True}, True, False) is None   # owner/emergency stop
    assert kp.supervisor_needs_restart({"running": True, "paused": True}, True, False) is None  # pause keeps running
    assert kp.supervisor_needs_restart(dead, started_before=False, archived=False) is None      # never started
    assert kp.supervisor_needs_restart(dead, started_before=True, archived=True) is None
    assert kp.api_needs_restart(keep=True, alive=False)
    assert kp.api_needs_restart(keep=False, alive=False) is None                                # `dcc api stop`
    assert kp.api_needs_restart(keep=True, alive=True) is None


def test_restart_budget_backoff_and_reset():
    b = kp.Budget()
    t = 1000.0
    assert kp.decide("down", b, t) == "restart"
    b.attempts.append(t)
    assert kp.decide("down", b, t + 10) == "wait"                       # backoff after the first attempt
    assert kp.decide("down", b, t + kp.BACKOFF[1] + 1) == "restart"
    b.attempts.append(t + kp.BACKOFF[1] + 1)
    b.attempts.append(t + 400)
    assert kp.decide("down", b, t + 500) == "blocked"                   # budget spent within the window
    assert kp.decide("down", b, t + kp.WINDOW + 5000) == "blocked"      # stays blocked: no silent retry storm
    assert kp.decide(None, b, t + 9000) == "ok" and not b.blocked       # healthy again (the owner started it)
    assert kp.decide("down", b, t + kp.WINDOW + 9000) == "restart"      # a later crash gets a fresh budget


class FakeEnv:
    def __init__(self):
        self.sup = {"a": {"running": False, "stop_requested": False}, "b": {"running": False, "stop_requested": True}}
        self.started: list[str] = []
        self.keep, self.alive, self.api_starts = True, False, 0
        self.fail = False

    def projects(self):
        return [{"id": "a"}, {"id": "b"}, {"id": "c", "archived": True}]

    def supervisor_info(self, pid_):
        return self.sup.get(pid_, {"running": False, "stop_requested": False})

    def started_before(self, pid_):
        return True

    def start_supervisor(self, pid_):
        if self.fail:
            raise RuntimeError("start failed")
        self.started.append(pid_)
        self.sup[pid_] = {"running": True}

    def api_keep(self):
        return self.keep

    def api_alive(self):
        return self.alive

    def start_api(self):
        self.api_starts += 1
        self.alive = True


def test_keeper_tick_restarts_crashed_services_and_logs_without_content(tmp_path):
    env = FakeEnv()
    k = kp.Keeper(tmp_path, env)
    out = k.tick(1000.0)
    assert env.started == ["a"] and env.api_starts == 1                  # b was stopped on purpose; c is archived
    assert out["supervisor:b"] == "stopped (by owner)" and out["supervisor:c"] == "archived"  # D140: never "ok" when down
    assert out["supervisor:a"] == "restart"                                  # the restarted one reports the action
    log = [json.loads(x) for x in (tmp_path / "keeper" / "keeper.log").read_text().splitlines()]
    assert {(r["service"], r["action"]) for r in log} == {("supervisor:a", "restarted"), ("api", "restarted")}


def test_failed_restarts_stop_at_the_budget_and_block_once(tmp_path):
    env = FakeEnv()
    env.fail, env.keep = True, False
    k = kp.Keeper(tmp_path, env)
    t = 1000.0
    verdicts = []
    for i in range(12):
        verdicts.append(k.tick(t + i * 200)["supervisor:a"])
    assert verdicts.count("restart") == kp.MAX_RESTARTS and "blocked" in verdicts
    log = [json.loads(x) for x in (tmp_path / "keeper" / "keeper.log").read_text().splitlines()]
    assert sum(r["action"] == "restart_failed" for r in log) == kp.MAX_RESTARTS
    assert sum(r["action"] == "blocked" for r in log) == 1


# ------------------------------------------------------------------------------------------ real processes
def _project(droot, tmp_path):
    src = make_source(tmp_path)
    dcc.main(["runtime", "snapshot", "--source", str(src)])
    rid = git("rev-parse", "HEAD", cwd=src).strip()[:12]
    dcc.main(["runtime", "promote", rid, "--skip-tests", "unit test"])
    assert init("proj", make_repo(tmp_path / "managed")) == 0
    pdir = droot / "projects" / "proj"
    cfg = json.loads((pdir / "command_center.json").read_text(encoding="utf-8"))
    cfg["worker_command"] = [sys.executable, str(STUBS / "stub_worker.py")]
    cfg["architect_command"] = [sys.executable, str(STUBS / "stub_architect.py")]
    cfg["session_process_names"] = ["no-such-session-process.exe"]
    cfg["guard_loaded_marker"] = str(tmp_path / "guard.loaded")
    cfg["runtime"].update(tick_seconds=0.3, housekeeping_every_ticks=1000000, allowed_worker_providers=["stub"])
    (pdir / "command_center.json").write_text(json.dumps(cfg), encoding="utf-8")
    dcc.install_launcher()
    return pdir


def _wait(cond, timeout=60.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.2)
    return False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process termination")
def test_unexpected_supervisor_end_is_recovered_but_an_owner_stop_is_not(droot, tmp_path):
    import subprocess
    _project(droot, tmp_path)
    first = dcc.supervisor_start("proj", None, wait=60)
    kd = droot / "keeper"
    try:
        # an unexpected end: the process is terminated (it is this test's own supervisor; D34)
        import os
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
        subprocess.run([str(taskkill), "/F", "/PID", str(first["pid"])], capture_output=True)
        assert _wait(lambda: not dcc.supervisor_info("proj")["running"])
        kd.mkdir(parents=True, exist_ok=True)
        (kd / "enabled").write_text("test")
        assert dcc.keeper_run(once=True) == 0
        info = dcc.supervisor_info("proj")
        assert info["running"] and info["pid"] != first["pid"]           # recovered without manual action
        status = json.loads((kd / "status.json").read_text())
        assert status["services"]["supervisor:proj"] == "restart"
        (kd / "enabled").unlink()
    finally:
        (kd / "enabled").unlink(missing_ok=True)
        assert dcc.supervisor_stop("proj", wait=60)                      # the owner stop leaves STOP
    (kd / "enabled").write_text("test")
    try:
        assert dcc.keeper_run(once=True) == 0
        assert not dcc.supervisor_info("proj")["running"]                # an intentional stop is respected
        assert json.loads((kd / "status.json").read_text())["services"]["supervisor:proj"] == "stopped (by owner)"  # D140
    finally:
        (kd / "enabled").unlink(missing_ok=True)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process termination")
def test_supervisor_starts_an_enabled_keeper_and_disable_stops_it(droot, tmp_path):
    _project(droot, tmp_path)
    kd = droot / "keeper"
    kd.mkdir(parents=True, exist_ok=True)
    (kd / "config.json").write_text(json.dumps({"interval": 1}))
    (kd / "enabled").write_text("test")
    try:
        dcc.supervisor_start("proj", None, wait=60)
        assert _wait(dcc.keeper_alive, 30)                               # started with the supervisor
        assert _wait(lambda: (kd / "status.json").is_file(), 30)
    finally:
        assert dcc.main(["keeper", "disable"]) == 0
        assert _wait(lambda: not dcc.keeper_alive(), 30)                 # an owner disable ends it
        assert dcc.supervisor_stop("proj", wait=60)
    assert not dcc.keeper_alive()
