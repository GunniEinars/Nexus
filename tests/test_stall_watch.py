"""S2 stall watch: both real stalls of 11 Dec, the legitimate non-stall paths and every refusal/edge rule (D26).

Pure data only: no files, processes, network or clock reads.
"""
from __future__ import annotations

import pytest

import stall_watch as sw

NOW = 1_800_000_000.0


def task(state: str, *, depends_on=None, write_scope=None, hold_reason=None, title="a task") -> dict:
    return {"state": state, "depends_on": list(depends_on or []), "write_scope": list(write_scope or []),
            "hold_reason": hold_reason, "title": title}


def call(tasks, *, running_workers=None, gate=None, principal=None, limit=None,
         quiet_s=3600.0, quiet_after_s=600.0):
    return sw.blockers(tasks, NOW, running_workers=list(running_workers or []), gate=gate,
                       principal=principal or {"active": False, "since_epoch": NOW - 5000},
                       limit=limit, last_progress_epoch=NOW - quiet_s, quiet_after_s=quiet_after_s)


def by_task(result, task_id):
    return [b for b in result["blockers"] if b["task"] == task_id]


def find(result, *, task_id=None, waits_for=None, who=None):
    found = []
    for blocker in result["blockers"]:
        if task_id is not None and blocker["task"] != task_id:
            continue
        if waits_for is not None and blocker["waits_for"] != waits_for:
            continue
        if who is not None and blocker["who_must_act"] != who:
            continue
        found.append(blocker)
    return found


def test_stale_reserve_park_with_waiting_work_is_stuck():
    tasks = {f"T{i}": task("WORKER_DONE", title=f"worker result {i}") for i in (1, 2, 3)}
    limit = {"type": "weekly_reserve", "resume_utc": "2026-12-14T20:00:00Z",
             "reason": "90% weekly reserve reached"}
    result = call(tasks, limit=limit, quiet_s=15 * 60)

    assert result["stuck"] is True
    assert result["quiet_s"] == 900.0
    owner = find(result, who="owner")
    assert len(owner) == 1
    assert owner[0] == {"task": None, "waits_for": "principal parked", "who_must_act": "owner",
                        "detail": "90% weekly reserve reached"}
    # Every WORKER_DONE task also names the inactive principal's review/merge work.
    assert len(find(result, who="principal", waits_for="review/merge")) == 3
    assert len(by_task(result, None)) == 1


def test_gate_scope_wait_and_hold():
    tasks = {
        "N39": task("ACCEPTED", write_scope=["src/command_center/**"], title="integration"),
        "F01": task("READY", write_scope=["src/command_center/*.py"], title="follow-up"),
        "F02": task("READY", depends_on=["F01"], write_scope=["tests/test_f02.py"], title="after F01"),
        "R01": task("HOLD", hold_reason="sources not staged", title="research"),
    }
    gate = {"task": "N39", "started_epoch": NOW - 125.0, "eta_s": 90.0}
    result = call(tasks, gate=gate, quiet_s=3600)

    assert result["stuck"] is False
    gate_blocker = find(result, waits_for="gate")
    assert gate_blocker == [{"task": "N39", "waits_for": "gate", "who_must_act": "gate",
                             "detail": "running for 2:05, ETA 1:30"}]
    assert find(result, task_id="F01") == [{
        "task": "F01", "waits_for": "files held by N39", "who_must_act": "principal",
        "detail": "Write scope overlaps N39 (ACCEPTED), whose branch is not merged."}]
    assert find(result, task_id="F02") == [{
        "task": "F02", "waits_for": "dependency F01", "who_must_act": "principal",
        "detail": "Depends on F01 (READY), which is not merged."}]
    assert find(result, task_id="R01") == [{
        "task": "R01", "waits_for": "hold", "who_must_act": "canonical",
        "detail": "On hold: sources not staged"}]
    # N39 itself is waiting for review/merge (accepted, principal inactive) alongside the gate report.
    assert len(by_task(result, "N39")) == 2
    assert len(find(result, task_id="N39", waits_for="review/merge", who="principal")) == 1


