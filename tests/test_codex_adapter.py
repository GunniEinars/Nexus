"""Codex adapter without login (R4D; APPR4 §3; D90).

Every test uses an injected ``which``/``run`` callable: no test launches ``codex``, reads a credential file or
calls a provider. Both the refused route and the legitimate ChatGPT route are covered (D26).
"""
from __future__ import annotations

from pathlib import Path

import pytest

import codex_adapter as ca

WT = r"C:\work\trees\wt-1"
MODEL = "gpt-5-codex"


def base_argv(effort: str = "high") -> list[str]:
    return [
        "codex", "exec", "--json",
        "--sandbox", "workspace-write",
        "-m", MODEL,
        "-c", f"model_reasoning_effort={effort}",
        "--cd", WT,
    ]


# ----------------------------------------------------------------------------------------------------------- argv


def test_build_argv_default_order_is_exact_and_uses_stdin_prompt():
    assert ca.build_argv(MODEL, "high", WT) == base_argv() + ["-"]


def test_build_argv_can_omit_the_stdin_prompt_placeholder():
    assert ca.build_argv(MODEL, "high", WT, prompt_via_stdin=False) == base_argv()


def test_build_argv_resume_shape_puts_options_before_the_subcommand():
    thread = "0199aaaa-1111-7000-8000-000000000001"
    assert ca.build_argv(MODEL, "high", WT, resume=thread) == base_argv() + ["resume", thread, "-"]


def test_build_argv_resume_last_is_the_documented_selector():
    assert ca.build_argv(MODEL, "high", WT, resume="--last") == base_argv() + ["resume", "--last", "-"]


def test_build_argv_ephemeral_shape():
    assert ca.build_argv(MODEL, "high", WT, ephemeral=True) == base_argv() + ["--ephemeral", "-"]


def test_build_argv_resume_and_ephemeral_together():
    assert ca.build_argv(MODEL, "high", WT, resume="th_1", ephemeral=True) == (
        base_argv() + ["--ephemeral", "resume", "th_1", "-"]
    )


def test_build_argv_accepts_a_pathlib_worktree():
    assert ca.build_argv(MODEL, "high", Path(WT))[-2:] == [WT, "-"]


@pytest.mark.parametrize("effort", ca.EFFORTS)
def test_every_documented_effort_token_is_accepted(effort):
    argv = ca.build_argv(MODEL, effort, WT)
    assert f"model_reasoning_effort={effort}" in argv
    assert argv[argv.index("--sandbox") + 1] == "workspace-write"


@pytest.mark.parametrize("model", ["gpt-5-codex", "gpt-5.2", "openai/gpt-5-codex", "a_b:c@d+e"])
def test_lexically_valid_model_ids_are_accepted(model):
    assert ca.build_argv(model, "medium", WT)[ca.build_argv(model, "medium", WT).index("-m") + 1] == model


@pytest.mark.parametrize("model", ["", " ", "-gpt", "gpt 5", "gpt\n5", "x" * 129, None, 5, {"m": 1}])
def test_invalid_models_are_refused(model):
    with pytest.raises(ValueError, match="model"):
        ca.build_argv(model, "high", WT)


@pytest.mark.parametrize("effort", ["", " ", "HIGH", "turbo", "none ", None, 5, ["high"]])
def test_invalid_efforts_are_refused(effort):
    with pytest.raises(ValueError, match="reasoning effort"):
        ca.build_argv(MODEL, effort, WT)


@pytest.mark.parametrize("worktree", ["", " ", "-C", "a\x00b", "a\nb", WT + " ", " " + WT, None,
                                      b"C:\\wt", 5])
def test_invalid_worktrees_are_refused(worktree):
    with pytest.raises(ValueError, match="worktree"):
        ca.build_argv(MODEL, "high", worktree)


@pytest.mark.parametrize("resume", ["", " ", "-x", "--yolo", "a b", "th\n1", "x" * 201, 5])
def test_invalid_resume_ids_are_refused(resume):
    with pytest.raises(ValueError, match="resume"):
        ca.build_argv(MODEL, "high", WT, resume=resume)


@pytest.mark.parametrize("name,value", [("prompt_via_stdin", 1), ("prompt_via_stdin", "yes"),
                                        ("prompt_via_stdin", None), ("ephemeral", 0), ("ephemeral", "no"),
                                        ("ephemeral", None)])
def test_non_boolean_switches_are_refused(name, value):
    kwargs = {name: value}
    with pytest.raises(ValueError, match=name):
        ca.build_argv(MODEL, "high", WT, **kwargs)


@pytest.mark.parametrize("stdin", [False, True])
@pytest.mark.parametrize("ephemeral", [False, True])
@pytest.mark.parametrize("resume", [None, "th_1"])
def test_no_danger_or_bypass_flag_is_ever_emitted(stdin, ephemeral, resume):
    argv = ca.build_argv(MODEL, "high", WT, prompt_via_stdin=stdin, resume=resume, ephemeral=ephemeral)
    for token in argv:
        lowered = token.lower()
        assert lowered not in ca.DANGER_FLAGS
        assert not lowered.startswith("--dangerously-")
        assert lowered != "--danger-full-access"


def test_danger_flag_sets_are_documented_by_the_research_note():
    assert "--dangerously-bypass-approvals-and-sandbox" in ca.DANGER_FLAGS
    assert "--dangerously-bypass-hook-trust" in ca.DANGER_FLAGS
    assert "--yolo" in ca.DANGER_FLAGS
    assert "--full-auto" in ca.DANGER_FLAGS


# ---------------------------------------------------------------------------------------------------- environment


