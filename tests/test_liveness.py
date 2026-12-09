"""CP15 liveness: every state, the parking/refusal rules, the Claude limit bug, and the resume threshold."""
from __future__ import annotations

from datetime import datetime, timezone

import liveness

NOW = 1_800_000_000.0


def _run(**over) -> dict:
    run = {"role": "worker", "started_epoch": NOW - 60, "last_event_epoch": NOW - 10,
           "process_alive": True, "lane_wait": None, "limit": None}
    run.update(over)
    return run


def _limit(**over) -> dict:
    limit = {"status": "rejected", "type": "five_hour", "resets_at_epoch": NOW + 3600}
    limit.update(over)
    return limit


def _event(kind: str, **payload) -> dict:
    return {"kind": kind, "payload": payload}


def _rate_limit(**payload) -> dict:
    payload.setdefault("resource", "rate_limit")
    return _event("resource.observed", **payload)


def _ended(reason: str = "success", is_error: bool = False) -> dict:
    return _event("session.ended", reason=reason, is_error=is_error)


# classify: the legitimate path and each time-based state ------------------------------------------------


def test_working_when_recent_output():
    result = liveness.classify(NOW, _run(last_event_epoch=NOW - 10))
    assert result["state"] == "working"
    assert result["since_epoch"] == NOW - 10
    assert result["resume_epoch"] is None
    assert "10 s" in result["reason"]


def test_quiet_between_thresholds():
    result = liveness.classify(NOW, _run(last_event_epoch=NOW - 400))
    assert result["state"] == "quiet"
    assert result["reason"] == "no output for 6 min"
    assert result["resume_epoch"] is None


def test_stalled_past_threshold():
    result = liveness.classify(NOW, _run(last_event_epoch=NOW - 1300))
    assert result["state"] == "stalled"
    assert "no output for 21 min" in result["reason"]
    assert result["resume_epoch"] is None


def test_thresholds_are_inclusive():
    assert liveness.classify(NOW, _run(last_event_epoch=NOW - 300))["state"] == "quiet"
    assert liveness.classify(NOW, _run(last_event_epoch=NOW - 299))["state"] == "working"
    assert liveness.classify(NOW, _run(last_event_epoch=NOW - 1200))["state"] == "stalled"
    assert liveness.classify(NOW, _run(last_event_epoch=NOW - 1199))["state"] == "quiet"


def test_custom_thresholds():
    run = _run(last_event_epoch=NOW - 100)
    assert liveness.classify(NOW, run, quiet_after_s=60, stalled_after_s=90)["state"] == "stalled"
    assert liveness.classify(NOW, run, quiet_after_s=60, stalled_after_s=101)["state"] == "quiet"


def test_missing_last_event_falls_back_to_start():
    result = liveness.classify(NOW, _run(last_event_epoch=None, started_epoch=NOW - 1300))
    assert result["state"] == "stalled"
    assert result["since_epoch"] == NOW - 1300
    recent = liveness.classify(NOW, _run(last_event_epoch=None, started_epoch=NOW - 10))
    assert recent["state"] == "working"
    assert "since start" in recent["reason"]


def test_missing_reference_does_not_crash():
    result = liveness.classify(NOW, {"process_alive": True})
    assert result["state"] == "working"
    assert result["since_epoch"] == NOW


def test_clock_skew_never_goes_negative():
    result = liveness.classify(NOW, _run(last_event_epoch=NOW + 500))
    assert result["state"] == "working"
    assert "0 s" in result["reason"]


# classify: ended ----------------------------------------------------------------------------------------


def test_not_alive_is_ended_even_when_it_would_be_stalled():
    result = liveness.classify(NOW, _run(process_alive=False, last_event_epoch=NOW - 9999))
    assert result["state"] == "ended"
    assert result["resume_epoch"] is None


def test_ended_overrides_a_rejected_limit_and_lane_wait():
    run = _run(process_alive=False, limit=_limit(), lane_wait={"holder": "gate run T9"})
    assert liveness.classify(NOW, run)["state"] == "ended"


# classify: parked_limit ---------------------------------------------------------------------------------


def test_parked_limit_is_not_stalled():
    run = _run(role="principal", last_event_epoch=NOW - 3600, limit=_limit())
    result = liveness.classify(NOW, run)
    assert result["state"] == "parked_limit"
    assert result["resume_epoch"] == NOW + 3600
    clock = datetime.fromtimestamp(NOW + 3600, tz=timezone.utc).strftime("%H:%M")
    assert result["reason"] == f"Claude 5-hour limit reached; resumes at {clock} UTC"
    assert result["since_epoch"] == NOW - 3600


