"""One honest status: single state, plain-English headline, who is working and the Start mission control (D26).

Every test passes literal data and epochs; the module is pure, so nothing reads a file, process, clock or network.
"""
from __future__ import annotations

import math

import honest_status

NOW = 1_797_238_800.0
RESUME_ISO = "2026-12-14T09:00:00Z"
RESUME_EPOCH = 1_797_238_800.0


def _principal(**over) -> dict:
    principal = {"active": True, "kind": "interactive", "model": "opus", "account": "team@example.test",
                 "since_epoch": NOW - 300}
    principal.update(over)
    return principal


def _workers(*models: str) -> list[dict]:
    return [{"task": f"T{index}", "model": model, "provider": "deepseek"} for index, model in enumerate(models, 1)]


def _gate(task: str = "S5", started: float = NOW - 65, eta_s: float = 120) -> dict:
    return {"task": task, "started_epoch": started, "eta_s": eta_s}


def _limit(kind: str = "weekly_reserve", resume=RESUME_ISO, reason: str = "weekly reserve reached") -> dict:
    return {"type": kind, "resume_utc": resume, "reason": reason}


def _paused(by: str = "owner", reason: str = "owner is reviewing the plan") -> dict:
    return {"by": by, "reason": reason}


def _stall(stuck: bool = False, blockers: list[dict] | None = None, quiet_s: float = 900.0) -> dict:
    return {"stuck": stuck, "quiet_s": quiet_s, "blockers": list(blockers or []), "summary": "summary"}


def _blocker(detail: str = "Claude weekly usage reached the reserve", actor: str = "owner",
             waits_for: str = "principal parked", task: str | None = None) -> dict:
    return {"task": task, "waits_for": waits_for, "who_must_act": actor, "detail": detail}


def _status(**over) -> dict:
    args = {"principal": None, "workers": [], "gate": None, "limit": None, "paused": None, "stall": None}
    args.update(over)
    return honest_status.status(NOW, **args)


def test_idle_when_nothing_is_present():
    result = _status()
    assert result["state"] == "idle"
    assert result["headline"] == "Idle: nothing is waiting"
    assert result["start_mission"]["state"] == "ok"
    assert result["who"] == {"principal": None, "workers": []}


def test_empty_dicts_and_empty_blockers_are_not_activity_or_waiting():
    result = _status(principal={}, gate={}, limit={}, paused={}, stall={"stuck": False, "blockers": []})
    assert result["state"] == "idle"
    assert result["headline"] == "Idle: nothing is waiting"


def test_state_priority_chain():
    blocker = _blocker()
    stuck = _status(principal=_principal(active=False), workers=_workers("deepseek"), gate=_gate(),
                    limit=_limit(), paused=_paused(), stall=_stall(True, [blocker]))
    assert stuck["state"] == "stuck"

    parked = _status(principal=_principal(), workers=_workers("deepseek"), gate=_gate(),
                     limit=_limit(), stall=_stall(False, [blocker]))
    assert parked["state"] == "parked"

    working = _status(principal=_principal(), workers=_workers("deepseek"), gate=_gate(),
                      stall=_stall(False, [blocker]))
    assert working["state"] == "working"

    waiting = _status(stall=_stall(False, [blocker]))
    assert waiting["state"] == "waiting"

    idle = _status()
    assert idle["state"] == "idle"


def test_working_principal_workers_and_gate_headline():
    result = _status(principal=_principal(model="sonnet", kind="headless"),
                     workers=_workers("deepseek-a", "deepseek-b"), gate=_gate("S5", NOW - 65))
    assert result["state"] == "working"
    assert result["headline"] == (
        "Working: the principal (sonnet, headless) and 2 worker(s); gate for S5 running 1:05")
    assert result["start_mission"]["state"] == "ok"


def test_working_principal_with_no_workers_still_uses_the_template():
    result = _status(principal=_principal(model="opus", kind="interactive"))
    assert result["headline"] == "Working: the principal (opus, interactive) and 0 worker(s)"


def test_working_workers_only_and_gate_only():
    workers_only = _status(workers=_workers("deepseek-a", "deepseek-b"))
    assert workers_only["headline"] == "Working: 2 worker(s)"
    gate_only = _status(gate=_gate("N39", NOW - 125))
    assert gate_only["headline"] == "Working: gate for N39 running 2:05"


def test_gate_elapsed_truncates_and_clock_skew_reads_zero():
    future = _status(gate=_gate("S5", NOW + 100))
    assert future["headline"].endswith("gate for S5 running 0:00")
    missing = _status(gate={"task": "S5"})
    assert missing["headline"].endswith("gate for S5 running 0:00")
    fractional = _status(gate=_gate("S5", NOW - 65.9))
    assert fractional["headline"].endswith("gate for S5 running 1:05")


