"""CP15/R11 stall policy: alert and cancel-recommendation thresholds, recovery and the never-alert states (D26).

Every test feeds synthetic liveness reports and epochs; nothing reads a process, file, clock or network, so the file
is deterministic. Each refusal or edge path (no id, bad history, clock skew, malformed report) has its own case next
to the legitimate path.
"""
from __future__ import annotations

import stall_policy

NOW = 1_800_000_000.0


def _run(state: str = "stalled", **over) -> dict:
    run = {"kind": "worker", "id": "W1", "state": state, "reason": "no output and no CPU activity for 16 minutes",
           "since_utc": None, "resume_utc": None}
    run.update(over)
    return run


def _liveness(*runs: dict) -> dict:
    return {"runs": list(runs)}


def _decide(liveness, history=None, now: float = NOW, **kw) -> dict:
    return stall_policy.decide(liveness, {} if history is None else history, now, **kw)


# first sighting ----------------------------------------------------------------------------------------


def test_first_sighting_is_recorded_without_an_alert():
    result = _decide(_liveness(_run()))
    assert result["history"] == {"W1": NOW}
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []


def test_first_sighting_uses_now_not_the_liveness_since_time():
    # The stall may have begun earlier; the policy counts from when it was first observed stalled.
    result = _decide(_liveness(_run(since_utc="2000-01-01T00:00:00Z")))
    assert result["history"] == {"W1": NOW}


def test_caller_history_dict_is_not_mutated():
    history = {"W1": NOW - 1000}
    _decide(_liveness(_run()), history)
    assert history == {"W1": NOW - 1000}


def test_returned_history_keeps_the_first_stalled_epoch():
    result = _decide(_liveness(_run()), {"W1": NOW - 1000})
    assert result["history"] == {"W1": NOW - 1000}


# alert threshold ---------------------------------------------------------------------------------------


def test_alert_at_exactly_alert_after_seconds():
    first = _decide(_liveness(_run()), now=NOW)
    result = _decide(_liveness(_run()), first["history"], now=NOW + 900)
    assert len(result["alerts"]) == 1
    alert = result["alerts"][0]
    assert alert["id"] == "W1"
    assert alert["message"] == "Worker W1 has shown no output and no CPU activity for 15 minutes"
    assert alert["message"].startswith("Worker W1 has shown no output and no CPU activity for 15 minutes")
    assert result["recommend_cancel"] == []


def test_no_alert_just_before_the_alert_threshold():
    result = _decide(_liveness(_run()), {"W1": NOW - 899})
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []
    assert result["history"] == {"W1": NOW - 899}


def test_alert_minutes_are_whole_elapsed_minutes_rounded_down():
    result = _decide(_liveness(_run()), {"W1": NOW - 959})
    assert "for 15 minutes" in result["alerts"][0]["message"]


def test_a_one_minute_threshold_reads_in_the_singular():
    result = _decide(_liveness(_run()), {"W1": NOW - 60}, alert_after_s=60, cancel_after_s=3600)
    assert "for 1 minute" in result["alerts"][0]["message"]


def test_a_principal_is_named_as_the_principal():
    result = _decide(_liveness(_run(kind="principal", id="principal")), {"principal": NOW - 900})
    assert result["alerts"][0]["message"].startswith("Principal principal has shown no output")


def test_an_unknown_kind_is_still_named_in_plain_words():
    result = _decide(_liveness(_run(kind="mystery")), {"W1": NOW - 900})
    assert result["alerts"][0]["message"].startswith("Run W1 has shown no output")


# cancel threshold --------------------------------------------------------------------------------------


def test_cancel_recommendation_at_exactly_cancel_after_seconds():
    result = _decide(_liveness(_run()), {"W1": NOW - 2700})
    assert len(result["recommend_cancel"]) == 1
    rec = result["recommend_cancel"][0]
    assert rec["id"] == "W1"
    assert "for 45 minutes" in rec["message"]
    assert "cancelling it and starting it again is recommended" in rec["message"]
    assert "nothing is cancelled automatically" in rec["message"]


def test_no_cancel_just_before_the_cancel_threshold():
    result = _decide(_liveness(_run()), {"W1": NOW - 2699})
    assert len(result["alerts"]) == 1
    assert result["recommend_cancel"] == []


def test_the_cancel_entry_is_only_a_recommendation():
    result = _decide(_liveness(_run()), {"W1": NOW - 2700})
    assert set(result) == {"history", "alerts", "recommend_cancel"}
    assert set(result["recommend_cancel"][0]) == {"id", "message"}
    assert "recommended" in result["recommend_cancel"][0]["message"]


def test_a_run_past_cancel_stays_in_history_for_the_next_tick():
    result = _decide(_liveness(_run()), {"W1": NOW - 5000})
    assert result["history"] == {"W1": NOW - 5000}


# recovery ----------------------------------------------------------------------------------------------


def test_a_run_that_is_no_longer_stalled_is_dropped_from_history():
    result = _decide(_liveness(_run(state="working")), {"W1": NOW - 1000})
    assert result["history"] == {}
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []


def test_a_gone_run_is_dropped_from_history():
    result = _decide(_liveness(), {"W1": NOW - 1000})
    assert result["history"] == {}
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []


def test_recovery_then_a_new_stall_restarts_the_clock():
    recovered = _decide(_liveness(_run(state="working")), {"W1": NOW - 1000})
    assert recovered["history"] == {}
    again = _decide(_liveness(_run()), recovered["history"], now=NOW + 10)
    assert again["history"] == {"W1": NOW + 10}
    assert again["alerts"] == []


