"""G6 liveness report: every state, the busy/quiet distinction, sleep gaps, network loss and ordering (D26).

Each test feeds synthetic facts and an injected ``busy`` sampler; nothing reads processes, files, the clock or the
network, so the whole file is deterministic.
"""
from __future__ import annotations

from datetime import datetime, timezone

import liveness_report

NOW = 1_800_000_000.0


def _run(**over) -> dict:
    run = {"kind": "worker", "id": "W1", "pid": 4242, "started_epoch": NOW - 60,
           "last_event_epoch": NOW - 10, "ended": False, "waiting_lane": False}
    run.update(over)
    return run


def _limit(**over) -> dict:
    limit = {"reason": "Claude 5-hour limit reached",
             "resume_utc": _iso(NOW + 3600)}
    limit.update(over)
    return limit


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _quiet_busy(pid):
    return False


def _recorder(answer: bool, calls: list):
    def busy(pid):
        calls.append(pid)
        return answer
    return busy


def _one(result: dict) -> dict:
    assert len(result["runs"]) == 1
    return result["runs"][0]


# working ------------------------------------------------------------------------------------------------


def test_working_with_recent_output():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 10)], _quiet_busy, None, None))
    assert entry["kind"] == "worker"
    assert entry["id"] == "W1"
    assert entry["state"] == "working"
    assert entry["resume_utc"] is None
    assert entry["since_utc"].endswith("Z")
    assert "10 seconds" in entry["reason"]


def test_recent_output_does_not_sample_busy():
    calls: list = []
    liveness_report.report(NOW, [_run(last_event_epoch=NOW - 10)], _recorder(True, calls), None, None)
    assert calls == []


def test_working_with_no_output_yet_since_start():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=None, started_epoch=NOW - 10)],
                                        _quiet_busy, None, None))
    assert entry["state"] == "working"
    assert "since start" in entry["reason"]


def test_clock_skew_never_goes_negative():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW + 500)], _quiet_busy, None, None))
    assert entry["state"] == "working"
    assert "0 seconds" in entry["reason"]


# quiet / stalled and the busy distinction ---------------------------------------------------------------


def test_quiet_when_busy_but_silent():
    calls: list = []
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 400)],
                                        _recorder(True, calls), None, None))
    assert entry["state"] == "quiet"
    assert "running a long step" in entry["reason"]
    assert "6 minutes" in entry["reason"]
    assert calls == [4242]


def test_stalled_when_silent_and_not_busy():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 1000)],
                                        _recorder(False, []), None, None))
    assert entry["state"] == "stalled"
    assert entry["reason"].startswith("no output and no CPU activity for 16 minutes")


def test_busy_never_stalls():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 1800)],
                                        _recorder(True, []), None, None))
    assert entry["state"] == "quiet"
    assert "running a long step" in entry["reason"]
    assert "no CPU activity" not in entry["reason"]


def test_five_to_fifteen_minutes_not_busy_is_quiet():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 600)],
                                        _recorder(False, []), None, None))
    assert entry["state"] == "quiet"
    assert entry["reason"] == "no output for 10 minutes"


def test_thresholds_are_inclusive():
    def state(seconds: float) -> str:
        return _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - seconds)],
                                           _recorder(False, []), None, None))["state"]

    assert state(299) == "working"
    assert state(300) == "quiet"
    assert state(899) == "quiet"
    assert state(900) == "stalled"


# ended --------------------------------------------------------------------------------------------------


def test_ended_run_ignores_silence_and_is_not_sampled():
    calls: list = []
    entry = _one(liveness_report.report(NOW, [_run(ended=True, last_event_epoch=NOW - 9999)],
                                        _recorder(True, calls), None, None))
    assert entry["state"] == "ended"
    assert entry["reason"] == "the run has ended"
    assert entry["resume_utc"] is None
    assert calls == []


def test_ended_wins_over_a_limit_and_a_lane_wait():
    run = _run(kind="principal", ended=True, last_event_epoch=NOW - 9999, waiting_lane=True)
    entry = _one(liveness_report.report(NOW, [run], _quiet_busy, _limit(), None))
    assert entry["state"] == "ended"


# parked_limit -------------------------------------------------------------------------------------------


