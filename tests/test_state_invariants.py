"""R13C: task state-machine invariants (CONSOL §21); tests only, production code is not changed.

The first test drives a deterministic, seeded sequence of owner commands through the real command
inbox and supervisor tick against stub workers on a disposable synthetic repository.  After every tick
it checks:

* every task state is one the supervisor knows;
* at most one live runner per task, and no runner PID is shared by two tasks;
* a task leaves MERGED only through an owner ``set_task_state`` for that task;
* nothing dispatches while a pause/emergency stop is in force, and a task that is READY during an
  emergency stop stays READY until the owner resumes.

The sequence is bounded by construction (a fixed number of steps, one tick loop, a wall-clock guard)
and the whole test is designed to finish well inside a minute.  A fixed coverage tail guarantees the
pause/resume and emergency-stop paths are exercised even if the seeded prefix does not select them.

The second test walks every state (known and unknown) through ``orch.set_task_state`` and asserts the
validation contract exactly: settable states are accepted and recorded, every other state raises
``ValueError`` mentioning ``invalid state`` and leaves the task untouched.  It also covers the three
documented guards (RUNNING, plan hold, unaccepted write-scope violation), all without changing
production code.

If a real defect is found, keep the test and mark it ``xfail(strict=True)`` with the reason, then
describe it in ``reports/R13C.md``.  No provider, network, elevation or manual process termination is
used: only stub workers and the supervisor's own owned-job cancellation (D34), triggered through the
legitimate owner ``emergency_stop`` command.
"""
from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass

import pytest

import commands as owner_commands
import orch

#: Every task state this revision may write.  The sets are taken from the orch constants; the extra names
#: are lifecycle/terminal states written in ``orch.tick``/``set_task_state`` or accepted by the principal
#: broker (``REVIEWED``), plus the documented terminal states from ``api.TERMINAL_TASK_STATES``.
KNOWN_TASK_STATES = frozenset(
    set(orch.DISPATCHABLE)
    | set(orch.DEP_SATISFIED)
    | set(orch.SCOPE_HOLDING)
    | set(orch.PRINCIPAL_SETTABLE)
    | set(orch.TASK_SETTABLE)
    | {"READY", "RUNNING", "RETRY_WAIT", "WORKER_DONE", "WORKER_STOPPED", "WORKER_FAILED",
       "REVIEWING", "PARKED", "REVIEWED"}
)

#: States that are deliberately not settable by hand: the supervisor owns them (see orch.TASK_SETTABLE).
NOT_SETTABLE = KNOWN_TASK_STATES - orch.TASK_SETTABLE

#: States a random owner ``set_task_state`` may request (commands.OWNER_STATES is the owner-command contract).
OWNER_SET_STATES = tuple(sorted(owner_commands.OWNER_STATES))

BOGUS_STATES = ("", "ready", "READY ", "state=READY", "UNKNOWN", "DISPATCHED", "MERGED ")

SQLITE = {"event_store": True, "project_id": "p-r13c-state"}


@dataclass(frozen=True)
class OwnerStep:
    """One owner command in the seeded model sequence."""

    kind: str
    task: str | None = None
    state: str | None = None

    def args(self) -> dict:
        if self.kind == "set_task_state":
            return {"task": self.task, "state": self.state, "note": "r13c model"}
        if self.kind == "cancel_task":
            return {"task": self.task, "reason": "r13c model"}
        if self.kind == "emergency_stop":
            return {"reason": "r13c model"}
        return {}


# ---------------------------------------------------------------- invariant helpers
def snapshot(e) -> dict:
    """The parts of every task an invariant needs, read from the supervisor's own registry."""
    return {tid: {"state": t.get("state"), "runner_pid": t.get("runner_pid")}
            for tid, t in e.tasks().items()}


def assert_known_states(tasks: dict) -> None:
    bad = {tid: t.get("state") for tid, t in tasks.items() if t.get("state") not in KNOWN_TASK_STATES}
    assert not bad, f"task(s) in an unknown state: {bad}"


