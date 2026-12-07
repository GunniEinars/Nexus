"""Architect lease, heavy/native lock lanes (FIFO tickets, orphaned-lock clearing) and headless activation."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import orch


def _dead_pid() -> tuple[int, int | None]:
    """A pid with its recorded start time that has certainly exited (pid-reuse safe comparison)."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"])
    start = orch.proc_start(p.pid)
    p.wait()
    return p.pid, start


# (h) architect lease ---------------------------------------------------------------------------------
def test_lease_acquire_release_and_refusal(env):
    cfg = orch.config()
    assert orch.lease_free(cfg)
    orch.lease_acquire("interactive", os.getpid(), "interactive")
    assert not orch.lease_free(cfg)  # interactive lease held while its process lives
    with pytest.raises(SystemExit, match="lease held"):
        orch.lease_acquire("someone-else", os.getpid(), "headless")
    r = env.cli("lease", "release", "--holder", "wrong")
    assert orch.lease_read()["holder"] == "interactive"
    r = env.cli("lease", "release", "--holder", "interactive")
    assert r.returncode == 0 and orch.lease_read() is None


def test_lease_dead_pid_is_free(env):
    pid, start = _dead_pid()
    orch.LEASE.write_text(json.dumps({"holder": "x", "pid": pid, "pid_start": start, "mode": "interactive",
                                      "heartbeat_epoch": time.time()}), encoding="utf-8")
    assert orch.lease_free(orch.config())
    orch.lease_acquire("new-holder", os.getpid(), "interactive")  # takes over the dead lease
    assert orch.lease_read()["holder"] == "new-holder"


def test_headless_lease_goes_stale(env):
    orch.LEASE.write_text(json.dumps({"holder": "headless-runner-1", "pid": os.getpid(),
                                      "pid_start": orch.proc_start(os.getpid()), "mode": "headless",
                                      "heartbeat_epoch": time.time() - 10}), encoding="utf-8")
    assert not orch.lease_free(orch.config())
    orch.CONFIG.write_text(json.dumps({"lease_stale_seconds": 5}), encoding="utf-8")
    assert orch.lease_free(orch.config())
    # heartbeat refreshes it
    r = env.cli("lease", "heartbeat", "--holder", "headless-runner-1")
    assert r.returncode == 0
    assert not orch.lease_free(orch.config())


def test_headless_architect_activation_with_stub(make_env):
    e = make_env(runtime={"auto_architect": True, "architect_advisor": "stub-advisor",
                          "architect_extra_args": ["--strict-mcp-config"]})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    os.environ["CLAUDECODE"] = "1"  # as if the supervisor ran inside a Claude Code session (D13)
    try:
        e.add(e.task("H1", "done"))
        e.drive(lambda: e.state_of("H1") == "WORKER_DONE")
        e.drive(lambda: (e.state / "architect-activations.json").exists())
    finally:
        os.environ.pop("CLAUDECODE", None)
    # the activation happens in the same tick that emitted worker_done (or the next)
    acts = json.loads((e.state / "architect-activations.json").read_text(encoding="utf-8"))
    assert len(acts) == 1 and any("worker_done" in x for x in acts[0]["events"])
    end = time.time() + 30
    while time.time() < end and not e.events("architect_run_ended"):
        time.sleep(0.2)
    ended = e.events("architect_run_ended")
    assert len(ended) == 1 and ended[0]["exit_code"] == 0
    assert ended[0]["session_id"] == "stub-architect-session"
    assert orch.lease_read() is None  # the runner released its lease
    assert json.loads(orch.CONFIG.read_text(encoding="utf-8"))["architect_session"] == "stub-architect-session"
    logs = list((e.state / "arch-logs").glob("architect-*.jsonl"))
    assert len(logs) == 1
    result = [json.loads(x) for x in logs[0].read_text(encoding="utf-8").splitlines() if x.strip()][-1]
    # prompt on stdin, not argv; advisor and extra args passed; parent-session identity scrubbed
    assert result["stdin_chars"] == len("synthetic architect prompt\n")
    assert "synthetic architect prompt\n" not in result["argv"]
    assert result["argv"][result["argv"].index("--advisor") + 1] == "stub-advisor"
    assert "--strict-mcp-config" in result["argv"] and "stream-json" in result["argv"]
    assert result["claudecode_env"] is False
    # state dir and worktree parent lie outside the main checkout in this layout: both are added (D19)
    added = [result["argv"][i + 1] for i, a in enumerate(result["argv"]) if a == "--add-dir"]
    assert str(e.state) in added and str(e.ws) in added
    # a second activation resumes the stored session; the events are still unacknowledged
    e.drive(lambda: len(json.loads((e.state / "architect-activations.json").read_text(encoding="utf-8"))) == 2)
    end = time.time() + 30
    while time.time() < end and len(e.events("architect_run_ended")) < 2:
        time.sleep(0.2)
    orch.ack(["all"])
    assert orch.pending_events() == []


