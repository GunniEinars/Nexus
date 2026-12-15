"""WS1: the "While I'm working" profile builds temporary expiring-settings payloads for the owner command."""
from datetime import datetime, timedelta, timezone

import pytest
import runtime_settings as rs
import work_profile


def _future(hours=2):
    return datetime.now(timezone.utc) + timedelta(hours=hours)


def test_working_payload_shape_and_values():
    until = _future()
    payload = work_profile.profile_settings("working", until, {})
    assert set(payload) == {"principal_weekly_reserve", "max_workers"} and payload["max_workers"]["value"] == 1  # D190
    entry = payload["principal_weekly_reserve"]
    assert set(entry) == {"value", "expires_utc"}
    assert entry["value"] == 0.70
    assert rs._parse_utc(entry["expires_utc"]) == until


def test_revert_to_taken_from_current_and_omitted_when_absent():
    until = _future()
    payload = work_profile.profile_settings("working", until, {"principal_weekly_reserve": 0.9, "other": 1})
    assert payload["principal_weekly_reserve"]["revert_to"] == 0.9
    payload = work_profile.profile_settings("working", until, {"other": 1})
    assert "revert_to" not in payload["principal_weekly_reserve"]


def test_away_gives_an_empty_payload():
    assert work_profile.profile_settings("away", _future(), {"principal_weekly_reserve": 0.9}) == {}


@pytest.mark.parametrize("name", ["sleeping", "", "Working"])
def test_bad_name_refused(name):
    with pytest.raises(ValueError):
        work_profile.profile_settings(name, _future(), {})
    with pytest.raises(ValueError):
        work_profile.describe(name)


def test_naive_or_past_until_refused():
    naive = datetime.now() + timedelta(hours=1)
    with pytest.raises(ValueError):
        work_profile.profile_settings("working", naive, {})
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(ValueError):
        work_profile.profile_settings("working", past, {})
    with pytest.raises(ValueError):
        work_profile.profile_settings("working", datetime.now(timezone.utc), {})


def test_non_utc_aware_until_accepted_and_normalised():
    tz = timezone(timedelta(hours=2))
    until = (datetime.now(timezone.utc) + timedelta(hours=1)).astimezone(tz)
    payload = work_profile.profile_settings("working", until, {})
    assert rs._parse_utc(payload["principal_weekly_reserve"]["expires_utc"]) == until.astimezone(timezone.utc)


def test_every_payload_validates():
    until = _future()
    for name in work_profile.PROFILES:
        for current in ({}, {"principal_weekly_reserve": 0.9}):
            payload = work_profile.profile_settings(name, until, current)
            if not payload:
                assert name == "away"
                continue
            assert rs.validate(payload, allow_expiring=True) == []
    # the plain form produced by split_expiring also validates
    plain, _ = rs.split_expiring(work_profile.profile_settings("working", until, {"principal_weekly_reserve": 0.9}))
    assert rs.validate(plain) == []
    # away's empty payload is the documented "back to normal", not an executable settings command
    assert rs.validate({}, allow_expiring=True) != []


def test_describe_text():
    working = work_profile.describe("working")
    assert working == ("While you work: the principal stops at 70% of the weekly allowance. "
                       "At most 1 worker runs at a time.")
    away = work_profile.describe("away")
    assert isinstance(away, str) and "\n" not in away and "normal" in away.lower()


def test_describe_matches_what_the_profile_actually_sets(monkeypatch):
    working = work_profile.describe("working")
    if "max_workers" not in work_profile.PROFILES["working"]:
        assert "1 worker" not in working
        assert "not limited" in working
    reserve = work_profile.PROFILES["working"]["principal_weekly_reserve"]
    assert f"{reserve * 100:g}%" in working
    monkeypatch.setitem(work_profile.PROFILES["working"], "principal_weekly_reserve", 0.85)
    assert "85%" in work_profile.describe("working")
    assert "70%" not in work_profile.describe("working")
