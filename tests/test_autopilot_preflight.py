import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from command_center import autopilot_preflight  # noqa: E402


def good_facts():
    return {
        "principal": {"paused": False, "limit_parked_until": None, "activations_left_today": 10},
        "keys": {"deepseek": True, "openai": True},
        "providers": ["deepseek", "openai"],
        "toolchain": {"python": True, "git": True, "node": False, "cargo": False},
        "needs": ["python", "git"],
        "preconditions": {"ok": True, "missing": []},
        "budget": {"deepseek_usd_left": 5.0, "deepseek_usd_cap": 10.0},
        "run_until": {"kind": "back", "hours": None},
    }


def by_key(result):
    return {item["key"]: item for item in result["items"]}


def test_all_good_is_ok_with_six_ok_items_in_fixed_order():
    result = autopilot_preflight.check(good_facts())
    assert result["ok"] is True
    assert [item["key"] for item in result["items"]] == [
        "principal_wakes",
        "keys_present",
        "toolchain",
        "preconditions",
        "budget",
        "run_until",
    ]
    assert [item["state"] for item in result["items"]] == ["ok"] * 6
    for item in result["items"]:
        assert set(item) == {"key", "label", "state", "detail"}
        assert item["label"].strip()
        assert item["detail"].strip()


def test_order_is_fixed_when_facts_are_missing():
    result = autopilot_preflight.check({})
    assert [item["key"] for item in result["items"]] == [
        "principal_wakes",
        "keys_present",
        "toolchain",
        "preconditions",
        "budget",
        "run_until",
    ]


@pytest.mark.parametrize(
    "principal,state,detail_part",
    [
        ({"paused": True, "limit_parked_until": None, "activations_left_today": 5}, "fail", "paused"),
        ({"paused": False, "limit_parked_until": "2026-12-16 09:00", "activations_left_today": 5}, "fail", "2026-12-16 09:00"),
        ({"paused": False, "limit_parked_until": None, "activations_left_today": 0}, "warn", "0"),
        ({"paused": False, "limit_parked_until": None, "activations_left_today": 1}, "warn", "1"),
        ({"paused": False, "limit_parked_until": None, "activations_left_today": 2}, "warn", "2"),
        ({"paused": False, "limit_parked_until": None, "activations_left_today": 3}, "ok", "3"),
        (None, "warn", "not reported"),
        ({"paused": False, "limit_parked_until": None}, "warn", "not reported"),
        ("garbage", "warn", "not reported"),
    ],
)
def test_principal_wakes(principal, state, detail_part):
    facts = good_facts()
    facts["principal"] = principal
    result = autopilot_preflight.check(facts)
    item = by_key(result)["principal_wakes"]
    assert item["state"] == state
    assert detail_part in item["detail"]
    assert result["ok"] is (state != "fail")


def test_keys_present_fails_naming_each_missing_provider():
    facts = good_facts()
    facts["providers"] = ["deepseek", "openai", "anthropic"]
    facts["keys"] = {"deepseek": True, "openai": False, "anthropic": False}
    result = autopilot_preflight.check(facts)
    item = by_key(result)["keys_present"]
    assert item["state"] == "fail"
    assert "openai" in item["detail"]
    assert "anthropic" in item["detail"]
    assert "deepseek" not in item["detail"]
    assert result["ok"] is False


def test_keys_present_warns_when_missing_or_malformed():
    for keys, providers in [(None, ["deepseek"]), ({}, None), ("bad", ["deepseek"]), ({}, [123])]:
        facts = good_facts()
        facts["keys"] = keys
        facts["providers"] = providers
        item = by_key(autopilot_preflight.check(facts))["keys_present"]
        assert item["state"] == "warn"
        assert item["detail"] == "not reported"


def test_key_values_never_appear_in_output():
    facts = good_facts()
    secret = "sk-live-supersecret-1234567890"
    facts["keys"] = {"deepseek": secret, "openai": True}
    facts["providers"] = ["deepseek", "openai"]
    result = autopilot_preflight.check(facts)
    rendered = json.dumps(result)
    assert secret not in rendered
    assert "sk-" not in rendered
    assert "supersecret" not in rendered
    # The truthy-but-not-boolean value is not proof of a configured key.
    assert by_key(result)["keys_present"]["state"] == "fail"


