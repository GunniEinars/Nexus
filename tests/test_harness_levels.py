"""Harness status levels (CODEXSEC; DECISIONS D97).

Every level is asserted separately: the seven keys and labels, the missing-fact rule, the api_key refusal, the Codex
sandbox block, the security-profile rule, and the operationally-qualified conjunction. There is no "ready" summary.
"""
from __future__ import annotations

import pytest

import harness_levels as h

LEVEL_KEYS = ["installed", "authenticated", "entitlement_verified", "execution_compatible",
              "security_profile_compatible", "operationally_qualified", "host_blocked"]
LEVEL_LABELS = ["Installed", "Authenticated", "Entitlement verified", "Execution compatible",
                "Security-profile compatible", "Operationally qualified", "Blocked by host limitation"]

FULL = {
    "installed": True,
    "version": "0.174.0",
    "auth_route": "chatgpt",
    "entitlement": "quota_verified",
    "sandbox_backend": "mxc",
    "security_profile": "mode0",
    "qualified_profiles": ["mode0", "restricted-workers"],
    "qualified": True,
}


def by_key(result: list[dict]) -> dict[str, dict]:
    return {level["key"]: level for level in result}


def test_seven_levels_in_d97_order_with_expected_shape():
    result = h.levels("codex", FULL)
    assert [level["key"] for level in result] == LEVEL_KEYS
    assert [level["label"] for level in result] == LEVEL_LABELS
    assert len(result) == 7
    for level in result:
        assert set(level) == {"key", "label", "state", "detail"}
        assert level["state"] in h.STATES
        assert isinstance(level["detail"], str) and level["detail"]


def test_no_ready_summary_field():
    result = h.levels("codex", FULL)
    assert all(level["key"] != "ready" for level in result)
    assert all("ready" not in level for level in result)
    assert len(result) == 7


def test_missing_facts_are_unverified_never_yes():
    result = h.levels("codex", {})
    assert [level["state"] for level in result] == ["unverified"] * 7
    assert all(level["state"] != h.YES for level in result)


def test_non_mapping_facts_are_unverified():
    result = h.levels("codex", None)  # type: ignore[arg-type]
    assert [level["state"] for level in result] == ["unverified"] * 7


def test_full_legitimate_path_is_all_yes_then_not_host_blocked():
    result = by_key(h.levels("codex", FULL))
    for key in LEVEL_KEYS[:-1]:
        assert result[key]["state"] == h.YES, key
    assert result["host_blocked"]["state"] == h.NO


def test_installed_yes_reports_version():
    level = by_key(h.levels("codex", {"installed": True, "version": "0.174.0"}))["installed"]
    assert level["state"] == h.YES
    assert "0.174.0" in level["detail"]


def test_installed_no_is_not_installed():
    level = by_key(h.levels("codex", {"installed": False}))["installed"]
    assert level["state"] == h.NO


def test_installed_missing_is_unverified_even_with_a_version():
    level = by_key(h.levels("codex", {"version": "0.174.0"}))["installed"]
    assert level["state"] == h.UNVERIFIED


@pytest.mark.parametrize("route", ["chatgpt", "consumer"])
def test_authenticated_routes_are_yes(route):
    assert by_key(h.levels("codex", {"auth_route": route}))["authenticated"]["state"] == h.YES


def test_api_key_route_is_refused_with_the_exact_detail():
    level = by_key(h.levels("codex", {"auth_route": "api_key"}))["authenticated"]
    assert level["state"] == h.NO
    assert level["detail"] == "API-key route is not authorized"


def test_none_route_is_not_authenticated():
    assert by_key(h.levels("codex", {"auth_route": "none"}))["authenticated"]["state"] == h.NO


@pytest.mark.parametrize("route", ["unknown", "something-else", None])
def test_unreported_or_unknown_route_is_unverified(route):
    facts = {} if route is None else {"auth_route": route}
    assert by_key(h.levels("codex", facts))["authenticated"]["state"] == h.UNVERIFIED


def test_entitlement_quota_verified_is_yes():
    level = by_key(h.levels("codex", {"entitlement": "quota_verified"}))["entitlement_verified"]
    assert level["state"] == h.YES


def test_entitlement_exhausted_is_no():
    level = by_key(h.levels("codex", {"entitlement": "exhausted"}))["entitlement_verified"]
    assert level["state"] == h.NO


def test_entitlement_route_only_stays_unverified():
    # D97: "verified only as the route" is not a verified quota; it is not promoted to yes.
    level = by_key(h.levels("codex", {"entitlement": "route_only"}))["entitlement_verified"]
    assert level["state"] == h.UNVERIFIED
    assert "quota not verified" in level["detail"]


@pytest.mark.parametrize("entitlement", ["unknown", "something-else", None])
def test_unreported_or_unknown_entitlement_is_unverified(entitlement):
    facts = {} if entitlement is None else {"entitlement": entitlement}
    assert by_key(h.levels("codex", facts))["entitlement_verified"]["state"] == h.UNVERIFIED


