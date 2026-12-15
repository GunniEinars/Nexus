"""ES1 (APP_VISION_GAP §11 "Expiring settings"): runtime settings may carry an expiry and an optional revert_to;
validation, split_expiring and due_reverts handle the expiring envelope while plain settings behave as before (D26)."""
from datetime import datetime, timedelta, timezone

import runtime_settings as rs

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
FUTURE = (NOW + timedelta(hours=1)).isoformat()
FUTURE_Z = (NOW + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
PAST = (NOW - timedelta(seconds=1)).isoformat()


def test_plain_settings_validate_exactly_as_before():
    assert rs.validate({"max_auto_retries": 5, "goal_continuation": True,
                        "retry_backoff_seconds": [60, 300], "stall_cpu_seconds": 1.5,
                        "network_probe_hosts": {"openrouter": "example.com:443"}}) == []
    assert rs.validate({"max_auto_retries": 11}) == ["max_auto_retries must be a whole number from 0 to 10"]
    assert rs.validate({"max_auto_retries": True}) == ["max_auto_retries must be a whole number from 0 to 10"]
    assert rs.validate({"auto_architect": "yes"}) == ["auto_architect must be true or false"]
    assert rs.validate({"retry_backoff_seconds": []}) == [
        "retry_backoff_seconds must be 1..10 whole numbers from 10 to 86400"]
    assert rs.validate({"network_probe_hosts": {"x": "not a host"}}) == [
        "network_probe_hosts must map provider names to host:port"]
    assert rs.validate({"security_profile": "mode0"}) == [
        "'security_profile' is not an owner-adjustable runtime setting"]
    assert rs.validate({}) == ["settings must be a non-empty object of setting -> value"]
    assert rs.validate([]) == ["settings must be a non-empty object of setting -> value"]


def test_default_validate_still_refuses_expiring_envelopes_as_wrong_typed_values():
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": FUTURE}}, now=NOW) == [
        "max_auto_retries must be a whole number from 0 to 10"]
    assert rs.validate({"auto_architect": {"value": True, "expires_utc": FUTURE}}) == [
        "auto_architect must be true or false"]
    assert rs.validate({"retry_backoff_seconds": {"value": [60], "expires_utc": FUTURE}}) == [
        "retry_backoff_seconds must be 1..10 whole numbers from 10 to 86400"]
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": FUTURE}}, allow_expiring=False) == [
        "max_auto_retries must be a whole number from 0 to 10"]


def test_expiring_form_is_valid():
    settings = {
        "max_auto_retries": {"value": 5, "expires_utc": FUTURE},
        "goal_continuation": {"value": True, "expires_utc": FUTURE, "revert_to": False},
        "network_probe_hosts": {"value": {"openrouter": "example.com:443"}, "expires_utc": FUTURE,
                                "revert_to": {"openrouter": "other.example:443"}},
    }
    assert rs.validate(settings, now=NOW, allow_expiring=True) == []
    assert rs.validate({"max_auto_retries": {"value": 1, "expires_utc": FUTURE_Z}}, now=NOW,
                       allow_expiring=True) == []


def test_expiring_form_bad_inner_value_or_revert_to_is_refused():
    assert rs.validate({"max_auto_retries": {"value": 11, "expires_utc": FUTURE}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries must be a whole number from 0 to 10"]
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": FUTURE, "revert_to": 99}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries must be a whole number from 0 to 10"]
    assert rs.validate({"auto_architect": {"value": True, "expires_utc": FUTURE, "revert_to": "no"}}, now=NOW,
                       allow_expiring=True) == ["auto_architect must be true or false"]


def test_expiring_form_past_or_malformed_expires_utc_is_refused():
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": PAST}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries: expires_utc must be in the future"]
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": NOW.isoformat()}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries: expires_utc must be in the future"]
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": "not-a-date"}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries: expires_utc must be an aware UTC ISO-8601 datetime"]
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": 12345}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries: expires_utc must be an aware UTC ISO-8601 datetime"]


def test_naive_expires_utc_is_refused():
    naive = (NOW + timedelta(hours=1)).replace(tzinfo=None).isoformat()
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": naive}}, now=NOW,
                       allow_expiring=True) == ["max_auto_retries: expires_utc must be an aware UTC ISO-8601 datetime"]
    assert rs.validate({"max_auto_retries": {"value": 5, "expires_utc": naive}}, allow_expiring=True) == [
        "max_auto_retries: expires_utc must be an aware UTC ISO-8601 datetime"]


def test_split_expiring_separates_envelopes_and_passes_plain_values_through():
    values = {
        "max_auto_retries": 4,
        "goal_continuation": {"value": True, "expires_utc": FUTURE, "revert_to": False},
        "stall_seconds": {"value": 900, "expires_utc": FUTURE},
        "network_probe_hosts": {"openrouter": "example.com:443"},
    }
    plain, expiring = rs.split_expiring(values)
    assert plain == {"max_auto_retries": 4, "goal_continuation": True, "stall_seconds": 900,
                     "network_probe_hosts": {"openrouter": "example.com:443"}}
    assert expiring == {"goal_continuation": {"expires_utc": FUTURE, "revert_to": False},
                        "stall_seconds": {"expires_utc": FUTURE, "revert_to": None}}
    assert rs.split_expiring({}) == ({}, {})


def test_due_reverts_before_and_after_expiry_with_and_without_revert_to():
    expiring = {
        "goal_continuation": {"expires_utc": FUTURE, "revert_to": False},
        "stall_seconds": {"expires_utc": FUTURE, "revert_to": None},
        "max_auto_retries": {"expires_utc": PAST, "revert_to": 2},
        "fast_fail_seconds": {"expires_utc": PAST, "revert_to": None},
    }
    before = NOW - timedelta(hours=2)
    assert rs.due_reverts(expiring, before) == {}
    assert rs.due_reverts(expiring, NOW) == {"max_auto_retries": 2, "fast_fail_seconds": None}
    after = NOW + timedelta(hours=2)
    assert rs.due_reverts(expiring, after) == {
        "goal_continuation": False, "stall_seconds": None,
        "max_auto_retries": 2, "fast_fail_seconds": None}
    assert rs.due_reverts({}, NOW) == {}


def test_split_then_validate_and_expiry_roundtrip():
    values = {"stall_seconds": {"value": 600, "expires_utc": FUTURE, "revert_to": 300}}
    plain, expiring = rs.split_expiring(values)
    assert rs.validate(plain, now=NOW) == []
    assert rs.validate(values, now=NOW, allow_expiring=True) == []
    assert rs.due_reverts(expiring, NOW) == {}
    assert rs.due_reverts(expiring, NOW + timedelta(hours=2)) == {"stall_seconds": 300}