# never-alert states ------------------------------------------------------------------------------------


def test_quiet_working_waiting_and_parked_runs_never_alert():
    for state in ("working", "quiet", "waiting_lane", "parked_limit"):
        result = _decide(_liveness(_run(state=state)), {"W1": NOW - 99999})
        assert result["alerts"] == [], state
        assert result["recommend_cancel"] == [], state
        assert result["history"] == {}, state


def test_a_parked_principal_never_alerts_even_after_a_long_silence():
    run = _run(kind="principal", id="principal", state="parked_limit",
               reason="Claude 5-hour limit reached; resumes at 05:00 UTC")
    result = _decide(_liveness(run), {"principal": NOW - 99999})
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []
    assert result["history"] == {}


def test_an_unknown_state_never_alerts():
    result = _decide(_liveness(_run(state="mystery")), {"W1": NOW - 99999})
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []
    assert result["history"] == {}


def test_an_ended_run_never_alerts():
    result = _decide(_liveness(_run(state="ended")), {"W1": NOW - 99999})
    assert result["alerts"] == []
    assert result["history"] == {}


# multiple runs -----------------------------------------------------------------------------------------


def test_multiple_runs_are_reported_independently():
    runs = _liveness(_run(id="A"), _run(id="B"), _run(id="C", state="parked_limit"))
    history = {"A": NOW - 1000, "B": NOW - 60, "C": NOW - 99999}
    result = _decide(runs, history)
    assert [a["id"] for a in result["alerts"]] == ["A"]
    assert result["recommend_cancel"] == []
    assert result["history"] == {"A": NOW - 1000, "B": NOW - 60}


def test_multiple_runs_can_be_alerted_and_recommended_together():
    runs = _liveness(_run(id="A"), _run(id="B"))
    result = _decide(runs, {"A": NOW - 3000, "B": NOW - 900})
    assert [a["id"] for a in result["alerts"]] == ["A", "B"]
    assert [c["id"] for c in result["recommend_cancel"]] == ["A"]


def test_duplicate_ids_in_one_report_produce_one_alert():
    runs = _liveness(_run(id="W1"), _run(id="W1"))
    result = _decide(runs, {"W1": NOW - 900})
    assert len(result["alerts"]) == 1
    assert result["history"] == {"W1": NOW - 900}


# thresholds --------------------------------------------------------------------------------------------


def test_custom_thresholds_positionally():
    result = stall_policy.decide(_liveness(_run()), {"W1": NOW - 120}, NOW, 60, 120)
    assert len(result["alerts"]) == 1
    assert len(result["recommend_cancel"]) == 1


def test_a_zero_alert_threshold_alerts_on_the_first_sighting():
    result = _decide(_liveness(_run()), {}, alert_after_s=0)
    assert len(result["alerts"]) == 1


def test_an_unusable_threshold_falls_back_to_its_default():
    first = _decide(_liveness(_run()), now=NOW, alert_after_s=None, cancel_after_s="soon")
    assert first["alerts"] == []
    assert _decide(_liveness(_run()), first["history"], now=NOW + 899, alert_after_s=None)["alerts"] == []


def test_a_negative_threshold_is_clamped_to_zero():
    result = _decide(_liveness(_run()), {}, alert_after_s=-5)
    assert len(result["alerts"]) == 1


# malformed input ---------------------------------------------------------------------------------------


def test_malformed_liveness_never_raises():
    for liveness in (None, {}, {"runs": "nope"}, {"runs": None}, {"runs": [None, 5, "x"]}):
        result = stall_policy.decide(liveness, {"W1": NOW - 1000}, NOW)
        assert result == {"history": {}, "alerts": [], "recommend_cancel": []}


def test_a_stalled_run_without_an_id_is_skipped():
    result = _decide(_liveness(_run(id="")), {"W1": NOW - 900})
    assert result == {"history": {}, "alerts": [], "recommend_cancel": []}


def test_a_non_string_id_is_skipped():
    result = _decide(_liveness(_run(id=42)), {})
    assert result == {"history": {}, "alerts": [], "recommend_cancel": []}


def test_a_non_numeric_history_value_is_treated_as_a_new_sighting():
    result = _decide(_liveness(_run()), {"W1": "soon"})
    assert result["history"] == {"W1": NOW}
    assert result["alerts"] == []


def test_a_nan_or_infinite_history_value_is_treated_as_a_new_sighting():
    for bad in (float("nan"), float("inf"), float("-inf")):
        result = _decide(_liveness(_run()), {"W1": bad})
        assert result["history"] == {"W1": NOW}
        assert result["alerts"] == []


def test_a_bool_history_value_is_not_a_number():
    result = _decide(_liveness(_run()), {"W1": True})
    assert result["history"] == {"W1": NOW}
    assert result["alerts"] == []


def test_a_non_numeric_now_epoch_is_treated_as_zero():
    result = _decide(_liveness(_run()), {}, now=None)
    assert result["history"] == {"W1": 0.0}
    assert result["alerts"] == []


def test_a_history_epoch_in_the_future_gives_an_age_of_zero():
    result = _decide(_liveness(_run()), {"W1": NOW + 5000})
    assert result["history"] == {"W1": NOW + 5000}
    assert result["alerts"] == []
    assert result["recommend_cancel"] == []


def test_a_missing_history_map_is_read_as_empty():
    result = stall_policy.decide(_liveness(_run()), None, NOW)
    assert result["history"] == {"W1": NOW}
