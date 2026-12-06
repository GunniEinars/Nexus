"""Antigravity adapter guards: argv, child environment, billing-route refusal, exit classification, manifest."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import agy_adapter
import profiles

ADAPTER_DIR = Path(__file__).resolve().parents[1] / "config" / "adapters"


GOOD_SETTINGS = {
    "auth_route": "oauth-personal",
    "logged_in": True,
    "account_type": "personal",
    "modelProvider": "antigravity",
    "useG1Credits": False,
    "aiCreditOverages": "Never",
}
CLEAN_ENV = {"PATH": "C:\\Windows\\System32", "USERPROFILE": "C:\\Users\\example"}


# -------------------------------------------------------------------------------------------------------- argv


def test_build_argv_always_has_the_two_required_flags_and_never_the_dangerous_flag():
    argv = agy_adapter.build_argv("gemini-4-hydrogen-high", "high", mode="accept-edits",
                                  print_timeout_s=900, prompt="do the task", resume="conv-1")
    assert argv[0] == "agy"
    assert agy_adapter.DANGEROUS_FLAG not in argv
    assert "--dangerously-skip-permissions" not in argv
    assert _flag_value(argv, "--output-format") == "stream-json"
    assert _flag_value(argv, "--print-timeout") == "900s"
    assert _flag_value(argv, "--model") == "gemini-4-hydrogen-high"
    assert _flag_value(argv, "--effort") == "high"
    assert _flag_value(argv, "--mode") == "accept-edits"
    assert _flag_value(argv, "--conversation") == "conv-1"
    assert argv[argv.index("-p") + 1] == "do the task"


def test_mode_default_is_omitted():
    argv = agy_adapter.build_argv("gemini-4-carbon-medium", "medium", mode="default")
    assert "--mode" not in argv
    assert _flag_value(argv, "--output-format") == "stream-json"
    assert _flag_value(argv, "--print-timeout") == "900s"


@pytest.mark.parametrize("model,effort,mode", [
    ("gemini-4-neon-xhigh", "xhigh", "plan"),
    ("gemini-pro-orchestrator", "low", "auto"),
    ("claude-sonnet-5.5", "max", "accept-edits"),
    ("gemini-4-hydrogen_high", "high", "default"),
])
def test_valid_model_effort_mode_combinations_build(model, effort, mode):
    argv = agy_adapter.build_argv(model, effort, mode=mode)
    assert agy_adapter.DANGEROUS_FLAG not in argv
    assert _flag_value(argv, "--output-format") == "stream-json"
    assert _flag_value(argv, "--print-timeout").endswith("s")


@pytest.mark.parametrize("kwargs", [
    {"effort": "lowest"},
    {"effort": "HIGH"},
    {"mode": "yolo"},
    {"model": "has space"},
    {"model": "-danger"},
    {"model": ""},
    {"print_timeout_s": 0},
    {"print_timeout_s": 86_401},
    {"print_timeout_s": True},
    {"model": "gemini-4-neon-xhigh", "effort": "low"},
    {"prompt": agy_adapter.DANGEROUS_FLAG},
    {"prompt": 5},
    {"resume": "bad id with spaces"},
])
def test_build_argv_validation_rejects_undocumented_values(kwargs):
    base = {"model": "gemini-4-carbon-medium", "effort": "medium"}
    base.update(kwargs)
    with pytest.raises(ValueError):
        agy_adapter.build_argv(**base)


def _flag_value(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


# ----------------------------------------------------------------------------------------------------- child_env


def test_child_env_strips_every_credential_route_variable_case_insensitively():
    base = {
        "PATH": "C:\\Windows", "GEMINI_API_KEY": "g", "gemini_api_key": "g2", "GOOGLE_API_KEY": "o",
        "agy_adc_auth": "true", "GOOGLE_GEMINI_BASE_URL": "https://example.invalid",
        "GOOGLE_CLOUD_PROJECT": "p", "GOOGLE_CLOUD_QUOTA_PROJECT": "q", "GOOGLE_CLOUD_LOCATION": "l",
        "AGY_CLI_DISABLE_AUTO_UPDATE": "false", "KEEP": "yes",
    }
    env = agy_adapter.child_env(base)

    assert env[agy_adapter.AUTO_UPDATE_ENV] == "true"
    assert env["KEEP"] == "yes" and env["PATH"] == "C:\\Windows"
    for key in ("gemini_api_key", "google_api_key", "agy_adc_auth", "google_gemini_base_url",
                "google_cloud_project", "google_cloud_quota_project", "google_cloud_location"):
        assert key not in {name.lower() for name in env}
    assert base["GEMINI_API_KEY"] == "g" and base["AGY_CLI_DISABLE_AUTO_UPDATE"] == "false"
    assert env is not base


def test_child_env_does_not_mutate_and_returns_an_independent_copy():
    base = {"GEMINI_API_KEY": "g", "KEEP": "yes"}
    env = agy_adapter.child_env(base)
    env["NEW"] = "1"
    assert "NEW" not in base and "GEMINI_API_KEY" in base


# ---------------------------------------------------------------------------------------------------- route_check


def test_compliant_personal_oauth_route_passes():
    """D26: the legitimate path must also be tested, not only the refusals."""
    assert agy_adapter.route_check(GOOD_SETTINGS, CLEAN_ENV) is None


@pytest.mark.parametrize("settings,env,reason", [
    # Gemini API route: key in the environment, or settings selecting it.
    (GOOD_SETTINGS, {"GEMINI_API_KEY": "x"}, "gemini_api_route"),
    (GOOD_SETTINGS, {"google_api_key": "x"}, "gemini_api_route"),
    ({**GOOD_SETTINGS, "modelProvider": "gemini"}, CLEAN_ENV, "gemini_api_route"),
    ({**GOOD_SETTINGS, "auth_mode": "api-key"}, CLEAN_ENV, "gemini_api_route"),
    ({**GOOD_SETTINGS, "apiKey": "abc"}, CLEAN_ENV, "gemini_api_route"),
    # ADC route.
    (GOOD_SETTINGS, {"AGY_ADC_AUTH": "true"}, "adc_route"),
    ({**GOOD_SETTINGS, "auth": "adc"}, CLEAN_ENV, "adc_route"),
    ({**GOOD_SETTINGS, "useAdc": True}, CLEAN_ENV, "adc_route"),
    # Purchased credits / overages.
    ({**GOOD_SETTINGS, "useG1Credits": True}, CLEAN_ENV, "g1_credits_enabled"),
    ({**GOOD_SETTINGS, "use_g1_credits": "true"}, CLEAN_ENV, "g1_credits_enabled"),
    ({**GOOD_SETTINGS, "aiCreditOverages": "Always"}, CLEAN_ENV, "overages_enabled"),
    ({**GOOD_SETTINGS, "overages": {"mode": "always"}}, CLEAN_ENV, "overages_enabled"),
    ({**GOOD_SETTINGS, "overages": True}, CLEAN_ENV, "overages_enabled"),
    # Login and entitlement.
    ({**GOOD_SETTINGS, "logged_in": False}, CLEAN_ENV, "not_logged_in"),
    ({**GOOD_SETTINGS, "status": "logged_out"}, CLEAN_ENV, "not_logged_in"),
    ({"auth": {"mode": "oauth-personal", "logged_in": False}}, CLEAN_ENV, "not_logged_in"),
    ({}, CLEAN_ENV, "entitlement_unverified"),
    ({**GOOD_SETTINGS, "auth_route": "oauth-business"}, CLEAN_ENV, "entitlement_unverified"),
    ({"logged_in": True, "account_type": "workspace"}, CLEAN_ENV, "entitlement_unverified"),
    ({"auth_route": "oauth-personal"}, CLEAN_ENV, "entitlement_unverified"),
])
def test_route_check_refuses_each_documented_billing_route(settings, env, reason):
    assert agy_adapter.route_check(settings, env) == reason


def test_route_check_keys_are_case_insensitive():
    settings = {"AUTH_ROUTE": "oauth-personal", "LOGGED_IN": True, "ACCOUNT_TYPE": "personal",
                "USEG1CREDITS": False, "AICREDITOVERAGES": "Never"}
    assert agy_adapter.route_check(settings, CLEAN_ENV) is None


def test_route_check_accepts_nested_auth_and_status_objects():
    settings = {
        "auth": {"mode": "oauth-personal", "logged_in": True},
        "status": {"account_type": "personal"},
        "useG1Credits": False,
        "aiCreditOverages": "Never",
    }
    assert agy_adapter.route_check(settings, CLEAN_ENV) is None


def test_gemini_route_outranks_other_reasons():
    settings = {**GOOD_SETTINGS, "useG1Credits": True}
    assert agy_adapter.route_check(settings, {"GEMINI_API_KEY": "x"}) == "gemini_api_route"


def test_route_check_never_reads_the_environment_mapping_in_place():
    env = {"GEMINI_API_KEY": "x"}
    agy_adapter.route_check(GOOD_SETTINGS, env)
    assert env == {"GEMINI_API_KEY": "x"}


# --------------------------------------------------------------------------------------------------- classify_exit


@pytest.mark.parametrize("returncode,stderr,expected,matched", [
    (1, "Error: authentication required\n", "authentication_required", "authentication"),
    (1, "run failed: not authenticated", "authentication_required", "authentication"),
    (1, "Error: quota exceeded for this account", "quota_exhausted", "quota"),
    (1, "HTTP 429 too many requests", "quota_exhausted", "quota"),
    (1, "Your AI credits are exhausted", "entitlement_exhausted", "entitlement"),
    (1, "insufficient credits to continue", "entitlement_exhausted", "entitlement"),
    (2, "control_request is not supported in headless mode", "in_band_control_rejected", "control"),
    (1, "permission denied for tool write_file", "permission_denied", "permission"),
])
def test_classify_exit_maps_documented_failures(returncode, stderr, expected, matched):
    result = agy_adapter.classify_exit(returncode, stderr)
    assert result["refusal"] == expected
    assert result["matched"] == matched
    assert result["exit_code"] == returncode


def test_classify_exit_flags_the_exit_zero_soft_deny_trap():
    result = agy_adapter.classify_exit(
        0, "notice: tool 'write_file' was soft-denied because no approval was available",
        {"status": "SUCCESS"})
    assert result == {
        "refusal": "permission_soft_denied", "exit_code": 0, "status": "SUCCESS",
        "soft_denied": True, "matched": "permission", "stderr_chars": len(
            "notice: tool 'write_file' was soft-denied because no approval was available"),
    }


def test_classify_exit_clean_success_has_no_refusal():
    result = agy_adapter.classify_exit(0, "", {"status": "SUCCESS"})
    assert result["refusal"] is None and result["soft_denied"] is False
    assert result["status"] == "SUCCESS"


def test_classify_exit_unknown_failure_keeps_the_exit_code():
    result = agy_adapter.classify_exit(7, "something unexpected happened")
    assert result["refusal"] is None
    assert result["exit_code"] == 7
    assert result["matched"] is None


def test_classify_exit_tolerates_non_string_stderr_and_missing_result():
    result = agy_adapter.classify_exit(1, None)  # type: ignore[arg-type]
    assert result["stderr_chars"] == 0 and result["status"] is None and result["refusal"] is None


def test_classify_exit_does_not_copy_the_stderr_text():
    secret = "AUTH-DETAIL-SHOULD-NOT-ECHO"
    result = agy_adapter.classify_exit(1, f"authentication required: {secret}")
    assert result["refusal"] == "authentication_required"
    assert secret not in json.dumps(result)


# ------------------------------------------------------------------------------------------------------- manifest


def test_antigravity_manifest_is_qualified_for_headless_and_acp_stays_draft():
    manifest = profiles.load_manifest("antigravity", ADAPTER_DIR)
    assert manifest is not None
    assert manifest["schema"] == "nexus.exec-capabilities/1"
    assert manifest["qualified"] is True and "mode0" in manifest["draft_note"]  # AGQ1/AGQ2 (EVIDENCE 2026-12-06)
    assert manifest["harness"]["id"] == "antigravity"
    assert manifest["harness"]["executable"] == "agy"
    assert manifest["roles"] == ["worker"]

    headless = manifest["transports"]["headless"]
    acp = manifest["transports"]["acp"]
    assert headless["qualified"] is True
    assert headless["output_format"] == "stream-json"
    assert headless["input_format"] == "stream-json"
    assert "--output-format stream-json" in headless["required_flags"]
    assert any(flag.startswith("--print-timeout") for flag in headless["required_flags"])
    assert agy_adapter.DANGEROUS_FLAG in headless["forbidden_flags"]
    assert acp["qualified"] is False
    assert acp["command"] == ["agy", "acp"]
    assert acp["protocol_version"] == 1

    assert manifest["auth"]["required_mode"] == "oauth-personal"
    assert "GEMINI_API_KEY" in manifest["auth"]["strip_env"]
    assert "AGY_ADC_AUTH" in manifest["auth"]["strip_env"]
    assert manifest["controls"]["reasoning_effort"]["values"] == list(agy_adapter.EFFORTS)


def test_antigravity_manifest_contains_no_credential_values():
    text = (ADAPTER_DIR / "antigravity.json").read_text(encoding="utf-8")
    for marker in ("BEGIN PRIVATE KEY", "AIza", "ya29.", "refresh_token", "client_secret"):
        assert marker not in text


# ---- principal hardening (supply-chain record findings, 2026-12-06) ----

def test_every_run_forces_g1_credits_off_for_the_session():
    argv = agy_adapter.build_argv("gemini-3-pro", "high", prompt="hello")
    i = argv.index("--settings")
    assert json.loads(argv[i + 1]) == {"useG1Credits": False}


@pytest.mark.parametrize("flag", ["--remote-agent", "--remote-control", "--dangerously-skip-permissions",
                                  "--remote-agent=x"])
def test_remote_and_dangerous_flags_are_refused(flag):
    with pytest.raises(ValueError):
        agy_adapter._assert_no_dangerous_flag(["agy", "-p", "x", flag])
    with pytest.raises(ValueError):
        agy_adapter.build_argv(flag, "high")


@pytest.mark.parametrize("sub", ["update", "install", "remote-control", "mic-serve"])
def test_forbidden_subcommands_are_refused(sub):
    with pytest.raises(ValueError):
        agy_adapter._assert_no_dangerous_flag(["agy", sub])


def test_a_prompt_mentioning_a_flag_is_still_a_legitimate_prompt():
    argv = agy_adapter.build_argv("gemini-3-pro", "high", prompt="explain what --remote-agent does")
    assert argv[argv.index("-p") + 1] == "explain what --remote-agent does"


def test_entitlement_check_fails_closed_until_the_usage_format_is_verified():
    assert agy_adapter.entitlement_check(lambda a: (0, "Quota: 80% remaining")) == "entitlement_unverified"
    assert agy_adapter.entitlement_check(lambda a: (0, "")) == "entitlement_unverified"
    assert agy_adapter.entitlement_check(lambda a: (1, "Error: authentication required")) == "not_logged_in"
    assert agy_adapter.entitlement_check(lambda a: (2, "boom")) == "entitlement_unverified"

    def raises(a):
        raise OSError("no agy")
    assert agy_adapter.entitlement_check(raises) == "entitlement_unverified"


def test_entitlement_check_allows_only_positive_remaining_quota(monkeypatch):
    monkeypatch.setattr(agy_adapter, "_usage_remaining", lambda text: 5.0)
    assert agy_adapter.entitlement_check(lambda a: (0, "x")) is None        # the legitimate path (D26)
    monkeypatch.setattr(agy_adapter, "_usage_remaining", lambda text: 0.0)
    assert agy_adapter.entitlement_check(lambda a: (0, "x")) == "entitlement_exhausted"



REAL_USAGE = "Gemini Models\tWeekly Limit Remaining\t100%\t2026-12-13T17:37:53Z\n"   # verified 1.5.25 output


def test_entitlement_check_accepts_the_verified_usage_shape():
    assert agy_adapter.entitlement_check(lambda a: (0, REAL_USAGE)) is None
    assert agy_adapter.entitlement_check(lambda a: (0, REAL_USAGE.replace("100%", "0%"))) == "entitlement_exhausted"
    two = REAL_USAGE + "Other Pool\t5-hour Limit Remaining\t0%\t2026-12-06T22:00:00Z\n"
    assert agy_adapter.entitlement_check(lambda a: (0, two)) == "entitlement_exhausted"   # the lowest pool decides
    assert agy_adapter.entitlement_check(lambda a: (0, REAL_USAGE + "note: overages on\n")) == "entitlement_unverified"