def test_working_unknown_principal_fields_and_missing_gate_task_read_plain_words():
    result = _status(principal={"active": True}, gate={})
    assert result["headline"] == "Working: the principal (unknown, unknown) and 0 worker(s)"
    gate = _status(gate={"started_epoch": NOW - 10})
    assert gate["headline"] == "Working: gate for a task running 0:10"


def test_parked_limit_headline_with_time_and_queue_start():
    result = _status(limit=_limit(resume=RESUME_ISO, reason="weekly reserve reached"))
    assert result["state"] == "parked"
    assert result["headline"] == "Parked until 09:00 UTC (weekly reserve reached)"
    assert result["start_mission"] == {"state": "queue", "text": "Will start at 09:00 UTC"}


def test_parked_accepts_epoch_resume_time():
    result = _status(limit=_limit(resume=RESUME_EPOCH, reason="allowance used"))
    assert result["headline"] == "Parked until 09:00 UTC (allowance used)"
    assert result["start_mission"] == {"state": "queue", "text": "Will start at 09:00 UTC"}


def test_parked_limit_without_usable_resume_time_warns_and_says_unknown():
    result = _status(limit=_limit(resume=None, reason="reserve reached"))
    assert result["state"] == "parked"
    assert result["headline"] == "Parked until an unknown time (reserve reached)"
    assert result["start_mission"]["state"] == "warn"
    assert "ready" not in result["headline"].lower()


def test_parked_limit_reason_fallback_uses_the_limit_type():
    result = _status(limit={"type": "weekly_reserve", "resume_utc": RESUME_ISO, "reason": "  "})
    assert result["headline"] == "Parked until 09:00 UTC (weekly reserve limit)"


def test_paused_by_owner_and_project_headlines_and_warnings():
    owner = _status(paused=_paused("owner", "owner is reviewing the plan"))
    assert owner["state"] == "parked"
    assert owner["headline"] == "Paused by you (owner is reviewing the plan)"
    assert owner["start_mission"]["state"] == "warn"

    project = _status(paused=_paused("project", "project finished its day"))
    assert project["headline"] == "Paused by the project (project finished its day)"
    assert project["start_mission"]["state"] == "warn"

    unknown = _status(paused={"by": "other", "reason": ""})
    assert unknown["headline"] == "Paused (no reason given)"
    assert unknown["start_mission"]["state"] == "warn"


def test_pause_outranks_limit_and_does_not_queue():
    result = _status(limit=_limit(resume=RESUME_ISO), paused=_paused("owner", "paused by owner"))
    assert result["state"] == "parked"
    assert result["headline"] == "Paused by you (paused by owner)"
    assert result["start_mission"]["state"] == "warn"


def test_stuck_headline_and_start_warning():
    blocker = _blocker("Claude weekly usage reached the reserve", actor="owner")
    result = _status(stall=_stall(True, [blocker], quiet_s=959.0))
    assert result["state"] == "stuck"
    assert result["headline"] == (
        "Stuck: nothing has moved for 15 min; owner must act (Claude weekly usage reached the reserve)")
    assert result["start_mission"]["state"] == "warn"


def test_stuck_minutes_round_down_and_handle_bad_quiet_time():
    blocker = _blocker()
    floor = _status(stall=_stall(True, [blocker], quiet_s=59.0))
    assert "for 0 min;" in floor["headline"]
    bad = _status(stall={"stuck": True, "quiet_s": float("nan"), "blockers": [blocker]})
    assert "for 0 min;" in bad["headline"]


def test_stuck_without_blocker_fields_uses_plain_fallbacks():
    result = _status(stall={"stuck": True, "quiet_s": 60.0, "blockers": [{}]})
    assert result["state"] == "stuck"
    assert result["headline"] == "Stuck: nothing has moved for 1 min; someone must act (work is waiting)"


def test_waiting_uses_the_first_blocker_detail():
    first = _blocker("Depends on F01 (READY), which is not merged.", actor="principal", waits_for="dependency F01")
    second = _blocker("Write scope overlaps S5.", actor="principal", waits_for="files held by S5")
    result = _status(stall=_stall(False, [first, second]))
    assert result["state"] == "waiting"
    assert result["headline"] == "Waiting: Depends on F01 (waiting), which is not merged."
    assert result["start_mission"]["state"] == "ok"


def test_waiting_without_detail_uses_waits_for_then_fallback():
    via_waits_for = _status(stall=_stall(False, [{"waits_for": "gate", "who_must_act": "gate"}]))
    assert via_waits_for["headline"] == "Waiting: gate"
    fallback = _status(stall=_stall(False, [{}]))
    assert fallback["headline"] == "Waiting: work is waiting"


def test_ready_word_never_appears_in_any_non_idle_headline():
    cases = [
        _status(limit=_limit(reason="ready to resume at the reset")),
        _status(paused=_paused("owner", "ready when you are")),
        _status(workers=_workers("deepseek")),
        _status(gate=_gate("READY")),
        _status(stall=_stall(False, [_blocker("The READY task has no blocker")])),
        _status(stall=_stall(True, [_blocker("The READY task is waiting; owner must act")])),
    ]
    for result in cases:
        assert "ready" not in result["headline"].lower(), result["headline"]
    assert cases[0]["headline"] == "Parked until 09:00 UTC (waiting to resume at the reset)"
    assert cases[4]["headline"] == "Waiting: The waiting task has no blocker"