def test_architect_not_activated_while_interactive_lease_held(make_env):
    e = make_env(runtime={"auto_architect": True})
    (e.state / "architect_prompt.md").write_text("synthetic\n", encoding="utf-8")
    orch.lease_acquire("interactive", os.getpid(), "interactive")
    e.add(e.task("H2", "done"))
    e.drive(lambda: e.state_of("H2") == "WORKER_DONE")
    for _ in range(3):
        orch.tick(orch.config())
    assert not (e.state / "architect-activations.json").exists()
    orch.LEASE.unlink()


# (i) heavy and native lanes --------------------------------------------------------------------------
def test_lanes_acquire_release_independently(env):
    heavy, native = orch.lane_file("heavy"), orch.lane_file("native")
    assert heavy != native
    assert orch.heavy_acquire("PKG-A", "suite", os.getpid(), heavy)
    assert not orch.heavy_acquire("PKG-B", "suite", os.getpid(), heavy)  # one job per lane
    assert orch.heavy_acquire("PKG-B", "cargo", os.getpid(), native)     # the other lane is independent
    assert "pid alive" in orch.heavy_state(heavy)
    r = env.cli("heavy", "acquire", "--lane", "native", "--package", "PKG-C", "--pid", str(os.getpid()))
    assert r.returncode == 3 and "busy" in r.stdout
    r = env.cli("heavy", "release", "--package", "PKG-X")
    assert "not released" in r.stdout and heavy.exists()
    r = env.cli("heavy", "release", "--package", "PKG-A")
    assert r.stdout.strip() == "released" and not heavy.exists()
    r = env.cli("heavy", "release", "--lane", "native", "--package", "PKG-B")
    assert r.stdout.strip() == "released" and not native.exists()
    out = env.cli("heavy", "show").stdout
    assert "heavy: free" in out and "native: free" in out


def test_lane_fifo_tickets(env):
    heavy = orch.lane_file("heavy")
    assert orch.heavy_acquire("FIRST", "x", os.getpid(), heavy)
    assert not orch.heavy_acquire("WAITER", "x", os.getpid(), heavy)   # waits, keeps a ticket
    heavy.unlink()                                                      # FIRST releases ...
    assert not orch.heavy_acquire("FIRST", "x", os.getpid(), heavy)    # ... and cannot jump the queue
    assert orch.heavy_acquire("WAITER", "x", os.getpid(), heavy)       # the oldest waiter wins
    heavy.unlink()
    assert orch.heavy_acquire("FIRST", "x", os.getpid(), heavy)


def test_orphaned_lane_locks_cleared(env):
    pid, start = _dead_pid()
    tasks = {"OWN-DONE": {"state": "WORKER_DONE"}, "OWN-RUN": {"state": "RUNNING"}}
    heavy, native = orch.lane_file("heavy"), orch.lane_file("native")
    heavy.write_text(f"OWN-DONE now x\npid={pid} pid_start={start}\n", encoding="utf-8")
    native.write_text(f"OWN-RUN now x\npid={pid} pid_start={start}\n", encoding="utf-8")
    orch.clear_orphan_heavy_lock(tasks)
    assert not heavy.exists()                       # owner finished and its pid is gone
    assert native.exists()                          # owner still RUNNING: kept
    assert len(env.events("heavy_lock_released", "OWN-DONE")) == 1
    # owner finished but its recorded pid is alive: kept
    native.write_text(f"OWN-DONE now x\npid={os.getpid()} pid_start={orch.proc_start(os.getpid())}\n",
                      encoding="utf-8")
    orch.clear_orphan_heavy_lock(tasks)
    assert native.exists()
    # not a supervised package (architect/manual lock): never cleared
    native.write_text(f"ARCH-MANUAL now x\npid={pid} pid_start={start}\n", encoding="utf-8")
    orch.clear_orphan_heavy_lock(tasks)
    assert native.exists()
    native.unlink()