def test_workers_running_is_not_stuck():
    tasks = {"T1": task("WORKER_DONE")}
    result = call(tasks, running_workers=["T1"], quiet_s=3600)
    assert result["stuck"] is False
    assert "1 worker(s) are running" in result["summary"]


def test_no_waiting_work_is_not_stuck():
    tasks = {"M1": task("MERGED"), "R1": task("RUNNING")}
    result = call(tasks, quiet_s=3600)
    assert result["stuck"] is False
    assert result["blockers"] == []
    assert result["summary"] == "Nothing is waiting for action."


def test_quiet_below_threshold_is_not_stuck():
    tasks = {"T1": task("READY")}
    result = call(tasks, quiet_s=599.0, quiet_after_s=600.0)
    assert result["stuck"] is False
    assert result["quiet_s"] == 599.0
    assert "599s ago" in result["summary"]


def test_quiet_at_threshold_is_stuck():
    tasks = {"T1": task("READY")}
    result = call(tasks, quiet_s=600.0, quiet_after_s=600.0)
    assert result["stuck"] is True
    assert result["quiet_s"] == 600.0


def test_ready_without_blockers_waits_for_supervisor():
    result = call({"T1": task("READY")})
    assert find(result, task_id="T1") == [{
        "task": "T1", "waits_for": "a free worker slot", "who_must_act": "supervisor",
        "detail": "The READY task has no blocker and is waiting for a free worker slot."}]


def test_continue_behaves_like_ready():
    result = call({"T1": task("CONTINUE")})
    blocker = find(result, task_id="T1")[0]
    assert blocker["waits_for"] == "a free worker slot"
    assert blocker["who_must_act"] == "supervisor"

    blocked = call({"A": task("MERGED"), "T1": task("CONTINUE", depends_on=["GHOST"])})
    blocker = find(blocked, task_id="T1")[0]
    assert blocker["waits_for"] == "dependency GHOST"
    assert blocker["who_must_act"] == "principal"


def test_active_principal_is_not_stuck_and_has_no_review_blocker():
    tasks = {"T1": task("WORKER_DONE"), "T2": task("ACCEPTED")}
    result = call(tasks, principal={"active": True, "since_epoch": NOW - 10}, quiet_s=3600)
    assert result["stuck"] is False
    assert find(result, waits_for="review/merge") == []
    assert result["blockers"] == []
    assert "principal is active" in result["summary"]


@pytest.mark.parametrize("reason", [
    "owner decision needed",
    "owner must approve the scope",
    "awaiting approval from the user",
    "blocked on #12",
    "needs review before approval",
])
def test_owner_hold_reasons_name_the_owner(reason):
    result = call({"H1": task("HOLD", hold_reason=reason)})
    blockers = find(result, task_id="H1")
    assert len(blockers) == 1
    assert blockers[0]["waits_for"] == "hold"
    assert blockers[0]["who_must_act"] == "owner"
    assert reason in blockers[0]["detail"]


@pytest.mark.parametrize("reason", ["sources not staged", "waiting for upstream data", "blocked on credentials"])
def test_other_hold_reasons_name_canonical(reason):
    result = call({"H1": task("HOLD", hold_reason=reason)})
    blocker = find(result, task_id="H1")[0]
    assert blocker["who_must_act"] == "canonical"
    assert blocker["waits_for"] == "hold"


def test_hold_without_reason_is_not_waiting_work():
    tasks = {"H1": task("HOLD", hold_reason=None), "H2": task("HOLD", hold_reason="   ")}
    result = call(tasks, quiet_s=3600)
    assert result["stuck"] is False
    assert result["blockers"] == []


