"""BG1 (plan 7.2 "Budget spent"; D188): when an active "budget" Autopilot run has spent its budget.

The module is pure: it reads only the caller's run record, spent counters and limits. Every branch, the
limit-at-equality rule, reason order, fail-closed input and the non-budget legitimate path are covered here (D26).
"""
import math

import autopilot_budget


def run(**fields):
    record = {"active": True, "kind": "budget"}
    record.update(fields)
    return record


def spent(deepseek_usd=0.0, principal_activations=0):
    return {"deepseek_usd": deepseek_usd, "principal_activations": principal_activations}


def limits(deepseek_usd=None, principal_activations=None):
    return {"deepseek_usd": deepseek_usd, "principal_activations": principal_activations}


def test_under_both_limits_continues():
    result = autopilot_budget.should_end(
        run(), spent(deepseek_usd=1.99, principal_activations=19), limits(deepseek_usd=2.0, principal_activations=20))
    assert result == {"end": False, "reason": ""}


def test_deepseek_limit_is_reached_at_the_limit_and_reports_its_plain_reason():
    at_limit = autopilot_budget.should_end(run(), spent(deepseek_usd=5.0), limits(deepseek_usd=5.0))
    assert at_limit == {"end": True, "reason": "the DeepSeek budget of $5.00 is spent"}
    over = autopilot_budget.should_end(run(), spent(deepseek_usd=5.01), limits(deepseek_usd=5.0))
    assert over["end"] is True
    under = autopilot_budget.should_end(run(), spent(deepseek_usd=4.99), limits(deepseek_usd=5.0))
    assert under == {"end": False, "reason": ""}


def test_principal_activations_limit_is_reached_at_the_limit():
    at_limit = autopilot_budget.should_end(run(), spent(principal_activations=20), limits(principal_activations=20))
    assert at_limit == {"end": True, "reason": "the 20 principal activations are used"}
    over = autopilot_budget.should_end(run(), spent(principal_activations=21), limits(principal_activations=20))
    assert over["end"] is True
    under = autopilot_budget.should_end(run(), spent(principal_activations=19), limits(principal_activations=20))
    assert under == {"end": False, "reason": ""}
    one = autopilot_budget.should_end(run(), spent(principal_activations=1), limits(principal_activations=1))
    assert one == {"end": True, "reason": "the 1 principal activation is used"}


def test_each_limit_alone_binds():
    assert autopilot_budget.should_end(run(), spent(deepseek_usd=5.0, principal_activations=99),
                                       limits(deepseek_usd=5.0))["end"] is True
    assert autopilot_budget.should_end(run(), spent(deepseek_usd=99.0, principal_activations=20),
                                       limits(principal_activations=20))["end"] is True


def test_first_reached_limit_in_fixed_order_names_the_reason():
    both = autopilot_budget.should_end(
        run(), spent(deepseek_usd=5.0, principal_activations=20), limits(deepseek_usd=5.0, principal_activations=20))
    assert both == {"end": True, "reason": "the DeepSeek budget of $5.00 is spent"}
    only_principal = autopilot_budget.should_end(
        run(), spent(deepseek_usd=1.0, principal_activations=20), limits(deepseek_usd=5.0, principal_activations=20))
    assert only_principal == {"end": True, "reason": "the 20 principal activations are used"}


def test_zero_limits_are_valid_and_bind_at_once():
    assert autopilot_budget.should_end(run(), spent(deepseek_usd=0.0), limits(deepseek_usd=0)) == {
        "end": True, "reason": "the DeepSeek budget of $0.00 is spent"}
    assert autopilot_budget.should_end(run(), spent(principal_activations=0), limits(principal_activations=0)) == {
        "end": True, "reason": "the 0 principal activations are used"}


def test_a_budget_run_with_no_limit_set_does_not_end_and_says_so():
    expected = {"end": False, "reason": "no budget is set for this run"}
    assert autopilot_budget.should_end(run(), spent(), limits()) == expected
    assert autopilot_budget.should_end(run(), spent(deepseek_usd=999.0, principal_activations=999), {}) == expected
    assert autopilot_budget.should_end(run(), spent(deepseek_usd="bad"), limits()) == expected


def test_non_budget_runs_are_unaffected_even_when_inputs_are_malformed():
    expected = {"end": False, "reason": ""}
    for kind in ("back", "hours", "done", "unknown", None):
        record = {"active": True, "kind": kind}
        assert autopilot_budget.should_end(record, spent(deepseek_usd=999.0, principal_activations=999),
                                           limits(deepseek_usd=0, principal_activations=0)) == expected, kind
        assert autopilot_budget.should_end(record, {"deepseek_usd": "bad"}, {"deepseek_usd": "bad"}) == expected, kind