def test_supervisor_tick_clears_orphan_lock(env):
    env.add(env.task("Z1", "done"))
    env.drive(lambda: env.state_of("Z1") == "WORKER_DONE")
    pid, start = _dead_pid()
    orch.lane_file("native").write_text(f"Z1 now x\npid={pid} pid_start={start}\n", encoding="utf-8")
    orch.tick(orch.config())
    assert not orch.lane_file("native").exists()


def test_state_lock_release_survives_a_concurrent_reader(env):
    """Regression (stress run 2026-12-04): a contender reading state.lock while the holder releases it made
    os.unlink fail with WinError 32 after the registry was already saved (DECISIONS D24)."""
    import threading
    lock = orch.StateLock()
    lock.__enter__()
    fh = open(lock.path, encoding="utf-8")       # a contender checking the holder pid, without delete sharing
    t = threading.Timer(0.5, fh.close)
    t.start()
    try:
        lock.__exit__(None, None, None)          # must wait for the reader instead of raising
    finally:
        t.join()
        fh.close()
    assert not lock.path.exists()


def test_principal_on_unexpected_billing_route_holds_further_activations(make_env, monkeypatch):
    """D25: the run's actual apiKeySource is checked; a paid route stops further headless activations."""
    monkeypatch.setenv("ADCC_STUB_ARCH_KEYSOURCE", "ANTHROPIC_API_KEY")
    e = make_env(runtime={"auto_architect": True, "auth_route": {"claude": {"auth": "subscription"}}})
    (e.state / "architect_prompt.md").write_text("synthetic\n", encoding="utf-8")
    e.add(e.task("P1", "done"))
    e.drive(lambda: e.state_of("P1") == "WORKER_DONE")
    e.drive(lambda: (e.state / "architect-activations.json").exists())
    end = time.time() + 30
    while time.time() < end and not e.events("auth_route_mismatch"):
        time.sleep(0.2)
    mm = e.events("auth_route_mismatch")
    assert mm and mm[0]["phase"] == "after_run" and (e.state / "AUTH_HOLD").exists()
    for _ in range(3):
        orch.tick(orch.config())
    assert len(json.loads((e.state / "architect-activations.json").read_text(encoding="utf-8"))) == 1