def test_keys_present_ok_never_contains_key_names_values_or_booleans():
    result = autopilot_preflight.check(good_facts())
    rendered = json.dumps(result)
    assert "secret" not in rendered.lower()
    assert "token" not in rendered.lower()


@pytest.mark.parametrize(
    "toolchain,needs,state,detail_part",
    [
        ({"python": True, "git": True, "node": True, "cargo": True}, ["python", "node"], "ok", "available"),
        ({"python": True, "git": False}, ["python"], "ok", "available"),
        ({"python": True, "git": False}, ["python", "git"], "fail", "git"),
        ({"python": True, "node": False, "cargo": False}, ["python", "node", "cargo"], "fail", "node"),
        (None, ["python"], "warn", "not reported"),
        ({"python": True}, None, "warn", "not reported"),
        ({"python": True}, "python", "warn", "not reported"),
    ],
)
def test_toolchain(toolchain, needs, state, detail_part):
    facts = good_facts()
    facts["toolchain"] = toolchain
    facts["needs"] = needs
    item = by_key(autopilot_preflight.check(facts))["toolchain"]
    assert item["state"] == state
    assert detail_part in item["detail"]


def test_toolchain_lists_every_missing_needed_tool_and_ignores_unneeded():
    facts = good_facts()
    facts["toolchain"] = {"python": True, "git": False, "node": False, "cargo": False}
    facts["needs"] = ["python", "git", "node"]
    item = by_key(autopilot_preflight.check(facts))["toolchain"]
    assert item["state"] == "fail"
    assert "git" in item["detail"] and "node" in item["detail"]
    assert "cargo" not in item["detail"]
    assert "python" not in item["detail"]


def test_preconditions_ok_and_warn_and_fail():
    facts = good_facts()
    facts["preconditions"] = {"ok": True, "missing": [{"requires": "x", "reason": "ignored when ok"}]}
    assert by_key(autopilot_preflight.check(facts))["preconditions"]["state"] == "ok"

    facts["preconditions"] = {"ok": False, "missing": [{"requires": "README.md", "reason": "the path 'README.md' does not exist under root 'repo'"}]}
    item = by_key(autopilot_preflight.check(facts))["preconditions"]
    assert item["state"] == "fail"
    assert "README.md" in item["detail"]

    for bad in [None, "bad", {}, {"ok": "yes", "missing": []}]:
        facts["preconditions"] = bad
        item = by_key(autopilot_preflight.check(facts))["preconditions"]
        assert item["state"] == "warn"
        assert item["detail"] == "not reported"


def test_preconditions_lists_at_most_five_missing_items():
    missing = [{"requires": f"file{i}.txt", "reason": f"missing file{i}.txt"} for i in range(8)]
    facts = good_facts()
    facts["preconditions"] = {"ok": False, "missing": missing}
    item = by_key(autopilot_preflight.check(facts))["preconditions"]
    assert item["state"] == "fail"
    for i in range(5):
        assert f"missing file{i}.txt" in item["detail"]
    for i in range(5, 8):
        assert f"missing file{i}.txt" not in item["detail"]
    assert "3 more" in item["detail"]


@pytest.mark.parametrize(
    "budget,state,detail_part",
    [
        ({"deepseek_usd_left": 10.0, "deepseek_usd_cap": 10.0}, "ok", "$10.00"),
        ({"deepseek_usd_left": 1.0, "deepseek_usd_cap": 10.0}, "ok", "$1.00"),
        ({"deepseek_usd_left": 0.99, "deepseek_usd_cap": 10.0}, "warn", "low"),
        ({"deepseek_usd_left": 0.0, "deepseek_usd_cap": 10.0}, "fail", "No spending budget"),
        ({"deepseek_usd_left": -2.0, "deepseek_usd_cap": 10.0}, "fail", "No spending budget"),
        ({"deepseek_usd_left": 5.0, "deepseek_usd_cap": None}, "ok", "$5.00"),
        ({"deepseek_usd_left": None, "deepseek_usd_cap": 10.0}, "warn", "not reported"),
        (None, "warn", "not reported"),
        ({"deepseek_usd_left": "lots", "deepseek_usd_cap": 10.0}, "warn", "not reported"),
    ],
)
def test_budget(budget, state, detail_part):
    facts = good_facts()
    facts["budget"] = budget
    item = by_key(autopilot_preflight.check(facts))["budget"]
    assert item["state"] == state
    assert detail_part in item["detail"]


