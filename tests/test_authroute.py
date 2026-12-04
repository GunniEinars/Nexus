"""Auth-route check (DECISIONS D14): Claude subscription route, Kilo provider prefix, credential names only."""
import json
from pathlib import Path

import pytest

import authroute as a

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "providers"
CLAUDE_FIXTURES = ["claude_2.1.336_run.jsonl", "claude_2.1.336_max_turns.jsonl"]


def first_line(name: str) -> dict:
    with (FIXTURES / name).open(encoding="utf-8") as fh:
        return json.loads(fh.readline())


@pytest.mark.parametrize("name", CLAUDE_FIXTURES)
def test_observe_claude_init_reads_fixture_init_line(name):
    init = a.observe_claude_init(first_line(name))
    assert init == {"claude_api_key_source": "none", "model": "claude-opus-5-5"}
    assert a.check({"claude": {"auth": "subscription"}}, init)["status"] == "ok"   # composes with check()


def test_observe_claude_init_ignores_non_init_lines():
    assert a.observe_claude_init({"type": "assistant", "message": {}}) == {}
    assert a.observe_claude_init({"type": "system", "subtype": "permission_denied"}) == {}
    assert a.observe_claude_init({"type": "result", "subtype": "success"}) == {}
    assert a.observe_claude_init({}) == {}


@pytest.mark.parametrize("model,expected", [
    (None, None),
    ("", None),
    ("   ", None),
    ("deepseek", None),
    ("deepseek/deepseek-flash", "deepseek"),
    ("kilo/x/y", "kilo"),
    ("openrouter/deepseek/x", "openrouter"),
    ("/leading", None),
    ("  deepseek/deepseek-flash  ", "deepseek"),
])
def test_kilo_provider(model, expected):
    assert a.kilo_provider(model) == expected


def test_credential_names_keeps_names_sorted_and_deduplicated():
    assert a.credential_names({"B": "two", "A": "one"}) == ["A", "B"]
    assert a.credential_names(["B", "A", "B"]) == ["A", "B"]
    assert a.credential_names("ANTHROPIC_API_KEY") == ["ANTHROPIC_API_KEY"]
    assert a.credential_names(None) == []


def test_subscription_with_no_key_source_is_ok():
    result = a.check({"claude": {"auth": "subscription"}}, {"claude_api_key_source": "none"})
    assert result["status"] == "ok"
    assert result["checked"] == {"claude": "ok", "kilo": "skipped"}
    assert result["reasons"] == []


def test_subscription_with_key_source_is_mismatch_naming_the_value():
    result = a.check({"claude": {"auth": "subscription"}}, {"claude_api_key_source": "ANTHROPIC_API_KEY"})
    assert result["status"] == "mismatch"
    assert result["checked"]["claude"] == "mismatch"
    assert "ANTHROPIC_API_KEY" in result["reasons"][0]


def test_subscription_without_observed_source_is_unknown():
    result = a.check({"claude": {"auth": "subscription"}}, {})
    assert result["status"] == "unknown"
    assert result["checked"]["claude"] == "unknown"
    assert result["reasons"]


def test_credential_name_in_environment_is_mismatch_and_names_the_variable():
    result = a.check({"claude": {"auth": "subscription"}},
                     {"claude_api_key_source": "none", "credential_env": ["ANTHROPIC_API_KEY"]})
    assert result["status"] == "mismatch"
    assert result["checked"]["claude"] == "mismatch"
    assert any("ANTHROPIC_API_KEY" in reason for reason in result["reasons"])


def test_kilo_provider_prefix_match_is_ok():
    result = a.check({"kilo": {"providers": ["deepseek"]}}, {"kilo_model": "deepseek/deepseek-flash"})
    assert result["status"] == "ok"
    assert result["checked"] == {"claude": "skipped", "kilo": "ok"}


@pytest.mark.parametrize("model", ["kilo/deepseek/deepseek-flash", "openrouter/deepseek/x"])
def test_kilo_other_provider_prefix_is_mismatch(model):
    result = a.check({"kilo": {"providers": ["deepseek"]}}, {"kilo_model": model})
    assert result["status"] == "mismatch"
    assert result["checked"]["kilo"] == "mismatch"
    assert result["reasons"]


def test_kilo_missing_model_is_unknown():
    result = a.check({"kilo": {"providers": ["deepseek"]}}, {})
    assert result["status"] == "unknown"
    assert result["checked"]["kilo"] == "unknown"


def test_mixed_ok_and_unknown_is_unknown():
    result = a.check({"claude": {"auth": "subscription"}, "kilo": {"providers": ["deepseek"]}},
                     {"claude_api_key_source": "none"})
    assert result["status"] == "unknown"
    assert result["checked"] == {"claude": "ok", "kilo": "unknown"}


def test_both_sides_skipped_is_unknown_with_reason():
    result = a.check({}, {"claude_api_key_source": "none", "kilo_model": "deepseek/deepseek-flash"})
    assert result["status"] == "unknown"
    assert result["checked"] == {"claude": "skipped", "kilo": "skipped"}
    assert result["reasons"]


def test_provider_match_is_case_insensitive():
    result = a.check({"kilo": {"providers": ["DeepSeek"]}}, {"kilo_model": "deepSeek/deepseek-flash"})
    assert result["status"] == "ok"
    assert result["checked"]["kilo"] == "ok"


def test_credential_values_never_appear_in_check_output():
    secret = "sk-secret-value"
    names = a.credential_names({"ANTHROPIC_API_KEY": secret, "SOMETHING_ELSE": secret})
    assert names == ["ANTHROPIC_API_KEY", "SOMETHING_ELSE"]

    result = a.check({"claude": {"auth": "subscription"}},
                     {"claude_api_key_source": "none", "credential_env": names})
    assert result["status"] == "mismatch"
    assert "ANTHROPIC_API_KEY" in repr(result)
    assert secret not in repr(result)
    assert secret not in repr(names)


def test_check_does_not_mutate_inputs():
    expected = {"claude": {"auth": "subscription"}, "kilo": {"providers": ["deepseek"]}}
    observed = {"claude_api_key_source": "none", "kilo_model": "deepseek/deepseek-flash"}
    a.check(expected, observed)
    assert expected == {"claude": {"auth": "subscription"}, "kilo": {"providers": ["deepseek"]}}
    assert observed == {"claude_api_key_source": "none", "kilo_model": "deepseek/deepseek-flash"}