def test_child_env_strips_the_three_credential_selectors_including_mixed_case():
    base = {
        "OPENAI_API_KEY": "sk-a",
        "codex_api_key": "sk-b",
        "OpenAi_Base_Url": "https://example.invalid/v1",
        "CoDeX_ApI_KeY": "sk-c",
        "PATH": r"C:\Windows",
        "EMPTY": "",
    }
    assert ca.child_env(base) == {"PATH": r"C:\Windows", "EMPTY": ""}


def test_child_env_preserves_other_keys_even_when_their_names_contain_a_stripped_name():
    base = {"MY_OPENAI_API_KEY_BACKUP": "keep", "OPENAI_API_KEY_OLD": "keep-too", "OTHER": "value"}
    assert ca.child_env(base) == dict(base)


def test_child_env_never_mutates_the_input_and_returns_an_independent_copy():
    base = {"OPENAI_API_KEY": "sk-a", "PATH": r"C:\Windows"}
    out = ca.child_env(base)
    out["NEW"] = "added-to-the-copy-only"
    assert base == {"OPENAI_API_KEY": "sk-a", "PATH": r"C:\Windows"}
    assert "NEW" not in ca.child_env(base)


def test_child_env_adds_no_keys_and_never_reads_the_process_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent")
    assert ca.child_env({}) == {}
    assert ca.child_env(None) == {}
    assert set(ca.child_env({"A": "1", "B": "2"})) == {"A", "B"}


# ----------------------------------------------------------------------------------------------------------- auth


@pytest.mark.parametrize(
    "returncode,stdout,stderr,route,refusal",
    [
        (0, "Logged in using ChatGPT\n", "", "chatgpt", None),
        (0, "", "Logged in using chatgpt", "chatgpt", None),
        (0, "Logged in using an API key\n", "", "api_key", "api_key_route_not_authorized"),
        (0, "logged in with an api-key", "", "api_key", "api_key_route_not_authorized"),
        (0, "", "Auth mode: API_KEY", "api_key", "api_key_route_not_authorized"),
        (1, "Not logged in\n", "", "none", None),
        (1, "", "no credentials found", "none", None),
        (0, "Not logged in", "", "none", None),
        (0, "something unexpected", "", "unknown", None),
        (1, "error: cannot read the state directory", "", "unknown", None),
        (0, "", "", "unknown", None),
    ],
)
def test_auth_status_classifies_each_documented_route(returncode, stdout, stderr, route, refusal):
    calls: list[list[str]] = []

    def run(argv):
        calls.append(argv)
        return returncode, stdout, stderr

    assert ca.auth_status(run) == {"route": route, "refusal": refusal}
    assert calls == [["codex", "login", "status"]]


def test_auth_status_never_returns_the_runner_output_which_may_contain_a_key():
    secret = "sk-live-must-never-be-returned"

    def run(argv):
        return 0, f"Logged in using an API key {secret}", ""

    result = ca.auth_status(run)
    assert result == {"route": "api_key", "refusal": "api_key_route_not_authorized"}
    assert secret not in repr(result)


def test_auth_status_reports_unknown_when_the_runner_cannot_start():
    def run(argv):
        raise OSError("codex is not installed")

    assert ca.auth_status(run) == {"route": "unknown", "refusal": None}


def test_auth_status_reports_unknown_for_a_malformed_runner_result():
    assert ca.auth_status(lambda argv: None) == {"route": "unknown", "refusal": None}
    assert ca.auth_status(lambda argv: (0, "ChatGPT")) == {"route": "unknown", "refusal": None}


def test_auth_status_requires_a_callable_runner():
    with pytest.raises(ValueError, match="callable"):
        ca.auth_status(None)  # type: ignore[arg-type]


# --------------------------------------------------------------------------------------------------------- detect


def test_detect_reports_found_path_and_version_through_injected_tools():
    calls: list[list[str]] = []

    def which(name):
        assert name == "codex"
        return r"C:\Tools\codex.exe"

    def run(argv):
        calls.append(argv)
        return 0, "codex-cli 0.174.0\n", ""

    assert ca.detect(which=which, run=run) == {
        "found": True,
        "path": r"C:\Tools\codex.exe",
        "version": "0.174.0",
    }
    assert calls == [["codex", "--version"]]


def test_detect_does_not_run_anything_when_codex_is_not_on_path():
    def run(argv):
        raise AssertionError("must not run codex when it is not found")

    assert ca.detect(which=lambda name: None, run=run) == {"found": False, "path": None, "version": None}


def test_detect_parses_a_version_printed_on_stderr():
    result = ca.detect(which=lambda name: r"C:\Tools\codex.exe",
                       run=lambda argv: (0, "", "codex 0.174.0\n"))
    assert result["version"] == "0.174.0"


@pytest.mark.parametrize("result", [(1, "boom", ""), (0, "", ""), (0, "codex version unknown", "")])
def test_detect_found_without_a_parseable_version_returns_none(result):
    detected = ca.detect(which=lambda name: r"C:\Tools\codex.exe", run=lambda argv: result)
    assert detected == {"found": True, "path": r"C:\Tools\codex.exe", "version": None}


def test_detect_tolerates_a_runner_that_cannot_start():
    def run(argv):
        raise OSError("blocked")

    assert ca.detect(which=lambda name: Path(r"C:\Tools\codex.exe"), run=run) == {
        "found": True,
        "path": r"C:\Tools\codex.exe",
        "version": None,
    }


def test_detect_requires_a_callable_which():
    with pytest.raises(ValueError, match="callable"):
        ca.detect(which=None)  # type: ignore[arg-type]