@pytest.mark.parametrize(
    "kind,hours,state",
    [
        ("back", None, "ok"),
        ("budget", None, "ok"),
        ("done", None, "ok"),
        ("hours", 2.0, "ok"),
        ("hours", 0.25, "ok"),
        ("hours", None, "fail"),
        ("hours", 0, "fail"),
        ("hours", -1, "fail"),
        ("hours", "two", "fail"),
        ("forever", None, "fail"),
        (None, None, "fail"),
        (123, None, "fail"),
    ],
)
def test_run_until(kind, hours, state):
    facts = good_facts()
    facts["run_until"] = {"kind": kind, "hours": hours}
    item = by_key(autopilot_preflight.check(facts))["run_until"]
    assert item["state"] == state
    assert item["detail"]


@pytest.mark.parametrize("run_until", [None, "back", [], 7])
def test_malformed_run_until_fails(run_until):
    facts = good_facts()
    facts["run_until"] = run_until
    item = by_key(autopilot_preflight.check(facts))["run_until"]
    assert item["state"] == "fail"


def test_run_until_back_detail_is_exact_owner_wording():
    facts = good_facts()
    facts["run_until"] = {"kind": "back", "hours": None}
    item = by_key(autopilot_preflight.check(facts))["run_until"]
    assert item["state"] == "ok"
    assert item["detail"] == "Run until you are back."


def test_warnings_are_allowed_and_ok_is_false_only_on_fail():
    facts = good_facts()
    facts["principal"] = {"paused": False, "limit_parked_until": None, "activations_left_today": 1}
    facts["budget"] = {"deepseek_usd_left": 0.5, "deepseek_usd_cap": 100.0}
    result = autopilot_preflight.check(facts)
    states = [item["state"] for item in result["items"]]
    assert "warn" in states and "fail" not in states
    assert result["ok"] is True

    facts["run_until"] = {"kind": "bogus", "hours": None}
    result = autopilot_preflight.check(facts)
    assert result["ok"] is False


@pytest.mark.parametrize(
    "facts",
    [
        {},
        None,
        "text",
        {"principal": 5, "keys": [], "providers": {}, "toolchain": [], "needs": 3, "preconditions": 7, "budget": [], "run_until": 9},
        {"principal": {"paused": "yes", "limit_parked_until": 12, "activations_left_today": True}},
        {"keys": {"deepseek": 1}, "providers": ["deepseek", None]},
        {"toolchain": {"python": "yes"}, "needs": ["python", 1]},
        {"preconditions": {"ok": False, "missing": ["plain", None, {"requires": {"x": 1}}, {"reason": ""}]}},
        {"budget": {"deepseek_usd_left": True, "deepseek_usd_cap": "ten"}},
        {"run_until": {"kind": "hours", "hours": True}},
    ],
)
def test_malformed_input_never_raises(facts):
    result = autopilot_preflight.check(facts)
    assert isinstance(result["ok"], bool)
    assert [item["key"] for item in result["items"]] == [
        "principal_wakes",
        "keys_present",
        "toolchain",
        "preconditions",
        "budget",
        "run_until",
    ]
    for item in result["items"]:
        assert item["state"] in ("ok", "warn", "fail")
        assert isinstance(item["detail"], str) and item["detail"]
        assert isinstance(item["label"], str) and item["label"]


def test_no_internal_ids_or_decision_numbers_in_owner_text():
    result = autopilot_preflight.check({})
    rendered = json.dumps(result).lower()
    for forbidden in ("d26", "d8", "d1 ", "deepseek_usd", "principal_wakes", "keys_present"):
        assert forbidden not in rendered.lower().replace('"key": "principal_wakes"', "").replace('"key": "keys_present"', "")