def test_an_inactive_or_malformed_run_never_ends():
    expected = {"end": False, "reason": ""}
    assert autopilot_budget.should_end({"active": False, "kind": "budget"},
                                       spent(deepseek_usd=999.0), limits(deepseek_usd=1.0)) == expected
    assert autopilot_budget.should_end({"kind": "budget"},
                                       spent(deepseek_usd=999.0), limits(deepseek_usd=1.0)) == expected
    for bad in (None, [], "budget", {"active": "yes", "kind": "budget"}, {"active": 1, "kind": "budget"}):
        assert autopilot_budget.should_end(bad, spent(deepseek_usd=999.0), limits(deepseek_usd=1.0)) == expected, bad


def test_malformed_limits_fail_closed():
    refused = {"end": True, "reason": "the run's budget could not be read"}
    bad_limits = [
        None, [], "budget", 5,
        {"deepseek_usd": True}, {"deepseek_usd": float("nan")}, {"deepseek_usd": float("inf")},
        {"deepseek_usd": -0.01}, {"deepseek_usd": "5"}, {"deepseek_usd": []},
        {"principal_activations": True}, {"principal_activations": float("nan")},
        {"principal_activations": -1}, {"principal_activations": "20"}, {"principal_activations": 2.5},
        {"principal_activations": 2.0}, {"principal_activations": float("inf")},
        {"deepseek_usd": 5.0, "principal_activations": -1},
    ]
    for bad in bad_limits:
        assert autopilot_budget.should_end(run(), spent(), bad) == refused, bad


def test_malformed_spent_for_a_configured_limit_fails_closed():
    refused = {"end": True, "reason": "the run's budget could not be read"}
    for value in (True, False, float("nan"), float("inf"), -0.01, -1, "0", []):
        assert autopilot_budget.should_end(run(), {"deepseek_usd": value}, limits(deepseek_usd=5.0)) == refused, value
        if not isinstance(value, float) and value not in (True, False):
            assert autopilot_budget.should_end(
                run(), {"principal_activations": value}, limits(principal_activations=20)) == refused, value
    for value in (True, float("nan"), float("inf"), -1, "20", 2.0, 2.5):
        assert autopilot_budget.should_end(
            run(), {"principal_activations": value}, limits(principal_activations=20)) == refused, value
    assert autopilot_budget.should_end(run(), {"deepseek_usd": None}, limits(deepseek_usd=5.0)) == refused
    assert autopilot_budget.should_end(run(), {"principal_activations": None},
                                       limits(principal_activations=20)) == refused
    for bad in (None, [], "spent", 5):
        assert autopilot_budget.should_end(run(), bad, limits(deepseek_usd=5.0)) == refused, bad


def test_malformed_spent_for_an_unconfigured_limit_is_ignored():
    result = autopilot_budget.should_end(
        run(), {"deepseek_usd": "unknown", "principal_activations": 1}, limits(principal_activations=20))
    assert result == {"end": False, "reason": ""}


def test_a_missing_spent_counter_for_a_configured_limit_fails_closed():
    refused = {"end": True, "reason": "the run's budget could not be read"}
    assert autopilot_budget.should_end(run(), {}, limits(deepseek_usd=1.0)) == refused
    assert autopilot_budget.should_end(run(), {}, limits(principal_activations=1)) == refused
    assert autopilot_budget.should_end(run(), {"deepseek_usd": 0.0}, limits(deepseek_usd=1.0,
                                                                            principal_activations=1)) == refused
    assert autopilot_budget.should_end(run(), {"principal_activations": 0},
                                       limits(deepseek_usd=1.0, principal_activations=1)) == refused


def test_a_missing_spent_counter_for_an_unconfigured_limit_is_ignored():
    under = autopilot_budget.should_end(run(), {"principal_activations": 0}, limits(principal_activations=1))
    assert under == {"end": False, "reason": ""}
    reached = autopilot_budget.should_end(run(), {"principal_activations": 1}, limits(principal_activations=1))
    assert reached == {"end": True, "reason": "the 1 principal activation is used"}
    under_spend = autopilot_budget.should_end(run(), {"deepseek_usd": 0.0}, limits(deepseek_usd=1.0))
    assert under_spend == {"end": False, "reason": ""}
    reached_spend = autopilot_budget.should_end(run(), {"deepseek_usd": 1.0}, limits(deepseek_usd=1.0))
    assert reached_spend == {"end": True, "reason": "the DeepSeek budget of $1.00 is spent"}


def test_every_result_has_the_documented_shape():
    cases = [
        autopilot_budget.should_end(run(), spent(), limits(deepseek_usd=1.0)),
        autopilot_budget.should_end(run(), spent(deepseek_usd=1.0), limits(deepseek_usd=1.0)),
        autopilot_budget.should_end(run(), spent(), limits()),
        autopilot_budget.should_end({"active": False, "kind": "budget"}, spent(), limits(deepseek_usd=1.0)),
        autopilot_budget.should_end(run(), spent(), {"deepseek_usd": math.nan}),
    ]
    for result in cases:
        assert set(result) == {"end", "reason"}
        assert isinstance(result["end"], bool) and isinstance(result["reason"], str)
