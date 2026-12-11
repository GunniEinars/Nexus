"""N12 (FINISH_PLAN CP15): per-goal budgets that bind - activations, worker hours, DeepSeek spend and a deadline.

The module is pure: it reads only the caller's goal, usage and current time. Every limit, combinations of limits,
the normal path and malformed input are covered here (D26).
"""
import budget


def goal(**limits):
    return {"id": "g1", "budget": limits}


def test_missing_or_empty_budget_is_ok():
    assert budget.check({"id": "g1"}, {"principal_activations": 99}, "2026-12-11T00:00:00Z") == {
        "ok": True, "exceeded": [], "reason": ""}
    assert budget.check({"id": "g1", "budget": None}, {}, "2026-12-11T00:00:00Z")["ok"] is True
    assert budget.check({"id": "g1", "budget": {}}, {"deepseek_cost": 500}, "2026-12-11T00:00:00Z")["ok"] is True


def test_every_limit_under_its_budget_is_ok():
    result = budget.check(
        goal(principal_activations=3, worker_hours=2, deepseek_usd=2.0, until_utc="2026-12-12T00:00:00Z"),
        {"principal_activations": 2, "worker_seconds": 7199, "deepseek_cost": 1.99},
        "2026-12-11T23:59:59Z")
    assert result == {"ok": True, "exceeded": [], "reason": ""}


def test_principal_activations_limit_is_reached_at_the_limit():
    result = budget.check(goal(principal_activations=3), {"principal_activations": 3}, "2026-12-11T00:00:00Z")
    assert result["ok"] is False
    assert result["exceeded"] == ["principal_activations"]
    assert result["reason"] == "Principal activations for this goal reached its budget of 3"
    assert budget.check(goal(principal_activations=3), {"principal_activations": 2},
                        "2026-12-11T00:00:00Z")["ok"] is True


def test_worker_hours_limit_uses_worker_seconds():
    result = budget.check(goal(worker_hours=2), {"worker_seconds": 7200}, "2026-12-11T00:00:00Z")
    assert result["ok"] is False
    assert result["exceeded"] == ["worker_hours"]
    assert result["reason"] == "Worker time for this goal reached its budget of 2 hours"
    assert budget.check(goal(worker_hours=1.5), {"worker_seconds": 5399}, "2026-12-11T00:00:00Z")["ok"] is True
    one = budget.check(goal(worker_hours=1), {"worker_seconds": 3600}, "2026-12-11T00:00:00Z")
    assert one["reason"] == "Worker time for this goal reached its budget of 1 hour"


def test_deepseek_spend_limit_and_its_plain_reason():
    result = budget.check(goal(deepseek_usd=2.0), {"deepseek_cost": 2.0}, "2026-12-11T00:00:00Z")
    assert result["ok"] is False
    assert result["exceeded"] == ["deepseek_usd"]
    assert result["reason"] == "DeepSeek spend for this goal reached $2.00"
    assert budget.check(goal(deepseek_usd=2.0), {"deepseek_cost": 1.999}, "2026-12-11T00:00:00Z")["ok"] is True


def test_deadline_is_reached_at_until_utc_and_offsets_are_understood():
    at_deadline = budget.check(goal(until_utc="2026-12-12T00:00:00Z"), {}, "2026-12-12T00:00:00Z")
    assert at_deadline["ok"] is False
    assert at_deadline["exceeded"] == ["until_utc"]
    assert at_deadline["reason"] == "This goal's deadline of 2026-12-12T00:00:00Z has passed"
    assert budget.check(goal(until_utc="2026-12-12T00:00:00Z"), {}, "2026-12-11T23:59:59Z")["ok"] is True
    assert budget.check(goal(until_utc="2026-12-12T00:00:00Z"), {}, "2026-12-12T01:00:00+01:00")["ok"] is False