def test_api_key_in_environment_refuses_principal_launch(make_env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    e = make_env(runtime={"auto_architect": True, "auth_route": {"claude": {"auth": "subscription"}}})
    (e.state / "architect_prompt.md").write_text("synthetic\n", encoding="utf-8")
    e.add(e.task("P2", "done"))
    e.drive(lambda: e.state_of("P2") == "WORKER_DONE")
    e.drive(lambda: bool(e.events("auth_route_mismatch")))
    ev = e.events("auth_route_mismatch")[0]
    assert ev["phase"] == "before_launch" and "sk-test" not in json.dumps(ev)      # names only, never values
    assert not (e.state / "architect-activations.json").exists()


def test_principal_on_expected_subscription_route_is_not_held(make_env):
    """Regression (R4, 2026-12-04): a correct run (apiKeySource none) was held as 'unknown' because
    observe_claude_init() and check() used different keys. The positive path must not hold."""
    e = make_env(runtime={"auto_architect": True, "auth_route": {"claude": {"auth": "subscription"}}})
    (e.state / "architect_prompt.md").write_text("synthetic\n", encoding="utf-8")
    e.add(e.task("P3", "done"))
    e.drive(lambda: e.state_of("P3") == "WORKER_DONE")
    e.drive(lambda: (e.state / "architect-activations.json").exists())
    end = time.time() + 30
    while time.time() < end and not e.events("architect_run_ended"):
        time.sleep(0.2)
    assert e.events("architect_run_ended") and not e.events("auth_route_mismatch")
    assert not (e.state / "AUTH_HOLD").exists()


def test_principal_in_band_cancel_records_each_state(make_env, monkeypatch):
    """D27: orch cancel-principal -> interrupt control request -> acknowledged -> process exits by itself."""
    monkeypatch.setenv("ADCC_STUB_ARCH_SLEEP", "20")
    e = make_env(runtime={"auto_architect": True, "architect_stream_input": True})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    e.add(e.task("C1", "done"))
    e.drive(lambda: e.state_of("C1") == "WORKER_DONE")
    e.drive(lambda: orch.lease_read() is not None)
    time.sleep(1.5)
    r = e.cli("cancel-principal", "--reason", "test")
    assert r.returncode == 0, r.stderr
    end = time.time() + 30
    while time.time() < end and not e.events("architect_run_ended"):
        time.sleep(0.2)
    states = [x["state"] for x in e.events("cancel_state")]
    assert states == ["requested", "acknowledged", "terminated_confirmed"], states
    assert e.events("architect_run_ended")[0]["exit_code"] == 1 and not (e.state / "CANCEL_PRINCIPAL").exists()
    log = next((e.state / "arch-logs").glob("*.jsonl")).read_text(encoding="utf-8")
    assert '"terminal_reason": "aborted_tools"' in log


def test_worker_cancel_terminates_only_the_owned_tree_and_preserves_work(make_env):
    """D34: cancel -> runner terminates its job (worker + child), worktree and uncommitted files preserved,
    states requested -> locally_terminated (remote unknown); an unrelated process is untouched."""
    import subprocess
    e = make_env()
    bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(25)"])
    try:
        e.add(e.task("K1", "tree 60"))
        e.drive(lambda: (e.state / "child-K1.pid").exists())
        child = int((e.state / "child-K1.pid").read_text())
        rec = json.loads(Path(e.tasks()["K1"]["run_record"]).read_text(encoding="utf-8"))
        assert rec["job_owned"] is True
        r = e.cli("cancel", "K1", "--reason", "owner changed plan")
        assert r.returncode == 0, r.stderr
        e.drive(lambda: e.state_of("K1") == "CANCELLED", timeout=60)
        states = [x["state"] for x in e.events("cancel_state", "K1")]
        assert states == ["requested", "locally_terminated"], states
        lt = e.events("cancel_state", "K1")[-1]
        assert lt["remote"].startswith("unknown") and lt["active_processes"] == 0
        assert not orch.alive(rec["worker_pid"], rec["worker_start"]) and orch.proc_start(child) is None
        wt = Path(e.tasks()["K1"]["worktree"])
        assert (wt / "partial-work.txt").read_text(encoding="utf-8").startswith("uncommitted work")
        rec = json.loads(Path(e.tasks()["K1"]["run_record"]).read_text(encoding="utf-8"))
        assert rec["terminated_reason"] == "cancelled" and not (e.state / "CANCEL-K1").exists()
        assert bystander.poll() is None                                   # unrelated process untouched
    finally:
        bystander.wait(timeout=60)


def test_stalled_worker_is_ended_but_busy_worker_is_not(make_env):
    """D34: no output and no CPU for stall_seconds = stalled (ended, WORKER_FAILED); CPU-busy silence is work."""
    # D109 (2026-12-07): 3 s / 0.5 CPU-s needed ~17% of a core; a 40-minute contended gate starved the busy stub and it
    # was judged stalled. 8 s / 0.2 CPU-s (~2.5%) keeps the distinction with a margin; live config is 1200 s / 2.0 s.
    e = make_env(runtime={"stall_seconds": 8, "stall_cpu_seconds": 0.2})
    e.add(e.task("ST", "hang 120"), e.task("BZ", "busy 12"))
    e.drive(lambda: e.state_of("ST") == "WORKER_FAILED" and e.state_of("BZ") == "WORKER_DONE", timeout=90)
    assert e.events("worker_stalled", "ST") and not e.events("worker_stalled", "BZ")
    assert e.events("worker_failed", "ST")[0]["ended_by"] == "stalled"


def test_wall_clock_limit_ends_a_run(make_env):
    e = make_env(runtime={"task_timeout_seconds": 3})
    e.add(e.task("TO", "busy 60"))
    e.drive(lambda: e.state_of("TO") == "WORKER_FAILED", timeout=60)
    assert e.events("worker_failed", "TO")[0]["ended_by"] == "timeout"

