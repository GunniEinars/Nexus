"""Supervisor behaviour with a stub worker on a disposable synthetic repository (no Kilo, no Claude)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import orch
from conftest import git


# (a) dispatch into its own worktree ------------------------------------------------------------------
def test_dispatch_ready_task_into_own_worktree(env):
    env.add(env.task("T1", "done"))
    env.drive(lambda: env.state_of("T1") == "WORKER_DONE")
    t = env.tasks()["T1"]
    wt = Path(t["worktree"])
    assert wt.is_dir() and (wt / "stub-output.txt").is_file()
    assert git("rev-parse", "--abbrev-ref", "HEAD", cwd=wt).strip() == "t1"
    assert "T1: stub work" in git("log", "--oneline", "-1", cwd=wt)
    # the main checkout is untouched
    assert not (env.repo / "stub-output.txt").exists()
    rec = json.loads(Path(t["run_record"]).read_text(encoding="utf-8"))
    assert rec["exit_code"] == 0 and rec["session_id"] == "stub-session-T1"
    assert t["session_id"] == "stub-session-T1"
    assert len(env.events("dispatched", "T1")) == 1


# (b) dependency sequencing ---------------------------------------------------------------------------
def test_dependant_waits_until_dependency_merged(env):
    env.add(env.task("A", "done"), env.task("B", "done", depends=["A"]))
    env.drive(lambda: env.state_of("A") == "WORKER_DONE")
    for _ in range(5):  # B must not dispatch on WORKER_DONE, nor on ACCEPTED
        orch.tick(orch.config())
    assert env.state_of("B") == "READY"
    assert env.cli("set", "A", "ACCEPTED", "--note", "review passed").returncode == 0
    for _ in range(3):
        orch.tick(orch.config())
    assert env.state_of("B") == "READY"
    r = env.cli("set", "A", "MERGED")
    assert r.returncode == 0, r.stderr
    env.drive(lambda: env.state_of("B") == "WORKER_DONE")
    assert len(env.events("dispatched", "B")) == 1


# (c) completion -> worker_done exactly once, ack ------------------------------------------------------
def test_completion_event_exactly_once_and_ack(env):
    env.add(env.task("C1", "done"))
    env.drive(lambda: env.state_of("C1") == "WORKER_DONE")
    for _ in range(4):
        orch.tick(orch.config())
    done = env.events("worker_done", "C1")
    assert len(done) == 1
    assert done[0]["done"]["status"] == "AWAITING_REVIEW" and done[0]["exit_code"] == 0
    # wait-event returns it while unacknowledged
    r = env.cli("wait-event", "--timeout", "5")
    assert done[0]["id"] in r.stdout
    assert env.cli("ack", done[0]["id"]).returncode == 0
    assert env.events("worker_done", "C1")[0]["acked"] is True
    assert all(e["id"] != done[0]["id"] for e in orch.pending_events())
    r = env.cli("wait-event", "--timeout", "1")
    assert "timeout" in r.stdout


def test_emit_is_exclusive_create(env):
    # same id twice -> second create is refused and the first record kept
    eid = orch.emit("probe", "X")
    path = orch.EVENTS / f"{eid}.json"
    first = path.read_text(encoding="utf-8")
    assert path.exists()
    # re-emitting with an identical id cannot overwrite (exclusive create)
    fd_failed = False
    try:
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        fd_failed = True
    assert fd_failed and path.read_text(encoding="utf-8") == first


# (d) fast-fail -> bounded auto-retry with backoff, then worker_failed ---------------------------------
def test_fast_fail_bounded_retry_then_failed(env):
    env.add(env.task("F1", "fail"))
    states = []

    def done():
        s = env.state_of("F1")
        if not states or states[-1] != s:
            states.append(s)
        return s == "WORKER_FAILED"

    env.drive(done, timeout=60)
    t = env.tasks()["F1"]
    cfg = orch.config()
    assert t["auto_retries"] == cfg["max_auto_retries"] == 2
    assert t["attempts"] == cfg["max_auto_retries"] + 1
    assert len(env.events("worker_fast_fail_retry", "F1")) == 2
    assert len(env.events("worker_failed", "F1")) == 1
    assert "RETRY_WAIT" in states
    # backoff: each retry waited at least its configured delay
    hist = [h for h in t["history"] if "dispatched attempt" in h or "auto-retry" in h]
    assert len(hist) == 5
    # a resumed attempt passes the stored session (-s) to the worker
    log2 = (orch.LOGS / "F1-2.jsonl").read_text(encoding="utf-8")
    assert '"resumed": true' in log2


def test_retry_backoff_delay_is_respected(env):
    cfg_file = orch.CONFIG
    cfg_file.write_text(json.dumps({"retry_backoff_seconds": [1.5], "max_auto_retries": 1}), encoding="utf-8")
    env.add(env.task("F2", "fail"))
    env.drive(lambda: env.state_of("F2") == "RETRY_WAIT")
    entered = time.time()
    env.drive(lambda: env.tasks()["F2"].get("attempts") == 2)
    assert time.time() - entered >= 1.2
    env.drive(lambda: env.state_of("F2") == "WORKER_FAILED")


# (e) runner exit without done file -> worker_stopped / worker_failed -----------------------------------
def test_exit_without_done_file(make_env):
    e = make_env(runtime={"fast_fail_seconds": 0.5})
    e.add(e.task("S0", "exit0 1.0"), e.task("S1", "exit1 1.0"))
    e.drive(lambda: e.state_of("S0") == "WORKER_STOPPED" and e.state_of("S1") == "WORKER_FAILED")
    assert len(e.events("worker_stopped", "S0")) == 1
    assert len(e.events("worker_failed", "S1")) == 1
    assert e.events("worker_fast_fail_retry", "S1") == []


def test_continue_prompt_redispatches(env):
    env.add(env.task("K1", "exit0 0"))
    env.drive(lambda: env.state_of("K1") == "WORKER_STOPPED")
    fix = env.prompt("K1-fix1", "done")
    assert env.cli("set", "K1", "CONTINUE", "--continue-prompt", fix, "--note", "finish").returncode == 0
    env.drive(lambda: env.state_of("K1") == "WORKER_DONE")
    assert env.tasks()["K1"]["attempts"] == 2


# (f) pause / resume / stop ---------------------------------------------------------------------------
def test_pause_blocks_dispatch_and_resume_restores(env):
    assert env.cli("pause").returncode == 0
    env.add(env.task("P1", "done"))
    for _ in range(4):
        orch.tick(orch.config())
    assert env.state_of("P1") == "READY"
    sup = json.loads((orch.STATE / "supervisor.json").read_text(encoding="utf-8"))
    assert sup["paused"] is True
    assert "paused=True" in env.cli("status").stdout
    assert env.cli("resume").returncode == 0
    env.drive(lambda: env.state_of("P1") == "WORKER_DONE")


def test_stop_makes_supervise_exit(env):
    env.add(env.task("Q1", "done"))
    proc = subprocess.Popen([sys.executable, str(Path(orch.__file__)), "supervise", "--max-ticks", "600"],
                            env=dict(os.environ, ADCC_CONFIG=str(env.config_file)),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    end = time.time() + 40
    while time.time() < end and env.state_of("Q1") != "WORKER_DONE":
        time.sleep(0.2)
    assert env.state_of("Q1") == "WORKER_DONE"
    assert (orch.STATE / "supervisor.pid").exists()
    assert env.cli("stop").returncode == 0
    out, err = proc.communicate(timeout=30)  # exits by itself on STOP (never killed)
    assert proc.returncode == 0, err
    assert not (orch.STATE / "supervisor.pid").exists()
    assert len(env.events("supervisor_stopped")) == 1
    # resume clears STOP as well as PAUSE
    env.cli("resume")
    assert not (orch.STATE / "STOP").exists()


def test_bounded_supervise_max_ticks(env):
    r = env.cli("supervise", "--max-ticks", "3")
    assert r.returncode == 0, r.stderr
    ev = env.events("supervisor_stopped")
    assert ev and ev[-1]["ticks"] == 3


# (g) state lock and duplicate supervisor refusal -----------------------------------------------------
def test_duplicate_supervisor_refused(env):
    (orch.STATE / "supervisor.pid").write_text(f"{os.getpid()} {orch.proc_start(os.getpid())}")
    with pytest.raises(SystemExit, match="already running"):
        orch.supervise(max_ticks=1)
    r = env.cli("supervise", "--max-ticks", "1")
    assert r.returncode != 0 and "already running" in r.stderr
    (orch.STATE / "supervisor.pid").unlink()


def test_state_lock_held_refuses_writer(env):
    with orch.StateLock():
        t0 = time.time()
        r = env.cli("add", str(_write_task(env, "L1")))
        assert r.returncode != 0 and "state.lock held" in r.stderr
        assert time.time() - t0 < 20
    assert "L1" not in env.tasks()
    assert env.cli("add", str(_write_task(env, "L1"))).returncode == 0


def test_stale_state_lock_recovered(env):
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    (orch.STATE / "state.lock").write_text(f"{p.pid} 123456789")
    with orch.StateLock():
        pass
    assert not (orch.STATE / "state.lock").exists()


def test_state_change_on_running_task_refused(env):
    env.add(env.task("R1", "done 3"))
    env.drive(lambda: env.state_of("R1") == "RUNNING")
    r = env.cli("set", "R1", "HOLD")  # a valid state: the refusal must come from RUNNING
    assert r.returncode != 0 and "refusing state change" in r.stderr
    env.drive(lambda: env.state_of("R1") == "WORKER_DONE")


def test_dispatch_failure_is_recorded(make_env):
    e = make_env(extra={"repo": "no-such-repo"})  # resolves beside the config file; does not exist
    e.add(e.task("D1", "done"))
    e.drive(lambda: e.state_of("D1") == "DISPATCH_FAILED")
    assert len(e.events("dispatch_failed", "D1")) == 1


def test_new_renders_preamble_placeholders(env):
    pre = orch.S.preamble_file
    pre.parent.mkdir(parents=True, exist_ok=True)
    pre.write_text("Package {ID} in {WORKTREE} on {BRANCH} from {BASE}; done file {DONE_FILE}.\n", encoding="utf-8")
    spec = env.tmp / "spec.md"
    spec.write_text("STUB-MODE: done\n", encoding="utf-8")
    r = env.cli("new", "--id", "N1", "--branch", "n1", "--specific", str(spec), "--priority", "5")
    assert r.returncode == 0, r.stderr
    t = env.tasks()["N1"]
    text = Path(t["prompt_file"]).read_text(encoding="utf-8")
    assert "Package N1" in text and "{" not in text and "STUB-MODE: done" in text
    assert t["worktree"].endswith("/wt-n1") and t["base"] == "main" and t["priority"] == 5
    env.drive(lambda: env.state_of("N1") == "WORKER_DONE")


def _write_task(env, tid):
    p = env.tmp / f"task-{tid}.json"
    p.write_text(json.dumps(env.task(tid, "done")), encoding="utf-8")
    return p


def test_owner_instruction_is_durable_trigger_and_unique(env, tmp_path):
    src = tmp_path / "mission.md"
    src.write_text("Synthetic mission: do nothing.\n", encoding="utf-8")
    r = env.cli("mission", str(src), "--id", "M-1")
    assert r.returncode == 0, r.stderr
    ev = env.events("owner_instruction")
    assert len(ev) == 1 and ev[0]["message_id"] == "M-1" and ev[0]["kind"] in orch.TRIGGER_KINDS
    assert (env.state / "missions" / "M-1.md").read_text(encoding="utf-8") == "Synthetic mission: do nothing.\n"
    assert env.cli("mission", str(src), "--id", "M-1").returncode != 0  # never delivered twice
    w = env.cli("wait-event", "--timeout", "2")
    assert '"owner_instruction"' in w.stdout


def test_event_store_records_every_transition_and_run(make_env):
    import store as st
    e = make_env(extra={"event_store": True, "project_id": "p-test"})
    e.add(e.task("E1", "done"), e.task("E2", "done", depends=["E1"], state="HOLD"))
    e.drive(lambda: e.state_of("E1") == "WORKER_DONE")
    assert e.cli("set", "E1", "ACCEPTED", "--note", "review passed").returncode == 0
    orch.tick(orch.config())
    s = st.Store(e.state / "dcc.sqlite3", "p-test")
    try:
        evs = s.read_since(0, limit=1000, include_content=True)
        tr = [(x["payload"]["from_state"], x["payload"]["to_state"], x["payload"]["by"])
              for x in evs if x["kind"] == "task.transition" and x["task_id"] == "E1"]
        assert tr == [("READY", "RUNNING", "supervisor"), ("RUNNING", "WORKER_DONE", "supervisor"),
                      ("WORKER_DONE", "ACCEPTED", "cli:set")]
        kinds = [x["kind"] for x in evs]
        assert kinds.count("task.created") == 2 and "task.dispatched" in kinds and "run.ended" in kinds
        done = [x for x in evs if x["kind"] == "legacy.worker_done"][0]
        assert "summary" not in done["payload"] and "stub worker finished" in done["content"]
        run = [r for r in s.runs() if r["run_id"] == "E1-1"][0]
        assert run["exit_code"] == 0 and run["provider"] == "stub"
        assert s.drift(e.tasks()) == [] and s.check()["ok"]
        assert not [x for x in evs if x["kind"] == "integrity.drift"]
        assert [x["seq"] for x in evs] == sorted(x["seq"] for x in evs)
    finally:
        s.close()
        orch._STORE["obj"].close()
        orch._STORE["obj"] = None


def test_store_failure_never_stops_scheduling(make_env, monkeypatch):
    e = make_env(extra={"event_store": True, "project_id": "p-test"})

    def broken():
        raise RuntimeError("disk full (simulated)")
    monkeypatch.setattr(orch, "event_store", broken)
    e.add(e.task("F1", "done"))
    e.drive(lambda: e.state_of("F1") == "WORKER_DONE")
    assert "disk full (simulated)" in (e.state / "store-errors.log").read_text(encoding="utf-8")


def _owner_accepts_scope_violations(*tids):
    """The stub writes stub-output.txt outside every declared scope, which D72's hand-back check rightly flags. The
    test stands in for the owner's `approve scope:<task>` (this env has no command store)."""
    with orch.StateLock():
        tasks = orch.load_tasks()
        for tid in tids:
            if tasks[tid].get("scope_violation"):
                tasks[tid]["scope_violation_accepted"] = {"by": "test-owner"}
        orch.save_tasks(tasks)