def test_combinations_report_all_limits_but_explain_the_first():
    result = budget.check(
        goal(principal_activations=1, worker_hours=1, deepseek_usd=2.0, until_utc="2026-12-12T00:00:00Z"),
        {"principal_activations": 1, "worker_seconds": 3600, "deepseek_cost": 2.0},
        "2026-12-12T00:00:00Z")
    assert result["ok"] is False
    assert result["exceeded"] == ["principal_activations", "worker_hours", "deepseek_usd", "until_utc"]
    assert result["reason"] == "Principal activations for this goal reached its budget of 1"

    spend_and_deadline = budget.check(
        goal(principal_activations=5, deepseek_usd=2.0, until_utc="2026-12-12T00:00:00Z"),
        {"principal_activations": 0, "deepseek_cost": 2.5},
        "2026-12-12T00:00:00Z")
    assert spend_and_deadline["exceeded"] == ["deepseek_usd", "until_utc"]
    assert spend_and_deadline["reason"] == "DeepSeek spend for this goal reached $2.00"


def test_a_non_record_goal_is_refused():
    result = budget.check(None, {}, "2026-12-11T00:00:00Z")
    assert result["ok"] is False and result["exceeded"] == []
    assert "malformed" in result["reason"]


def test_a_budget_that_is_not_a_record_is_refused():
    for bad in ("2 hours", [], 2):
        result = budget.check({"budget": bad}, {}, "2026-12-11T00:00:00Z")
        assert result["ok"] is False and result["exceeded"] == []
        assert "budget" in result["reason"].lower()


def test_malformed_limits_are_refused_instead_of_ignored():
    for limits in ({"principal_activations": "3"}, {"principal_activations": True},
                   {"principal_activations": -1}, {"worker_hours": float("nan")},
                   {"worker_hours": float("inf")}, {"deepseek_usd": -0.01}, {"until_utc": "tomorrow"}):
        result = budget.check(goal(**limits), {}, "2026-12-11T00:00:00Z")
        assert result["ok"] is False, limits
        assert result["exceeded"] == [], limits
        assert "malformed" in result["reason"].lower(), limits


def test_zero_limits_are_valid_and_bind_at_once():
    result = budget.check(goal(deepseek_usd=0), {}, "2026-12-11T00:00:00Z")
    assert result["ok"] is False and result["reason"] == "DeepSeek spend for this goal reached $0.00"


def test_malformed_usage_for_a_configured_limit_is_refused():
    for usage in ({"principal_activations": "three"}, {"principal_activations": True},
                  {"principal_activations": -1}):
        result = budget.check(goal(principal_activations=5), usage, "2026-12-11T00:00:00Z")
        assert result["ok"] is False and result["exceeded"] == []
        assert "usage" in result["reason"].lower()
    assert budget.check({"budget": {"worker_hours": 1}}, "bad", "2026-12-11T00:00:00Z")["ok"] is False


def test_malformed_usage_is_ignored_when_its_limit_is_not_configured():
    result = budget.check(goal(principal_activations=5), {"deepseek_cost": "unknown"},
                          "2026-12-11T00:00:00Z")
    assert result["ok"] is True


def test_a_missing_usage_counter_counts_as_zero():
    assert budget.check(goal(principal_activations=1), {}, "2026-12-11T00:00:00Z")["ok"] is True
    assert budget.check(goal(principal_activations=1), None, "2026-12-11T00:00:00Z")["ok"] is True


def test_a_bad_current_time_matters_only_when_a_deadline_is_configured():
    assert budget.check(goal(deepseek_usd=1), {"deepseek_cost": 0}, "not a time")["ok"] is True
    result = budget.check(goal(until_utc="2026-12-12T00:00:00Z"), {}, "not a time")
    assert result["ok"] is False and result["exceeded"] == []
    assert "current time" in result["reason"].lower()


def test_every_result_has_the_documented_shape():
    for result in (budget.check({"id": "g1"}, {}, "2026-12-11T00:00:00Z"),
                   budget.check(goal(deepseek_usd=1), {"deepseek_cost": 1}, "2026-12-11T00:00:00Z"),
                   budget.check(goal(deepseek_usd=-1), {}, "2026-12-11T00:00:00Z")):
        assert set(result) == {"ok", "exceeded", "reason"}
        assert isinstance(result["ok"], bool) and isinstance(result["exceeded"], list)
        assert isinstance(result["reason"], str)
