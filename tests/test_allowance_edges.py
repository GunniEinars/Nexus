"""QACP1: edge cases for the principal activation allowance (allowance.effective / allowance.report, D106).

These complement tests/test_allowance.py: the temporary limit only applies on its own local date; malformed
temporary limits are ignored in favour of the permanent default; a missing default falls back to
allowance.DEFAULT_DAILY; an empty state folder reports no consumption and empty history; and the report counts
only activations whose time starts with the effective date.

Every call passes `now_local=` explicitly so nothing depends on the wall clock.
"""
import json
from datetime import datetime

import allowance

NOW = datetime(2026, 12, 7, 9, 30)


def test_temporary_limit_for_another_date_is_ignored_and_default_applies():
    cfg = {"architect_max_activations_per_day": 40,
           "principal_allowance_today": {"date": "2026-12-06", "limit": 100}}

    result = allowance.effective(cfg, now_local=NOW)

    assert result == {"date": "2026-12-07", "limit": 40, "default": 40,
                      "temporary": False, "reason": ""}


def test_temporary_limit_with_bool_or_string_is_ignored():
    for bad in (True, False, "100", "20"):
        cfg = {"architect_max_activations_per_day": 40,
               "principal_allowance_today": {"date": "2026-12-07", "limit": bad}}
        result = allowance.effective(cfg, now_local=NOW)
        assert result["temporary"] is False, bad
        assert result["limit"] == 40, bad
    # Sanity: a well-formed integer on the right date is still accepted.
    ok = allowance.effective({"architect_max_activations_per_day": 40,
                              "principal_allowance_today": {"date": "2026-12-07", "limit": 100}},
                             now_local=NOW)
    assert ok["temporary"] is True and ok["limit"] == 100


def test_missing_default_falls_back_to_default_daily():
    result = allowance.effective({}, now_local=NOW)

    assert result["limit"] == allowance.DEFAULT_DAILY
    assert result["default"] == allowance.DEFAULT_DAILY
    assert result["temporary"] is False


def test_report_on_empty_state_folder_reports_zero_consumed_full_remaining_empty_history(tmp_path):
    state = tmp_path / "state"
    state.mkdir()                       # an empty state folder: no activations file, no events
    cfg = {"architect_max_activations_per_day": 40}

    result = allowance.report(state, cfg, now_local=NOW)

    assert result["consumed"] == 0
    assert result["remaining"] == 40
    assert result["history"] == []
    assert result["allowance"]["date"] == "2026-12-07"


def test_report_counts_only_activations_on_the_effective_date(tmp_path):
    state = tmp_path / "state"
    (state / "events").mkdir(parents=True)
    (state / "architect-activations.json").write_text(json.dumps([
        {"time": "2026-12-06T10:00:00", "events": []},
        {"time": "2026-12-07T00:00:00", "events": []},
        {"time": "2026-12-07T08:15:00", "events": []},
        {"time": "2026-12-07T23:59:59", "events": []},
        {"time": "2026-12-08T00:00:00", "events": []},
    ]))

    result = allowance.report(state, {"architect_max_activations_per_day": 40}, now_local=NOW)

    assert result["allowance"]["date"] == "2026-12-07"
    assert result["consumed"] == 3
    assert result["remaining"] == 37
    assert len(result["history"]) == 5       # history still lists every retained activation
