"""RP1 (plan section 7.2, D188): the morning report can name the Autopilot run record it is given.

The optional input is the shape of ``orch.autopilot_view``. When it is not passed at all the report keeps exactly its
existing keys; when it is passed (including ``None``) the report gains an ``autopilot`` section.
"""
import morning_report as mr

SINCE = "2026-12-10T22:00:00Z"
LIMIT = "6 hours, until Tue 07:00 UTC"


def test_absent_input_leaves_report_unchanged_without_the_new_section(tmp_path):
    report = mr.build(tmp_path, SINCE)

    assert set(report) == {"since_utc", "done", "rejected", "parked", "usage", "hours_unattended"}


def test_explicit_none_gives_none_section_and_rest_unchanged(tmp_path):
    legacy = mr.build(tmp_path, SINCE)
    report = mr.build(tmp_path, SINCE, None)

    assert report["autopilot"] is None
    assert {k: v for k, v in report.items() if k != "autopilot"} == legacy


def test_ended_run_summary(tmp_path):
    run = {
        "active": False,
        "kind": "hours",
        "limit": LIMIT,
        "started_utc": "2026-12-10T20:00:00Z",
        "ended_utc": "2026-12-11T02:00:00Z",
        "end_reason": "the time limit was reached",
    }

    report = mr.build(tmp_path, SINCE, run)

    assert report["autopilot"] == {
        "active": False,
        "limit": LIMIT,
        "started_utc": "2026-12-10T20:00:00Z",
        "ended_utc": "2026-12-11T02:00:00Z",
        "end_reason": "the time limit was reached",
        "summary": f"Autopilot ran until the time limit was reached ({LIMIT}).",
    }


def test_active_run_summary(tmp_path):
    run = {
        "active": True,
        "kind": "hours",
        "limit": LIMIT,
        "started_utc": "2026-12-10T20:00:00Z",
        "ended_utc": None,
        "end_reason": None,
    }

    report = mr.build(tmp_path, SINCE, run)

    assert report["autopilot"] == {
        "active": True,
        "limit": LIMIT,
        "started_utc": "2026-12-10T20:00:00Z",
        "ended_utc": None,
        "end_reason": None,
        "summary": f"Autopilot is still running until {LIMIT}.",
    }


def test_missing_times_and_reason_never_raise(tmp_path):
    run = {"active": False, "kind": None, "limit": None,
           "started_utc": None, "ended_utc": None, "end_reason": None}

    report = mr.build(tmp_path, SINCE, run)

    section = report["autopilot"]
    assert section["active"] is False
    assert section["limit"] == ""
    assert section["started_utc"] is None
    assert section["ended_utc"] is None
    assert section["end_reason"] is None
    assert section["summary"] == "Autopilot ended (reason and run limit not recorded)."


def test_ended_reason_without_limit_and_active_without_limit(tmp_path):
    ended = mr.build(tmp_path, SINCE, {"active": False, "limit": None, "end_reason": "the goal is done"})
    active = mr.build(tmp_path, SINCE, {"active": True, "limit": ""})

    assert ended["autopilot"]["summary"] == "Autopilot ran until the goal is done (run limit not recorded)."
    assert active["autopilot"]["summary"] == "Autopilot is still running (run limit not recorded)."


def test_non_dict_run_is_treated_as_no_run(tmp_path):
    report = mr.build(tmp_path, SINCE, "not a run")

    assert report["autopilot"] is None