def assert_one_runner_per_task(before: dict, tasks: dict) -> None:
    """No task is RUNNING twice: a RUNNING task has one runner PID and no PID serves two tasks."""
    owners: dict[int, str] = {}
    for tid, t in tasks.items():
        if t.get("state") != "RUNNING":
            continue
        pid = t.get("runner_pid")
        assert pid, f"{tid} is RUNNING without a runner_pid"
        assert pid not in owners, f"runner pid {pid} is recorded for both {owners[pid]} and {tid}"
        owners[pid] = tid
    for tid, t in tasks.items():
        prior = before.get(tid) or {}
        old_pid, new_pid = prior.get("runner_pid"), t.get("runner_pid")
        if prior.get("state") == "RUNNING" and t.get("state") == "RUNNING" and old_pid and new_pid:
            # A runner recorded as pid 0 is an intent not yet spawned (``launch`` persists it, then the pid); the
            # dispatch-pending adoption path may fill it in.  A change between two real pids is a second runner.
            assert old_pid == new_pid, (
                f"{tid} stayed RUNNING but its runner changed {old_pid} -> {new_pid} "
                "(a second runner for one task)")


def assert_merged_is_absorbing(before: dict, tasks: dict, step: OwnerStep) -> None:
    """MERGED may only be left by the owner's explicit set_task_state for that same task."""
    for tid, prior in before.items():
        if prior.get("state") != "MERGED":
            continue
        now = (tasks.get(tid) or {}).get("state")
        if now == "MERGED":
            continue
        assert step.kind == "set_task_state" and step.task == tid, (
            f"{tid} left MERGED to {now!r} through {step.kind!r}, not an owner set_task_state for {tid}")


def assert_no_dispatch_while_halted(before: dict, tasks: dict, e) -> None:
    """A paused supervisor may not start a runner (this is the gate in ``orch.tick``).

    STOP is deliberately not part of this check: it ends the daemon rather than gating a tick, and the
    owner ``resume`` command must make dispatch legal again.  The STOP-file gap after a command ``resume``
    is a separate finding, covered by ``test_owner_resume_command_clears_stop_after_emergency_stop``.
    """
    if not (e.state / "PAUSE").exists():
        return
    started = {tid for tid, t in tasks.items()
               if t.get("state") == "RUNNING" and (before.get(tid) or {}).get("state") != "RUNNING"}
    assert not started, f"task(s) dispatched while dispatch was halted: {sorted(started)}"


def check_invariants(e, before: dict, step: OwnerStep) -> None:
    tasks = e.tasks()
    assert_known_states(tasks)
    assert_one_runner_per_task(before, tasks)
    assert_merged_is_absorbing(before, tasks, step)
    assert_no_dispatch_while_halted(before, tasks, e)