def test_hold_takes_precedence_over_dependency_and_scope():
    tasks = {
        "N39": task("ACCEPTED", write_scope=["src/**"]),
        "H1": task("HOLD", depends_on=["N39"], write_scope=["src/x.py"],
                   hold_reason="sources not staged"),
    }
    result = call(tasks)
    blocker = find(result, task_id="H1")[0]
    assert blocker["who_must_act"] == "canonical"
    assert blocker["waits_for"] == "hold"


def test_limit_allowance_and_reserve_name_owner():
    for limit_type in ("allowance", "daily_allowance", "weekly_reserve", "Weekly_Reserve"):
        result = call({}, limit={"type": limit_type, "resume_utc": "2026-12-14T20:00:00Z",
                                 "reason": f"{limit_type} hit"})
        blocker = result["blockers"][0]
        assert blocker["who_must_act"] == "owner"
        assert blocker["task"] is None
        assert blocker["waits_for"] == "principal parked"
        assert blocker["detail"] == f"{limit_type} hit"


def test_non_reserve_limit_is_nobody_resuming_at_time():
    limit = {"type": "five_hour", "resume_utc": "2026-12-14T20:00:00Z", "reason": "5-hour usage limit"}
    result = call({}, limit=limit)
    assert result["blockers"] == [{
        "task": None, "waits_for": "principal parked",
        "who_must_act": "nobody (resumes at 2026-12-14T20:00:00Z)", "detail": "5-hour usage limit"}]
    assert result["stuck"] is False


def test_limit_without_reason_has_plain_english_detail():
    result = call({}, limit={"type": "five_hour", "resume_utc": "2026-12-14T20:00:00Z", "reason": None})
    assert result["blockers"][0]["detail"] == "principal parked"


def test_gate_eta_unknown_and_seconds_formatting():
    gate = {"task": "G1", "started_epoch": NOW - 65.4, "eta_s": None}
    result = call({"T1": task("READY")}, gate=gate)
    blocker = find(result, waits_for="gate")[0]
    assert blocker == {"task": "G1", "waits_for": "gate", "who_must_act": "gate",
                       "detail": "running for 1:05, ETA unknown"}
    assert result["stuck"] is False


def test_gate_and_limit_are_reported_once():
    tasks = {f"T{i}": task("READY") for i in range(3)}
    gate = {"task": "G9", "started_epoch": NOW - 5.0, "eta_s": 0.0}
    limit = {"type": "seven_day", "resume_utc": "2026-12-15T00:00:00Z", "reason": "weekly cap"}
    result = call(tasks, gate=gate, limit=limit)
    assert len(find(result, waits_for="gate")) == 1
    assert len(find(result, waits_for="principal parked")) == 1
    assert len(find(result, waits_for="a free worker slot")) == 3


def test_blockers_ordered_owner_canonical_principal_gate_supervisor():
    tasks = {
        "S1": task("READY"),
        "W1": task("WORKER_DONE"),
        "C1": task("HOLD", hold_reason="sources not staged"),
        "O1": task("HOLD", hold_reason="owner decision needed"),
    }
    gate = {"task": "G1", "started_epoch": NOW - 10.0, "eta_s": 20.0}
    result = call(tasks, gate=gate)
    assert [b["who_must_act"] for b in result["blockers"]] == [
        "owner", "canonical", "principal", "gate", "supervisor"]


def test_unmerged_dependency_blocks_even_when_principal_is_active():
    tasks = {
        "A": task("RUNNING"),
        "B": task("READY", depends_on=["A"]),
    }
    result = call(tasks, principal={"active": True, "since_epoch": NOW - 1})
    assert find(result, task_id="B", waits_for="dependency A", who="principal")
    assert result["stuck"] is False


def test_merged_dependency_does_not_block():
    tasks = {
        "A": task("MERGED"),
        "B": task("READY", depends_on=["A"]),
    }
    result = call(tasks)
    assert find(result, task_id="B", waits_for="a free worker slot", who="supervisor")