def test_eleventh_of_december_weekly_reserve_park_with_waiting_work_is_not_idle_or_ready():
    limit = _limit("weekly_reserve", RESUME_ISO,
                   "Claude weekly usage reached the reserve (99%, setting principal_weekly_reserve); "
                   "the principal is parked so your weekly cap is not exhausted")
    blocker = _blocker("Claude weekly usage reached the reserve (99%, setting principal_weekly_reserve); "
                       "the principal is parked so your weekly cap is not exhausted", actor="owner")
    stuck = _status(limit=limit, stall=_stall(True, [blocker], quiet_s=900.0))
    assert stuck["state"] == "stuck"
    assert stuck["state"] != "idle"
    assert "idle" not in stuck["headline"].lower()
    assert "ready" not in stuck["headline"].lower()
    assert stuck["start_mission"]["state"] == "warn"

    parked = _status(limit=limit, stall=_stall(False, [blocker], quiet_s=900.0))
    assert parked["state"] == "parked"
    assert parked["headline"].startswith("Parked until 09:00 UTC (")
    assert "idle" not in parked["headline"].lower()
    assert "ready" not in parked["headline"].lower()
    assert parked["start_mission"] == {"state": "queue", "text": "Will start at 09:00 UTC"}


def test_start_mission_for_working_waiting_and_idle_is_ok():
    for result in (
        _status(principal=_principal()),
        _status(workers=_workers("deepseek")),
        _status(gate=_gate()),
        _status(stall=_stall(False, [_blocker()])),
        _status(),
    ):
        assert result["start_mission"]["state"] == "ok"


def test_who_reports_principal_identity_and_worker_models():
    result = _status(principal=_principal(model="opus", kind="headless", account="work@example.test"),
                     workers=_workers("deepseek-chat", "deepseek-reasoner"))
    assert result["who"]["principal"] == {"model": "opus", "kind": "headless", "account": "work@example.test"}
    assert [worker["model"] for worker in result["who"]["workers"]] == ["deepseek-chat", "deepseek-reasoner"]
    assert result["who"]["workers"][0]["task"] == "T1"
    assert result["who"]["workers"][0]["provider"] == "deepseek"


def test_who_handles_missing_principal_account_and_bad_worker_entries():
    result = _status(principal={"active": False, "model": "opus", "kind": "interactive", "account": None},
                     workers=[{"task": "S5", "model": "deepseek"}, "not-a-dict", 7])
    assert result["who"]["principal"] == {"model": "opus", "kind": "interactive", "account": None}
    assert result["who"]["workers"] == [{"task": "S5", "model": "deepseek", "provider": None}]
    assert result["state"] == "working"


def test_malformed_inputs_never_raise_and_read_as_absent():
    result = honest_status.status(float("nan"), principal="bad", workers="bad", gate="bad",
                                  limit="bad", paused="bad", stall="bad")
    assert result["state"] == "idle"
    assert result["headline"] == "Idle: nothing is waiting"
    bad_stall = _status(stall={"stuck": False, "blockers": "bad", "quiet_s": "bad"})
    assert bad_stall["state"] == "idle"
    assert math.isfinite(NOW)


# D178: Resume acts on the cause of the state, broadest first, labelled with what it resumes (one test per state).
def test_resume_targets_all_autonomy_when_paused_by_the_owner():
    from honest_status import resume_action
    assert resume_action({"by": "owner", "reason": "x"}, {"type": "weekly_reserve"}) == \
        {"target": "autonomy", "label": "Resume all autonomy"}


def test_resume_targets_the_project_when_the_project_is_paused():
    from honest_status import resume_action
    assert resume_action({"by": "project", "reason": "x"}, {"type": "weekly_reserve"})["target"] == "project"


def test_resume_targets_the_principal_when_its_activations_are_paused():
    from honest_status import resume_action
    assert resume_action({"by": "principal", "reason": "x"}, None)["target"] == "principal_paused"


def test_resume_lifts_the_limit_park_only_when_nothing_broader_is_paused():
    from honest_status import resume_action
    assert resume_action(None, {"type": "weekly_reserve"}) == {"target": "principal_limit", "label": "Lift the limit park now"}


def test_no_resume_when_nothing_is_stopped():
    """Legitimate path (D26): a working or idle project offers no Resume."""
    from honest_status import resume_action, status
    assert resume_action(None, None) is None and resume_action({}, {}) is None
    out = status(0.0, principal={"active": True, "kind": "headless", "model": "opus"}, workers=[], gate=None,
                 limit=None, paused=None, stall=None)
    assert out["resume"] is None