def test_principal_parked_on_a_limit_with_resume_time():
    run = _run(kind="principal", last_event_epoch=NOW - 3600)
    entry = _one(liveness_report.report(NOW, [run], _quiet_busy, _limit(), None))
    assert entry["state"] == "parked_limit"
    assert entry["kind"] == "principal"
    assert "Claude 5-hour limit reached" in entry["reason"]
    clock = datetime.fromtimestamp(NOW + 3600, tz=timezone.utc).strftime("%H:%M")
    assert f"resumes at {clock} UTC" in entry["reason"]
    assert entry["resume_utc"] == _iso(NOW + 3600)
    assert entry["since_utc"] == _iso(NOW - 3600)


def test_parked_is_not_stalled_even_after_a_long_silence():
    run = _run(kind="principal", last_event_epoch=NOW - 9999)
    entry = _one(liveness_report.report(NOW, [run], _recorder(False, []), _limit(), None))
    assert entry["state"] == "parked_limit"


def test_parked_reason_does_not_repeat_the_resume_time():
    limit = _limit(reason="Claude limit reached; resumes at 05:00 UTC")
    entry = _one(liveness_report.report(NOW, [_run(kind="principal")], _quiet_busy, limit, None))
    assert entry["reason"].count("resumes at") == 1


def test_parked_without_a_resume_time_says_so():
    entry = _one(liveness_report.report(NOW, [_run(kind="principal")], _quiet_busy,
                                        {"reason": "Claude limit reached"}, None))
    assert entry["state"] == "parked_limit"
    assert entry["resume_utc"] is None
    assert "reset time unknown" in entry["reason"]


def test_parked_without_a_reason_uses_a_plain_default():
    entry = _one(liveness_report.report(NOW, [_run(kind="principal")], _quiet_busy,
                                        {"resume_utc": NOW + 60}, None))
    assert "Claude usage limit reached" in entry["reason"]
    assert entry["resume_utc"] == _iso(NOW + 60)


def test_parked_resume_accepts_an_epoch_number():
    entry = _one(liveness_report.report(NOW, [_run(kind="principal")], _quiet_busy,
                                        {"reason": "limit", "resume_utc": NOW + 120}, None))
    assert entry["resume_utc"] == _iso(NOW + 120)


def test_unparseable_resume_is_never_guessed():
    entry = _one(liveness_report.report(NOW, [_run(kind="principal")], _quiet_busy,
                                        {"reason": "limit", "resume_utc": "soon"}, None))
    assert entry["resume_utc"] is None
    assert "reset time unknown" in entry["reason"]


def test_a_limit_does_not_park_a_worker():
    entry = _one(liveness_report.report(NOW, [_run(kind="worker", last_event_epoch=NOW - 1000)],
                                        _recorder(False, []), _limit(), None))
    assert entry["state"] == "stalled"


def test_a_principal_without_a_limit_uses_the_time_rule():
    entry = _one(liveness_report.report(NOW, [_run(kind="principal", last_event_epoch=NOW - 1000)],
                                        _recorder(False, []), None, None))
    assert entry["state"] == "stalled"
    assert entry["kind"] == "principal"


# waiting_lane -------------------------------------------------------------------------------------------


def test_waiting_lane_is_not_stalled_and_is_not_sampled():
    calls: list = []
    entry = _one(liveness_report.report(NOW, [_run(waiting_lane=True, last_event_epoch=NOW - 3600)],
                                        _recorder(True, calls), None, None))
    assert entry["state"] == "waiting_lane"
    assert "host lane" in entry["reason"]
    assert entry["resume_utc"] is None
    assert calls == []


def test_waiting_lane_wins_over_recent_events():
    entry = _one(liveness_report.report(NOW, [_run(waiting_lane=True, last_event_epoch=NOW - 1)],
                                        _quiet_busy, None, None))
    assert entry["state"] == "waiting_lane"


def test_a_parked_principal_is_not_also_shown_as_waiting():
    entry = _one(liveness_report.report(NOW, [_run(kind="principal", waiting_lane=True)],
                                        _quiet_busy, _limit(), None))
    assert entry["state"] == "parked_limit"


# host: sleep gaps ---------------------------------------------------------------------------------------


def test_sleep_gap_does_not_count_as_a_stall():
    run = _run(last_event_epoch=NOW - 1800)
    entry = _one(liveness_report.report(NOW, [run], _recorder(False, []), None, {"sleep_gap_s": 1800}))
    assert entry["state"] == "working"
    assert "the PC was asleep for 30 minutes" in entry["reason"]


def test_a_partial_sleep_gap_is_excluded_from_the_silence():
    run = _run(last_event_epoch=NOW - 1200)
    entry = _one(liveness_report.report(NOW, [run], _recorder(False, []), None, {"sleep_gap_s": 600}))
    assert entry["state"] == "quiet"
    assert "no output for 10 minutes" in entry["reason"]
    assert "asleep for 10 minutes" in entry["reason"]