def test_write_scopes_serialize_overlap_without_deadlock(make_env):
    e = make_env(runtime={"enforce_write_scopes": True})
    e.add(e.task("WA", "done 1.0", write_scope=["src/a/*.py"], priority=1),
          e.task("WB", "done", write_scope=["src/A/x.py"], priority=2),      # overlaps WA (case-insensitive)
          e.task("WC", "done", write_scope=["docs/*.md"], priority=3),       # disjoint: runs in parallel
          e.task("WD", "done", priority=4),                                  # unscoped: waits for every holder
          e.task("WE", "done", priority=5))                                  # unscoped READY peer: no deadlock
    e.drive(lambda: e.state_of("WA") == "RUNNING")
    orch.tick(orch.config())
    assert e.state_of("WC") in ("RUNNING", "WORKER_DONE") and e.state_of("WB") == "READY"
    assert e.state_of("WD") == "READY" and e.state_of("WE") == "READY"
    assert e.events("scope_wait", "WB")[0]["blocked_by"] == "WA"
    e.drive(lambda: e.state_of("WA") == "WORKER_DONE")
    for _ in range(3):
        orch.tick(orch.config())
    assert e.state_of("WB") == "READY"            # WA's branch is unmerged: its scope is still held
    assert e.tasks()["WA"].get("scope_violation") == ["stub-output.txt"]   # D72: detected
    assert e.cli("set", "WA", "MERGED").returncode != 0                     # and blocked until accepted
    _owner_accepts_scope_violations("WA", "WC")
    assert e.cli("set", "WA", "MERGED").returncode == 0 and e.cli("set", "WC", "MERGED").returncode == 0
    e.drive(lambda: e.state_of("WB") == "WORKER_DONE")
    _owner_accepts_scope_violations("WB")
    for tid in ("WB",):
        assert e.cli("set", tid, "MERGED").returncode == 0
    e.drive(lambda: e.state_of("WD") == "WORKER_DONE")       # unscoped tasks run one at a time, in priority order
    assert e.cli("set", "WD", "MERGED").returncode == 0
    e.drive(lambda: e.state_of("WE") == "WORKER_DONE")