# ---------------------------------------------------------------- seeded model
def seeded_steps(seed: int = 20261207, length: int = 18) -> list[OwnerStep]:
    """A seeded sequence of owner commands with guaranteed coverage of pause/resume/emergency stop.

    The random tasks are T1..T5 plus the initially MERGED M1; H1 is reserved for the coverage tail so the
    "nothing dispatches after an emergency stop until resume" invariant always has a live READY task.
    """
    rng = random.Random(seed)
    choices = ["set_task_state", "cancel_task", "pause", "resume", "emergency_stop"]
    weights = [46, 18, 12, 18, 6]
    random_tasks = ["T1", "T2", "T3", "T4", "T5", "M1"]
    steps: list[OwnerStep] = []
    for _ in range(length):
        kind = rng.choices(choices, weights=weights, k=1)[0]
        if kind == "set_task_state":
            # Bias towards M1 so leaving MERGED through an owner set is exercised in the random part too.
            task = "M1" if rng.random() < 0.22 else rng.choice(random_tasks)
            steps.append(OwnerStep(kind, task, rng.choice(OWNER_SET_STATES)))
        elif kind == "cancel_task":
            steps.append(OwnerStep(kind, rng.choice(random_tasks)))
        else:
            steps.append(OwnerStep(kind))

    # Coverage guarantees: at least one pause, one emergency stop, one owner set on the MERGED task, and a
    # resume after the last emergency stop (otherwise the run could end permanently halted).
    if not any(s.kind == "pause" for s in steps):
        steps.insert(1, OwnerStep("pause"))
    if not any(s.kind == "emergency_stop" for s in steps):
        steps.insert(len(steps) // 2, OwnerStep("emergency_stop"))
    if not any(s.kind == "set_task_state" and s.task == "M1" for s in steps):
        steps.insert(3, OwnerStep("set_task_state", "M1", "HOLD"))
    last_stop = max((i for i, s in enumerate(steps) if s.kind == "emergency_stop"), default=-1)
    if not any(s.kind == "resume" for s in steps[last_stop + 1:]):
        steps.append(OwnerStep("resume"))

    # Deterministic coverage tail: pause (if not already), ready the reserved task, stop, ready it again
    # while halted, confirm no dispatch, then resume and let it run.  H1 is never touched before this tail.
    steps += [
        OwnerStep("pause"),
        OwnerStep("set_task_state", "H1", "READY"),
        OwnerStep("emergency_stop"),
        OwnerStep("set_task_state", "H1", "READY"),
        OwnerStep("set_task_state", "H1", "READY"),
        OwnerStep("resume"),
    ]
    return steps


def run_step(e, step: OwnerStep, cid: str, ticks: int = 2) -> None:
    """Submit one command, tick the supervisor, and check invariants after every tick."""
    orch.event_store().submit_command(cid, step.kind, step.args(), "cli")
    for _ in range(ticks):
        before = snapshot(e)
        orch.tick(orch.config())
        check_invariants(e, before, step)
        time.sleep(0.05)
    final = orch.event_store().get_command(cid)
    assert final is not None and final["state"] in ("succeeded", "rejected", "failed"), (
        f"command {cid} did not finish: {final}")


def test_owner_command_sequences_preserve_state_invariants(make_env):
    e = make_env(extra=SQLITE, runtime={"max_workers": 3, "tick_seconds": 0.1})
    e.add(
        e.task("M1", "done", state="MERGED"),                     # starts merged: must stay merged unless owner sets
        e.task("T1", "exit0 0.2", state="HOLD"),
        e.task("T2", "exit0 0.2", state="HOLD"),
        e.task("T3", "exit0 0.2", state="HOLD"),
        e.task("T4", "exit0 0.2", state="HOLD"),
        e.task("T5", "exit0 0.2", state="HOLD"),
        e.task("H1", "exit0 0.2", state="HOLD"),                   # reserved for the coverage tail
    )
    assert e.state_of("M1") == "MERGED"

    deadline = time.monotonic() + 55.0
    steps = seeded_steps()
    assert steps[-1].kind == "resume", "the coverage tail must end with the owner resume"
    for i, step in enumerate(steps[:-1]):
        assert time.monotonic() < deadline, "seeded model exceeded its 55 s budget"
        run_step(e, step, f"r13c-model-{i:03d}")

    # The pause/emergency tail has set H1 READY while dispatch is halted: it must still be READY and it must
    # not have been dispatched.  Only the owner resume (the final step) may release it.
    assert e.state_of("H1") == "READY", "H1 did not survive the emergency stop as a dispatchable task"
    assert e.events("dispatched", "H1") == [], "H1 dispatched before the owner resumed"

    # Settle: the resume frees dispatch, then the stub run completes.  Invariants are checked after every tick.
    resume = steps[-1]
    run_step(e, resume, f"r13c-model-{len(steps) - 1:03d}")
    for _ in range(60):
        if e.state_of("H1") == "WORKER_STOPPED":
            break
        before = snapshot(e)
        orch.tick(orch.config())
        check_invariants(e, before, resume)
        time.sleep(0.05)
    assert e.state_of("H1") == "WORKER_STOPPED"
    assert len(e.events("dispatched", "H1")) == 1, "expected exactly one dispatch of H1 after resume"


def test_no_dispatch_between_emergency_stop_and_resume(make_env):
    """The specific invariant, isolated: a READY task waits through an emergency stop until the owner resumes.

    This is split from the seeded model so the sequence of commands is explicit and the assertion is not
    timing-dependent: the READY task is created behind a pause, the emergency stop runs, several ticks pass,
    the owner re-sets READY (allowed while paused), more ticks pass, and only the owner's resume dispatches.
    """
    e = make_env(extra=SQLITE, runtime={"max_workers": 3, "tick_seconds": 0.1})
    e.add(e.task("W1", "exit0 0.2", state="HOLD"))
    pause = OwnerStep("pause")
    run_step(e, pause, "r13c-halt-000")
    run_step(e, OwnerStep("set_task_state", "W1", "READY"), "r13c-halt-001")
    assert e.state_of("W1") == "READY"

    run_step(e, OwnerStep("emergency_stop"), "r13c-halt-002")
    assert e.state_of("W1") == "HOLD"                              # emergency stop holds dispatchable work
    assert (e.state / "PAUSE").exists() and (e.state / "STOP").exists()

    run_step(e, OwnerStep("set_task_state", "W1", "READY"), "r13c-halt-003")
    for _ in range(5):
        before = snapshot(e)
        orch.tick(orch.config())
        check_invariants(e, before, OwnerStep("set_task_state", "W1", "READY"))
        assert e.state_of("W1") == "READY", "a task dispatched after an emergency stop and before resume"
        time.sleep(0.05)
    assert e.events("dispatched", "W1") == []

    run_step(e, OwnerStep("resume"), "r13c-halt-004")
    for _ in range(30):
        before = snapshot(e)
        orch.tick(orch.config())
        check_invariants(e, before, OwnerStep("resume"))
        if e.state_of("W1") == "WORKER_STOPPED":
            break
        time.sleep(0.05)
    assert e.state_of("W1") == "WORKER_STOPPED"
    assert len(e.events("dispatched", "W1")) == 1


@pytest.mark.xfail(
    strict=True,
    reason="commands.execute('resume') removes PAUSE/DRAIN but not STOP; emergency_stop writes STOP, so the "
           "owner resume command cannot restart the daemon and a later supervisor exits before executing it "
           "(the CLI 'orch resume' does clear STOP). See reports/R13C.md.",
)
def test_owner_resume_command_clears_stop_after_emergency_stop(make_env):
    """R13C finding: the owner resume command must clear the STOP that emergency_stop wrote.

    This mirrors the CLI contract (``test_stop_makes_supervise_exit`` asserts ``orch resume`` clears STOP).
    The command executor does not do it, so a resume submitted through the owner inbox after an emergency
    stop leaves STOP behind.  ``strict=True`` turns an unnoticed fix into a failing suite so the marker is
    removed when production is corrected.
    """
    e = make_env(extra=SQLITE)
    e.add(e.task("W1", "done", state="READY"))
    run_step(e, OwnerStep("emergency_stop"), "r13c-stop-000")
    assert (e.state / "STOP").exists() and (e.state / "PAUSE").exists()
    run_step(e, OwnerStep("resume"), "r13c-stop-001")
    assert not (e.state / "STOP").exists(), (
        "the owner resume command left STOP: the next supervisor will exit before it can execute the resume")


@pytest.mark.xfail(
    strict=True,
    reason="orch.tick() decodes the worker's done file with json.loads() and no retry/atomic read; a worker "
           "between open(w) and the end of json.dump leaves a partial file and crashes the tick with "
           "JSONDecodeError instead of handling the completion conservatively. See reports/R13C.md.",
)
def test_tick_tolerates_a_partially_written_done_file(make_env):
    """A worker writes its done file non-atomically; a tick that sees the file mid-write must not crash.

    The supervisor already treats a missing done file as "not finished".  This reproduces the partial-file
    window deterministically: a RUNNING task whose runner is gone (policy: process the completion) with an
    empty done file.  ``orch.tick`` currently raises ``json.decoder.JSONDecodeError``.
    """
    e = make_env(extra=SQLITE)
    e.add(e.task("D1", "done", state="HOLD"))
    with orch.StateLock():
        tasks = orch.load_tasks()
        t = tasks["D1"]
        t.update(state="RUNNING", runner_pid=0, runner_start=None, attempts=1,
                 run_record=str(e.state / "runs" / "D1-1.json"))
        orch.save_tasks(tasks)
    (e.state / "runs").mkdir(parents=True, exist_ok=True)
    (e.state / "runs" / "D1-1.json").write_text("{}", encoding="utf-8")
    (e.state / "done" / "D1.json").write_text("", encoding="utf-8")
    orch.tick(orch.config())                                        # must not raise
    assert e.state_of("D1") in KNOWN_TASK_STATES                    # no unknown state from a partial read


# ---------------------------------------------------------------- exhaustive set_task_state validation
def _reset(e, tid: str = "S1", state: str = "HOLD", **fields) -> None:
    """Put the test task back into a known state with only the fields the next check needs."""
    with orch.StateLock():
        tasks = orch.load_tasks()
        t = tasks[tid]
        t["state"] = state
        for name in ("plan_hold", "scope_violation", "scope_violation_accepted", "runner_pid", "runner_start",
                     "dispatch_pending", "continue_prompt_file"):
            t.pop(name, None)
        t.update(fields)
        orch.save_tasks(tasks)


def test_set_task_state_accepts_exactly_the_settable_states(env):
    """Every known state and hostile spelling goes through the real validator; legal is exact, illegal refuses."""
    env.add(env.task("S1", "done", state="HOLD"))
    assert NOT_SETTABLE, "the supervisor-owned set must not be empty"
    assert orch.TASK_SETTABLE == {"READY", "HOLD", "CONTINUE", "ACCEPTED", "REJECTED", "CANCELLED",
                                  "MERGED", "NEEDS_FIX"}
    assert orch.PRINCIPAL_SETTABLE < orch.TASK_SETTABLE

    all_states = sorted(KNOWN_TASK_STATES | set(BOGUS_STATES))
    for state in all_states:
        _reset(env, state="HOLD")
        before = env.tasks()["S1"]
        before_history = len(before.get("history", []))
        if state in orch.TASK_SETTABLE:
            orch.set_task_state("S1", state, note=f"legal {state}")
            after = env.tasks()["S1"]
            assert after["state"] == state
            assert len(after.get("history", [])) == before_history + 1
            assert after["history"][-1].endswith(f"-> {state} legal {state}")
        else:
            with pytest.raises(ValueError, match="invalid state"):
                orch.set_task_state("S1", state)
            after = env.tasks()["S1"]
            assert after["state"] == "HOLD"
            assert len(after.get("history", [])) == before_history

    # A non-string state is refused by the same membership check; nothing is written.
    _reset(env)
    with pytest.raises(ValueError, match="invalid state"):
        orch.set_task_state("S1", None)  # type: ignore[arg-type]
    assert env.state_of("S1") == "HOLD"

    # continue_prompt is persisted only with a successful set, and every settable state works on an unknown id
    # only after the id check (unknown task is a distinct error).
    _reset(env)
    orch.set_task_state("S1", "CONTINUE", continue_prompt="prompt.md")
    assert env.tasks()["S1"]["continue_prompt_file"] == "prompt.md"
    for state in sorted(orch.TASK_SETTABLE):
        with pytest.raises(ValueError, match="unknown task"):
            orch.set_task_state("NO-SUCH-TASK", state)


def test_set_task_state_refuses_running_plan_held_and_scope_violating_tasks(env):
    """The three documented guards, each with the legitimate path next to the refusal (D26/D72/D66)."""
    env.add(env.task("S1", "done", state="HOLD"))

    # RUNNING with a live runner: every set is refused.
    try:
        _reset(env, state="RUNNING", runner_pid=os.getpid(), runner_start=orch.proc_start(os.getpid()))
        for state in sorted(orch.TASK_SETTABLE):
            with pytest.raises(ValueError, match="is running"):
                orch.set_task_state("S1", state)
        assert env.state_of("S1") == "RUNNING"
    finally:
        _reset(env)

    # Plan hold: HOLD is legal, dispatchable READY/CONTINUE are refused (D66, owner-only release).
    try:
        _reset(env, state="HOLD", plan_hold="MSG-1")
        orch.set_task_state("S1", "HOLD")
        for state in ("READY", "CONTINUE"):
            with pytest.raises(ValueError, match="awaits the owner's approval"):
                orch.set_task_state("S1", state)
        assert env.state_of("S1") == "HOLD"
    finally:
        _reset(env)

    # Unaccepted write-scope violation: MERGED/ACCEPTED refused, other owner states allowed (D72).
    try:
        _reset(env, state="WORKER_DONE", scope_violation=["outside/file.py"])
        for state in ("MERGED", "ACCEPTED"):
            with pytest.raises(ValueError, match="outside its write scope"):
                orch.set_task_state("S1", state)
        assert env.state_of("S1") == "WORKER_DONE"
        orch.set_task_state("S1", "REJECTED")
        assert env.state_of("S1") == "REJECTED"
        _reset(env, state="WORKER_DONE", scope_violation=["outside/file.py"],
               scope_violation_accepted={"by": "owner", "command_id": "c-1"})
        orch.set_task_state("S1", "MERGED")
        assert env.state_of("S1") == "MERGED"
    finally:
        _reset(env)