def test_parked_limit_wins_over_a_lane_wait():
    run = _run(role="principal", last_event_epoch=NOW - 3600, limit=_limit(),
               lane_wait={"holder": "gate run T9"})
    assert liveness.classify(NOW, run)["state"] == "parked_limit"


def test_usage_limit_error_flag_alone_parks():
    run = _run(role="principal", last_event_epoch=NOW - 3600,
               limit={"status": "allowed", "type": "seven_day", "resets_at_epoch": NOW + 60,
                      "usage_limit_error": True})
    result = liveness.classify(NOW, run)
    assert result["state"] == "parked_limit"
    assert "7-day" in result["reason"]


def test_parked_without_reset_time_says_so():
    result = liveness.classify(NOW, _run(role="principal", last_event_epoch=NOW - 3600,
                                         limit=_limit(resets_at_epoch=None)))
    assert result["state"] == "parked_limit"
    assert result["resume_epoch"] is None
    assert "reset time unknown" in result["reason"]


def test_allowed_and_warning_limits_do_not_park():
    for status in ("allowed", "allowed_warning"):
        result = liveness.classify(NOW, _run(last_event_epoch=NOW - 3600, limit=_limit(status=status)))
        assert result["state"] == "stalled", status


def test_unknown_limit_type_is_passed_through():
    result = liveness.classify(NOW, _run(role="principal", last_event_epoch=NOW - 3600,
                                         limit=_limit(type="monthly_pool")))
    assert "Claude monthly_pool limit reached" in result["reason"]


# classify: waiting_lane ---------------------------------------------------------------------------------


def test_waiting_lane_is_not_stalled():
    run = _run(last_event_epoch=NOW - 3600, lane_wait={"holder": "gate run T9"})
    result = liveness.classify(NOW, run)
    assert result["state"] == "waiting_lane"
    assert result["reason"].startswith("waiting for the host lane held by gate run T9")
    assert result["resume_epoch"] is None


def test_waiting_lane_uses_the_lock_since_and_summary():
    run = _run(last_event_epoch=NOW - 3600,
               lane_wait={"holder": "gate run T9", "summary": "merge gate", "since_epoch": NOW - 900})
    result = liveness.classify(NOW, run)
    assert result["since_epoch"] == NOW - 900
    assert result["reason"] == "waiting for the host lane held by gate run T9 (merge gate)"


def test_waiting_lane_without_holder_still_reads_plainly():
    result = liveness.classify(NOW, _run(last_event_epoch=NOW - 3600, lane_wait={"summary": "busy"}))
    assert result["state"] == "waiting_lane"
    assert "held by another job" in result["reason"]


# limit_state --------------------------------------------------------------------------------------------


def test_limit_state_none_when_no_limit_information():
    events = [_event("session.started", model="m"), _event("message.final", role="assistant", chars=3),
              _ended("success", is_error=False)]
    assert liveness.limit_state(events) is None
    assert liveness.limit_state([]) is None
    assert liveness.limit_state(None) is None


def test_limit_state_reads_the_latest_observation():
    events = [
        _rate_limit(status="allowed", rateLimitType="five_hour", resetsAt="2026-12-04T12:00:00Z"),
        _rate_limit(status="rejected", rateLimitType="seven_day", resetsAt="2026-12-05T12:00:00Z"),
    ]
    state = liveness.limit_state(events)
    assert state["status"] == "rejected"
    assert state["type"] == "seven_day"
    expected = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc).timestamp()
    assert state["resets_at_epoch"] == expected
    assert state["result_error"] is False
    assert state["usage_limit_error"] is False


def test_limit_state_accepts_an_epoch_and_missing_type():
    state = liveness.limit_state([_rate_limit(status="allowed_warning", resetsAt=1_800_000_000)])
    assert state["status"] == "allowed_warning"
    assert state["type"] is None
    assert state["resets_at_epoch"] == 1_800_000_000.0


def test_limit_state_bad_or_naive_reset_is_handled():
    assert liveness.limit_state([_rate_limit(status="rejected", resetsAt="not-a-time")])["resets_at_epoch"] is None
    naive = liveness.limit_state([_rate_limit(status="rejected", resetsAt="2026-12-04T12:00:00")])
    assert naive["resets_at_epoch"] == datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc).timestamp()