def test_a_sleep_gap_does_not_hide_a_genuine_stall():
    run = _run(last_event_epoch=NOW - 1800)
    entry = _one(liveness_report.report(NOW, [run], _recorder(False, []), None, {"sleep_gap_s": 300}))
    assert entry["state"] == "stalled"
    assert "no CPU activity for 25 minutes" in entry["reason"]
    assert "asleep for 5 minutes" in entry["reason"]


def test_zero_sleep_gap_adds_no_note():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 10)], _quiet_busy, None,
                                        {"sleep_gap_s": 0}))
    assert "asleep" not in entry["reason"]


# host: network ------------------------------------------------------------------------------------------


def test_network_loss_adds_a_reason_without_changing_the_state():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 10)], _quiet_busy, None,
                                        {"network_ok": False}))
    assert entry["state"] == "working"
    assert "the network is unreachable" in entry["reason"]


def test_network_ok_true_adds_no_note():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 10)], _quiet_busy, None,
                                        {"network_ok": True}))
    assert "network" not in entry["reason"]


def test_network_loss_alone_does_not_make_a_stall():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 10)], _quiet_busy, None,
                                        {"network_ok": False}))
    assert entry["state"] != "stalled"


def test_network_loss_is_reported_alongside_a_real_stall():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 1000)],
                                        _recorder(False, []), None, {"network_ok": False}))
    assert entry["state"] == "stalled"
    assert "the network is unreachable" in entry["reason"]


def test_ended_run_gets_no_host_notes():
    entry = _one(liveness_report.report(NOW, [_run(ended=True)], _quiet_busy, None,
                                        {"sleep_gap_s": 600, "network_ok": False}))
    assert entry["reason"] == "the run has ended"


# ordering -----------------------------------------------------------------------------------------------


def test_stalled_runs_come_first_and_the_rest_keep_their_order():
    runs = [_run(id="A", last_event_epoch=NOW - 10),
            _run(id="B", last_event_epoch=NOW - 1000),
            _run(id="C", ended=True)]
    result = liveness_report.report(NOW, runs, _recorder(False, []), None, None)
    assert [entry["id"] for entry in result["runs"]] == ["B", "A", "C"]
    assert result["runs"][0]["state"] == "stalled"


def test_multiple_stalled_runs_keep_their_relative_order():
    runs = [_run(id="A", last_event_epoch=NOW - 10),
            _run(id="B", last_event_epoch=NOW - 1000),
            _run(id="C", last_event_epoch=NOW - 400),
            _run(id="D", last_event_epoch=NOW - 2000)]
    result = liveness_report.report(NOW, runs, _recorder(False, []), None, None)
    assert [entry["id"] for entry in result["runs"]] == ["B", "D", "A", "C"]


# malformed input ----------------------------------------------------------------------------------------


def test_runs_not_a_list_yields_an_empty_report():
    assert liveness_report.report(NOW, None, _quiet_busy, None, None) == {"runs": []}
    assert liveness_report.report(NOW, "nope", _quiet_busy, None, None) == {"runs": []}


def test_a_non_dict_run_does_not_crash():
    entry = _one(liveness_report.report(NOW, [42], _quiet_busy, None, None))
    assert entry["state"] == "working"
    assert entry["id"] == ""


def test_a_missing_pid_or_bad_sampler_reads_as_not_busy():
    for pid in (None, 0, -1, "4242", True, 4242.0):
        entry = _one(liveness_report.report(NOW, [_run(pid=pid, last_event_epoch=NOW - 1000)],
                                            _recorder(True, []), None, None))
        assert entry["state"] == "stalled", pid


def test_a_sampler_that_raises_reads_as_not_busy():
    def boom(pid):
        raise RuntimeError("sampler failed")

    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 1000)], boom, None, None))
    assert entry["state"] == "stalled"


def test_a_non_callable_sampler_reads_as_not_busy():
    entry = _one(liveness_report.report(NOW, [_run(last_event_epoch=NOW - 1000)], None, None, None))
    assert entry["state"] == "stalled"


def test_missing_now_epoch_does_not_crash():
    entry = _one(liveness_report.report(None, [_run(last_event_epoch=NOW - 10)], _quiet_busy, None, None))
    assert entry["state"] == "working"


def test_missing_host_and_limit_are_accepted():
    entry = _one(liveness_report.report(NOW, [_run()], _quiet_busy, None, None))
    assert entry["state"] == "working"