def test_codex_disabled_sandbox_blocks_execution_and_reports_host_blocked():
    result = by_key(h.levels("codex", {**FULL, "sandbox_backend": "disabled"}))
    assert result["execution_compatible"]["state"] == h.BLOCKED
    assert result["execution_compatible"]["detail"] == "Codex sandbox backend disabled on this host"
    assert result["host_blocked"]["state"] == h.YES
    assert result["host_blocked"]["detail"] == "Codex sandbox backend disabled on this host"


def test_codex_disabled_sandbox_stops_operational_qualification():
    result = by_key(h.levels("codex", {**FULL, "sandbox_backend": "disabled"}))
    assert result["operationally_qualified"]["state"] == h.NO
    assert "execution_compatible" in result["operationally_qualified"]["detail"]


@pytest.mark.parametrize("backend", ["mxc", "elevated", "unelevated"])
def test_codex_measured_non_disabled_backend_is_execution_compatible(backend):
    result = by_key(h.levels("codex", {**FULL, "sandbox_backend": backend}))
    assert result["execution_compatible"]["state"] == h.YES
    assert result["host_blocked"]["state"] == h.NO


@pytest.mark.parametrize("backend", ["unknown", "something-else", None])
def test_codex_unmeasured_backend_is_unverified(backend):
    facts = {**FULL}
    if backend is None:
        facts.pop("sandbox_backend")
    else:
        facts["sandbox_backend"] = backend
    result = by_key(h.levels("codex", facts))
    assert result["execution_compatible"]["state"] == h.UNVERIFIED
    assert result["host_blocked"]["state"] == h.UNVERIFIED


def test_sandbox_backend_is_codex_only():
    # A disabled sandbox fact on another harness must not block it.
    result = by_key(h.levels("kilo", {**FULL, "sandbox_backend": "disabled"}))
    assert result["execution_compatible"]["state"] == h.UNVERIFIED
    assert result["host_blocked"]["state"] == h.NO


@pytest.mark.parametrize("harness", ["Codex", " CODEX "])
def test_codex_name_is_case_and_whitespace_insensitive(harness):
    result = by_key(h.levels(harness, {**FULL, "sandbox_backend": "disabled"}))
    assert result["execution_compatible"]["state"] == h.BLOCKED
    assert result["host_blocked"]["state"] == h.YES


def test_security_profile_in_qualified_profiles_is_yes():
    level = by_key(h.levels("codex", {"security_profile": "restricted-workers",
                                      "qualified_profiles": ["mode0", "restricted-workers"]}
                            ))["security_profile_compatible"]
    assert level["state"] == h.YES


def test_security_profile_not_in_qualified_profiles_is_no():
    level = by_key(h.levels("codex", {"security_profile": "mode0",
                                      "qualified_profiles": ["restricted-workers"]}
                            ))["security_profile_compatible"]
    assert level["state"] == h.NO


def test_security_profile_without_qualified_profiles_is_unverified():
    level = by_key(h.levels("codex", {"security_profile": "mode0"}))["security_profile_compatible"]
    assert level["state"] == h.UNVERIFIED


def test_qualified_profiles_without_security_profile_is_unverified():
    level = by_key(h.levels("codex", {"qualified_profiles": ["mode0"]}))["security_profile_compatible"]
    assert level["state"] == h.UNVERIFIED


def test_non_list_qualified_profiles_is_unverified():
    level = by_key(h.levels("codex", {"security_profile": "mode0", "qualified_profiles": "mode0"}
                            ))["security_profile_compatible"]
    assert level["state"] == h.UNVERIFIED


def test_operationally_qualified_is_yes_only_with_qualified_true_and_every_earlier_level_yes():
    level = by_key(h.levels("codex", FULL))["operationally_qualified"]
    assert level["state"] == h.YES


@pytest.mark.parametrize("change,blocking", [
    ({"installed": False}, "installed"),
    ({"auth_route": "api_key"}, "authenticated"),
    ({"entitlement": "exhausted"}, "entitlement_verified"),
    ({"sandbox_backend": "disabled"}, "execution_compatible"),
    ({"qualified_profiles": []}, "security_profile_compatible"),
])
def test_operationally_qualified_is_no_when_any_earlier_level_is_not_yes(change, blocking):
    level = by_key(h.levels("codex", {**FULL, **change}))["operationally_qualified"]
    assert level["state"] == h.NO
    assert blocking in level["detail"]


def test_operationally_qualified_is_no_when_qualified_is_false():
    level = by_key(h.levels("codex", {**FULL, "qualified": False}))["operationally_qualified"]
    assert level["state"] == h.NO


def test_operationally_qualified_is_unverified_when_qualified_is_missing():
    facts = {key: value for key, value in FULL.items() if key != "qualified"}
    level = by_key(h.levels("codex", facts))["operationally_qualified"]
    assert level["state"] == h.UNVERIFIED


def test_levels_does_not_mutate_facts():
    facts = {**FULL, "qualified_profiles": ["mode0"]}
    before = {key: (list(value) if isinstance(value, list) else value) for key, value in facts.items()}
    h.levels("codex", facts)
    assert facts == before