def test_limit_state_unrecognised_status_is_read_as_allowed():
    state = liveness.limit_state([_rate_limit(status="mystery", rateLimitType="five_hour")])
    assert state["status"] == "allowed"


def test_limit_state_is_error_with_success_subtype_is_a_usage_limit():
    events = [
        _rate_limit(status="allowed", rateLimitType="five_hour", resetsAt="2026-12-04T12:00:00Z"),
        _ended("success", is_error=True),
    ]
    state = liveness.limit_state(events)
    assert state["status"] == "rejected"
    assert state["usage_limit_error"] is True
    assert state["result_error"] is True


def test_limit_state_bare_success_error_is_a_usage_limit():
    state = liveness.limit_state([_ended("success", is_error=True)])
    assert state["status"] == "rejected"
    assert state["type"] is None
    assert state["resets_at_epoch"] is None
    assert state["usage_limit_error"] is True


def test_limit_state_limit_named_category_is_a_usage_limit():
    events = [_event("error.provider", category="rate_limit_reached")]
    state = liveness.limit_state(events)
    assert state["status"] == "rejected"
    assert state["usage_limit_error"] is True


def test_limit_state_other_result_error_alone_is_not_limit_information():
    assert liveness.limit_state([_ended("error_max_turns", is_error=True)]) is None
    assert liveness.limit_state([_event("error.provider", category="error_during_execution")]) is None


def test_limit_state_other_result_error_does_not_override_a_clean_observation():
    events = [
        _rate_limit(status="allowed", rateLimitType="five_hour"),
        _ended("error_max_turns", is_error=True),
    ]
    state = liveness.limit_state(events)
    assert state["status"] == "allowed"
    assert state["result_error"] is True
    assert state["usage_limit_error"] is False


def test_limit_state_successful_result_keeps_an_observed_rejection():
    events = [
        _rate_limit(status="rejected", rateLimitType="five_hour", resetsAt="2026-12-04T12:00:00Z"),
        _ended("success", is_error=False),
    ]
    state = liveness.limit_state(events)
    assert state["status"] == "rejected"
    assert state["result_error"] is False
    assert state["usage_limit_error"] is False


def test_limit_state_ignores_non_rate_limit_resources():
    events = [_event("resource.observed", resource="cpu", status="rejected")]
    assert liveness.limit_state(events) is None


# should_resume ------------------------------------------------------------------------------------------


def test_should_resume_waits_for_reset_plus_jitter():
    limit = {"status": "rejected", "resets_at_epoch": NOW}
    assert liveness.should_resume(NOW + 119, limit) is False
    assert liveness.should_resume(NOW + 120, limit) is True
    assert liveness.should_resume(NOW + 121, limit) is True
    assert liveness.should_resume(NOW - 1, limit) is False


def test_should_resume_honours_a_custom_jitter():
    limit = {"status": "rejected", "resets_at_epoch": NOW}
    assert liveness.should_resume(NOW + 10, limit, jitter_s=30) is False
    assert liveness.should_resume(NOW + 30, limit, jitter_s=30) is True
    assert liveness.should_resume(NOW, limit, jitter_s=0) is True


def test_should_resume_without_a_usable_reset_is_false():
    assert liveness.should_resume(NOW, None) is False
    assert liveness.should_resume(NOW, {}) is False
    assert liveness.should_resume(NOW, {"resets_at_epoch": None}) is False
    assert liveness.should_resume(NOW, {"resets_at_epoch": "soon"}) is False
    assert liveness.should_resume(None, {"resets_at_epoch": NOW}) is False


# integration of the three functions ---------------------------------------------------------------------


def test_events_park_a_quiet_principal_and_then_resume():
    events = [
        _rate_limit(status="rejected", rateLimitType="five_hour", resetsAt="2026-12-04T03:10:00Z"),
        _ended("success", is_error=True),
    ]
    limit = liveness.limit_state(events)
    reset = datetime(2026, 12, 4, 3, 10, tzinfo=timezone.utc).timestamp()
    assert limit["resets_at_epoch"] == reset
    run = _run(role="principal", last_event_epoch=reset - 7200, limit=limit)
    result = liveness.classify(reset - 3600, run)
    assert result["state"] == "parked_limit"
    assert result["resume_epoch"] == reset
    assert liveness.should_resume(reset - 121, limit) is False
    assert liveness.should_resume(reset + 120, limit) is True