def test_missing_dependency_is_reported_as_unmerged():
    result = call({"B": task("READY", depends_on=["GHOST"])})
    blocker = find(result, task_id="B")[0]
    assert blocker["waits_for"] == "dependency GHOST"
    assert blocker["who_must_act"] == "principal"
    assert "not an open task" in blocker["detail"]


def test_multiple_dependencies_produce_one_blocker_for_the_task():
    tasks = {
        "A": task("RUNNING"),
        "C": task("ACCEPTED"),
        "B": task("READY", depends_on=["A", "C"]),
    }
    result = call(tasks)
    assert len(by_task(result, "B")) == 1
    assert by_task(result, "B")[0]["waits_for"] == "dependency A"


SCOPE_CASES = [
    ("src/a.py", "src/a.py", True),
    ("src/a.py", "src/b.py", False),
    ("src/a.py", "src/*.py", True),
    ("src/*.py", "src/a.py", True),
    ("src/deep/nested/x.py", "src/**", True),
    ("src/command_center/x.py", "src/command_center/**", True),
    ("tests/x.py", "src/command_center/**", False),
    ("src/foo/bar/baz.py", "src/foo/*.py", True),
    ("src/foobar.py", "src/foo*.py", True),
    ("src/foo*.py", "src/bar*.py", False),
    ("tests/x.py", "**/*.py", True),
    ("src\\a.py", "src/a.py", True),
    ("./src/b.py", "src/b*.py", True),
    ("SRC/A.PY", "src/a.py", True),
]


@pytest.mark.parametrize("first,second,expected", SCOPE_CASES)
def test_glob_overlap_rules(first, second, expected):
    tasks = {
        "T": task("READY", write_scope=[first]),
        "H": task("RUNNING", write_scope=[second]),
    }
    result = call(tasks)
    blocked = bool(find(result, task_id="T", waits_for="files held by H", who="principal"))
    assert blocked is expected


@pytest.mark.parametrize("holder_state", sorted(sw.HOLDING_STATES))
def test_scope_holding_states_block(holder_state):
    tasks = {
        "T": task("READY", write_scope=["src/x.py"]),
        "H": task(holder_state, write_scope=["src/*.py"]),
    }
    result = call(tasks)
    assert find(result, task_id="T", waits_for="files held by H", who="principal")


@pytest.mark.parametrize("holder_state", ["MERGED", "PARKED", "READY", "CONTINUE"])
def test_non_holding_states_do_not_block_scope(holder_state):
    tasks = {
        "T": task("READY", write_scope=["src/x.py"]),
        "H": task(holder_state, write_scope=["src/*.py"]),
    }
    result = call(tasks)
    assert not find(result, task_id="T", waits_for="files held by H")


def test_task_does_not_block_itself_on_scope():
    result = call({"T": task("ACCEPTED", write_scope=["src/x.py"])})
    blocker = find(result, task_id="T")[0]
    assert blocker["waits_for"] == "review/merge"
    assert blocker["who_must_act"] == "principal"


def test_review_merge_blocker_only_for_inactive_principal():
    inactive = call({"T": task("WORKER_DONE")})
    assert find(inactive, task_id="T", waits_for="review/merge", who="principal")
    active = call({"T": task("WORKER_DONE")}, principal={"active": True, "since_epoch": NOW - 1})
    assert not find(active, waits_for="review/merge")


def test_summary_is_one_non_empty_line():
    cases = [
        call({}),
        call({"T": task("READY")}, quiet_s=10),
        call({"T": task("READY")}),
        call({"T": task("READY")}, running_workers=["R1"]),
        call({"T": task("READY")}, gate={"task": "G1", "started_epoch": NOW - 1, "eta_s": None}),
        call({"T": task("WORKER_DONE")}, principal={"active": True, "since_epoch": NOW - 1}),
    ]
    for result in cases:
        assert isinstance(result["summary"], str)
        assert result["summary"].strip()
        assert "\n" not in result["summary"]