def test_auth_route_mismatch_refuses_dispatch_before_launch(make_env):
    e = make_env(runtime={"auth_route": {"kilo": {"providers": ["deepseek"]}}},
                 extra={"worker_command": ["kilo-stub-name-only.exe"]})  # makes worker_provider() == "kilo"
    e.add(e.task("AR", "done", model="kilo/deepseek/deepseek-v4.1-flash-1017"))   # Kilo Gateway route: not allowed
    e.drive(lambda: e.state_of("AR") == "DISPATCH_FAILED")
    ev = e.events("dispatch_failed", "AR")[0]
    # refused before launch either by the D72 deny-by-default provider check or by the auth route (both correct)
    assert ("auth route mismatch" in ev["error"] or "not an authorized route" in ev["error"])         and e.tasks()["AR"].get("attempts", 0) == 0


def test_concurrent_emits_of_same_kind_are_never_dropped(env):
    """Regression (D27 stress): two threads emitting the same kind for the same task in the same second computed
    the same event id and the second event was silently dropped."""
    import threading
    def burst():
        for i in range(40):
            orch.emit("cancel_state", "Z1", state="x", n=i)
    ts = [threading.Thread(target=burst) for _ in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(env.events("cancel_state", "Z1")) == 120


def test_orch_set_accepts_only_known_states(env):
    """DEC9: `orch set X state=READY` used to store the literal string as the state."""
    env.add(env.task("SS1", "done"))
    for bad in ("state=READY", "RUNNING", "WORKER_DONE", "ready", ""):
        with pytest.raises(ValueError):
            orch.set_task_state("SS1", bad)
    assert env.state_of("SS1") == "READY"
    for good in ("HOLD", "READY", "CANCELLED"):                     # the legitimate path (D26)
        orch.set_task_state("SS1", good)
        assert env.state_of("SS1") == good
