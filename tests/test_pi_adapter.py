"""Pi adapter without installation (mission R7, task R7A; D90, D71).

Every test uses an injected ``which``/``run`` callable: no test launches ``pi``, reads a credential file or calls a
provider. Both the authorized routes and every refusal path are covered (D26).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import pi_adapter as pa

WT = r"C:\work\trees\wt-1"
MODEL = "lmstudio/qwen3.5-4b"
AGENT_DIR = r"C:\state\pi\agent"
SESSION_DIR = r"C:\state\pi\sessions"
SYSTEM_PROMPT = r"C:\state\pi\agent\nexus-worker-prompt.md"


def base_argv() -> list[str]:
    return [
        "pi", "--mode", "json",
        "--model", MODEL,
        "--offline",
        "--no-approve",
        "--no-context-files",
        "--no-skills",
        "--no-prompt-templates",
        "--no-extensions",
        "--no-mcp",
        "--no-themes",
        "--tools", "read,bash,edit,write",
    ]


def flag_value(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


# ----------------------------------------------------------------------------------------------------------- argv


def test_build_argv_default_shape_uses_json_mode_and_stdin_prompt():
    argv = pa.build_argv("Do the task.", model=MODEL, cwd=WT)
    assert argv == base_argv()
    assert "Do the task." not in argv


def test_build_argv_full_shape_is_exact():
    argv = pa.build_argv(
        Path("C:/state/prompts/T1.md"), model=MODEL, cwd=WT, provider="lmstudio", thinking="low",
        system_prompt_path=SYSTEM_PROMPT, agent_dir=AGENT_DIR, session_dir=SESSION_DIR,
        session_id="T1-a1", tools=("read", "edit", "write"),
    )
    assert argv == [
        "pi", "--mode", "json",
        "--provider", "lmstudio",
        "--model", MODEL,
        "--thinking", "low",
        "--offline",
        "--agent-dir", AGENT_DIR,
        "--session-dir", SESSION_DIR,
        "--session-id", "T1-a1",
        "--no-approve",
        "--no-context-files",
        "--no-skills",
        "--no-prompt-templates",
        "--no-extensions",
        "--no-mcp",
        "--no-themes",
        "--tools", "read,edit,write",
        "--system-prompt", SYSTEM_PROMPT,
    ]
    assert flag_value(argv, "--tools") == "read,edit,write"
    assert str(Path("C:/state/prompts/T1.md")) not in argv


def test_build_argv_can_omit_the_safe_defaults_for_a_documented_run():
    argv = pa.build_argv("x", model=MODEL, cwd=WT, offline=False, no_approve=False, no_context_files=False,
                         no_skills=False, no_prompt_templates=False, no_extensions=False, no_mcp=False,
                         no_themes=False, no_session=True)
    assert argv == ["pi", "--mode", "json", "--model", MODEL, "--no-session",
                    "--tools", "read,bash,edit,write"]


@pytest.mark.parametrize("prompt", ["plain text", "--yolo do it", "line one\nline two", "x" * 5000])
def test_prompt_text_is_never_an_argv_element(prompt):
    argv = pa.build_argv(prompt, model=MODEL, cwd=WT)
    assert prompt not in argv
    assert "--" not in argv  # no prompt separator is needed when the prompt arrives on stdin


def test_prompt_path_is_not_an_argv_element():
    path = Path("C:/state/prompts/with space.md")
    argv = pa.build_argv(path, model=MODEL, cwd=WT)
    assert str(path) not in argv
    assert "with space.md" not in " ".join(argv)


def test_prompt_text_reads_a_caller_path_and_rejects_an_empty_prompt(tmp_path):
    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text("Do the task from a file.", encoding="utf-8")
    assert pa.prompt_text(prompt_file) == "Do the task from a file."
    assert pa.prompt_text("inline text") == "inline text"
    with pytest.raises(ValueError, match="empty"):
        pa.prompt_text("   ")
    prompt_file.write_text("   \n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        pa.prompt_text(prompt_file)


@pytest.mark.parametrize("prompt", ["", " ", None, 5, b"bytes", []])
def test_invalid_prompts_are_refused(prompt):
    with pytest.raises(ValueError, match="prompt"):
        pa.build_argv(prompt, model=MODEL, cwd=WT)


@pytest.mark.parametrize("model", ["lmstudio/qwen3.5-4b", "deepseek/deepseek-chat", "sonnet:high",
                                   "a_b/c@d+e"])
def test_lexically_valid_models_are_accepted(model):
    argv = pa.build_argv("x", model=model, cwd=WT)
    assert flag_value(argv, "--model") == model


@pytest.mark.parametrize("model", ["", " ", "-model", "model with space", "model\nnext", "m" * 161, None, 5,
                                   {"m": 1}])
def test_invalid_models_are_refused(model):
    with pytest.raises(ValueError, match="model"):
        pa.build_argv("x", model=model, cwd=WT)


@pytest.mark.parametrize("provider", ["", " ", "-provider", "a b", "a\nb", None, 5])
def test_invalid_providers_are_refused_or_treated_as_absent(provider):
    if provider is None:
        assert "--provider" not in pa.build_argv("x", model=MODEL, cwd=WT, provider=provider)
        return
    with pytest.raises(ValueError, match="provider"):
        pa.build_argv("x", model=MODEL, cwd=WT, provider=provider)


@pytest.mark.parametrize("level", pa.THINKING_LEVELS)
def test_every_documented_thinking_level_is_accepted(level):
    assert flag_value(pa.build_argv("x", model=MODEL, cwd=WT, thinking=level), "--thinking") == level


@pytest.mark.parametrize("level", ["", " ", "HIGH", "turbo", "none", None, 5, ["low"]])
def test_invalid_thinking_levels_are_refused(level):
    if level is None:
        assert "--thinking" not in pa.build_argv("x", model=MODEL, cwd=WT, thinking=level)
        return
    with pytest.raises(ValueError, match="thinking"):
        pa.build_argv("x", model=MODEL, cwd=WT, thinking=level)


@pytest.mark.parametrize("cwd", ["", " ", "-C", "a\x00b", "a\nb", WT + " ", " " + WT, None, b"C:\\wt", 5])
def test_invalid_working_directories_are_refused(cwd):
    with pytest.raises(ValueError, match="cwd"):
        pa.build_argv("x", model=MODEL, cwd=cwd)


@pytest.mark.parametrize("session_id", ["", " ", "a b", "a\nb", "-a", "a" * 201, 5])
def test_invalid_session_ids_are_refused(session_id):
    with pytest.raises(ValueError, match="session id"):
        pa.build_argv("x", model=MODEL, cwd=WT, session_id=session_id)


@pytest.mark.parametrize("tools", [[], ["read", "future_tool"], ["read", 5], "read,bash", None])
def test_invalid_tool_lists_are_refused(tools):
    with pytest.raises(ValueError, match="tool"):
        pa.build_argv("x", model=MODEL, cwd=WT, tools=tools)


@pytest.mark.parametrize("path", ["", " ", "-x", "a\nb", "a\x00b", 5])
def test_invalid_optional_paths_are_refused(path):
    with pytest.raises(ValueError, match="agent dir"):
        pa.build_argv("x", model=MODEL, cwd=WT, agent_dir=path)


@pytest.mark.parametrize("name,value", [("offline", 1), ("offline", "yes"), ("no_mcp", 0), ("no_approve", "no"),
                                        ("no_extensions", None), ("no_session", 1)])
def test_non_boolean_switches_are_refused(name, value):
    with pytest.raises(ValueError, match=name):
        pa.build_argv("x", model=MODEL, cwd=WT, **{name: value})


@pytest.mark.parametrize("provider", [None, "lmstudio", "deepseek"])
@pytest.mark.parametrize("thinking", [None, "low", "max"])
@pytest.mark.parametrize("no_mcp", [True, False])
def test_no_approval_or_danger_flag_is_ever_emitted(provider, thinking, no_mcp):
    argv = pa.build_argv("x", model=MODEL, cwd=WT, provider=provider, thinking=thinking, no_mcp=no_mcp)
    for token in argv:
        lowered = token.lower()
        assert lowered not in pa.DANGER_FLAGS
        assert not lowered.startswith("--dangerously-")
        assert lowered not in ("-a", "--approve", "--yolo")
    assert "--no-approve" in argv  # the documented opposite of --approve, not an approval


def test_danger_flag_set_is_documented_by_the_upstream_cli():
    assert "--approve" in pa.DANGER_FLAGS
    assert "-a" in pa.DANGER_FLAGS
    assert "--yolo" in pa.DANGER_FLAGS
    assert "--dangerously-skip-permissions" in pa.DANGER_FLAGS


# ---------------------------------------------------------------------------------------------------- environment


def test_child_env_strips_every_common_credential_selector_including_mixed_case():
    base = {name: "value" for name in pa.COMMON_CREDENTIAL_ENV}
    base.update({
        "openai_api_key": "sk-a",
        "Codex_Api_Key": "sk-b",
        "Gemini_Api_Key": "x",
        "Anthropic_Api_Key": "x",
        "DeepSeek_Api_Key": "x",
        "OpenRouter_Api_Key": "x",
        "Agy_Adc_Auth": "1",
        "PATH": r"C:\Windows",
        "EMPTY": "",
    })
    assert pa.child_env(base) == {"PATH": r"C:\Windows", "EMPTY": ""}


def test_child_env_strips_the_pi_provider_keys_from_the_documented_table():
    assert "DEEPSEEK_API_KEY" in pa.CREDENTIAL_ENV
    assert "OPENROUTER_API_KEY" in pa.CREDENTIAL_ENV
    assert "MISTRAL_API_KEY" in pa.PI_PROVIDER_ENV
    assert "GROQ_API_KEY" in pa.PI_PROVIDER_ENV
    assert "HF_TOKEN" in pa.PI_PROVIDER_ENV
    assert "GOOGLE_APPLICATION_CREDENTIALS" in pa.PI_PROVIDER_ENV
    base = {name: "value" for name in pa.PI_PROVIDER_ENV}
    assert pa.child_env(base) == {}


def test_child_env_strips_the_aws_container_credential_family():
    base = {
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI": "http://169.254.170.2/v2/credentials",
        "AWS_CONTAINER_CREDENTIALS_FULL_URI": "http://169.254.170.2/v2/credentials",
        "aws_container_credentials_relative_uri": "lower",
        "AWS_REGION": "us-east-1",
        "PATH": r"C:\Windows",
    }
    assert pa.child_env(base) == {"PATH": r"C:\Windows"}


def test_child_env_preserves_unrelated_and_legitimate_path_variables():
    base = {"PATH": r"C:\Windows\System32;C:\Tools", "USERPROFILE": r"C:\Users\example",
            "PI_OFFLINE": "1", "DEEPSEEK_BASE_URL": "http://127.0.0.1:1234/v1",
            "OPENAI_COMPATIBLE_BASE_URL": "http://127.0.0.1:1234/v1"}
    assert pa.child_env(base) == dict(base)


def test_child_env_preserves_names_that_merely_contain_a_stripped_name():
    base = {"MY_OPENAI_API_KEY_BACKUP": "keep", "OPENAI_API_KEY_OLD": "keep-too", "OTHER": "value"}
    assert pa.child_env(base) == dict(base)


def test_child_env_never_mutates_the_input_and_returns_an_independent_copy():
    base = {"OPENAI_API_KEY": "sk-a", "PATH": r"C:\Windows"}
    out = pa.child_env(base)
    out["NEW"] = "added-to-the-copy-only"
    assert base == {"OPENAI_API_KEY": "sk-a", "PATH": r"C:\Windows"}
    assert "NEW" not in pa.child_env(base)


def test_child_env_adds_no_keys_and_never_reads_the_process_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-parent")
    assert pa.child_env({}) == {}
    assert pa.child_env(None) == {}
    assert set(pa.child_env({"A": "1", "B": "2"})) == {"A", "B"}


# ---------------------------------------------------------------------------------------------------- route check


def test_deepseek_and_local_routes_are_authorized_when_the_route_table_names_them():
    assert pa.route_check("deepseek/deepseek-chat", {"deepseek": {"route": "api_key"}}) is None
    assert pa.route_check("deepseek/deepseek-chat", {"providers": ["deepseek"]}) is None
    assert pa.route_check("deepseek/deepseek-chat", ["deepseek"]) is None
    assert pa.route_check("lmstudio/qwen3.5-4b", {"lmstudio": {"route": "local"}}) is None
    assert pa.route_check("ollama/qwen3:4b", {"ollama": True}) is None
    assert pa.route_check("llamacpp/qwen", ["llamacpp"]) is None


@pytest.mark.parametrize("provider", ["openai", "anthropic", "gemini", "openrouter", "mistral", "github"])
def test_any_other_cloud_provider_is_refused_even_when_the_table_names_it(provider):
    assert pa.route_check(f"{provider}/model-x", {provider: True}) == pa.REASON_ROUTE_NOT_AUTHORIZED


def test_a_missing_route_entry_is_a_refusal():
    assert pa.route_check("deepseek/deepseek-chat", {}) == pa.REASON_MISSING_ROUTE
    assert pa.route_check("deepseek/deepseek-chat", None) == pa.REASON_MISSING_ROUTE
    assert pa.route_check("deepseek/deepseek-chat", {"openai": True}) == pa.REASON_MISSING_ROUTE
    assert pa.route_check("lmstudio/qwen", {"ollama": True}) == pa.REASON_MISSING_ROUTE


def test_an_explicitly_refused_route_is_a_refusal():
    assert pa.route_check("deepseek/deepseek-chat", {"deepseek": False}) == pa.REASON_ROUTE_NOT_AUTHORIZED
    assert pa.route_check("deepseek/deepseek-chat", {"deepseek": {"route": "none"}}) == \
        pa.REASON_ROUTE_NOT_AUTHORIZED
    assert pa.route_check("lmstudio/qwen", {"lmstudio": {"authorized": False}}) == \
        pa.REASON_ROUTE_NOT_AUTHORIZED
    assert pa.route_check("ollama/qwen", {"ollama": "disabled"}) == pa.REASON_ROUTE_NOT_AUTHORIZED


@pytest.mark.parametrize("model", ["qwen3.5-4b", "deepseek-chat", "/model", "provider/", ""])
def test_a_bare_or_malformed_model_reference_is_refused(model):
    expected = pa.REASON_MISSING_MODEL if model == "" else pa.REASON_PROVIDER_REQUIRED
    assert pa.route_check(model, {"deepseek": True, "lmstudio": True}) == expected


@pytest.mark.parametrize("model", [None, 5, [], {}])
def test_a_non_string_model_is_refused(model):
    assert pa.route_check(model, {"deepseek": True}) == pa.REASON_MISSING_MODEL


def test_route_check_accepts_a_provider_descriptor_with_an_authorized_flag():
    assert pa.route_check("deepseek/deepseek-chat", {"deepseek": {"authorized": True}}) is None
    assert pa.route_check("deepseek/deepseek-chat", {"deepseek": "api_key"}) is None


# --------------------------------------------------------------------------------------------------------- detect


def test_detect_reports_found_path_and_version_through_injected_tools():
    calls: list[list[str]] = []

    def which(name):
        assert name == "pi"
        return r"C:\Tools\pi.exe"

    def run(argv):
        calls.append(argv)
        return 0, "pi 1.8.0\n", ""

    assert pa.detect(which=which, run=run) == {"found": True, "path": r"C:\Tools\pi.exe", "version": "1.8.0"}
    assert calls == [["pi", "--version"]]


def test_detect_does_not_run_anything_when_pi_is_not_on_path():
    def run(argv):
        raise AssertionError("must not run pi when it is not found")

    assert pa.detect(which=lambda name: None, run=run) == {"found": False, "path": None, "version": None}


def test_detect_parses_a_version_printed_on_stderr():
    result = pa.detect(which=lambda name: r"C:\Tools\pi.exe", run=lambda argv: (0, "", "pi 1.8.0\n"))
    assert result["version"] == "1.8.0"


@pytest.mark.parametrize("result", [(1, "boom", ""), (0, "", ""), (0, "pi version unknown", "")])
def test_detect_found_without_a_parseable_version_reports_a_reason(result):
    detected = pa.detect(which=lambda name: r"C:\Tools\pi.exe", run=lambda argv: result)
    assert detected == {"found": True, "path": r"C:\Tools\pi.exe", "version": None,
                        "reason": "version_probe_failed"}


def test_detect_tolerates_a_runner_that_cannot_start():
    def run(argv):
        raise OSError("blocked")

    assert pa.detect(which=lambda name: Path(r"C:\Tools\pi.exe"), run=run) == {
        "found": True, "path": r"C:\Tools\pi.exe", "version": None, "reason": "version_probe_failed",
    }


def test_detect_requires_a_callable_which():
    with pytest.raises(ValueError, match="callable"):
        pa.detect(which=None)  # type: ignore[arg-type]


# -------------------------------------------------------------------------------------------------------- manifest


def test_manifest_loads_as_json_is_unqualified_and_pins_the_upstream_version():
    manifest = json.loads((Path(__file__).resolve().parents[1] / "config" / "adapters" / "pi.json")
                          .read_text(encoding="utf-8"))
    assert manifest["schema"] == "nexus.exec-capabilities/1"
    assert manifest["qualified"] is False
    assert manifest["harness"]["id"] == "pi"
    assert manifest["harness"]["tag"] == "v1.8.0"
    assert manifest["harness"]["commit"] == "867444aa64f64a5dd69efe74a620530fa5fd37ea"
    assert manifest["invocation"]["prompt"] == "stdin"
    assert manifest["invocation"]["prompt_flag"] is None
    assert "--yolo" in manifest["invocation"]["forbidden_flags"]
    assert "--dangerously-skip-permissions" in manifest["invocation"]["forbidden_flags"]
    for name in pa.COMMON_CREDENTIAL_ENV:
        assert name in manifest["environment"]["strip"]
    assert "DEEPSEEK_API_KEY" in manifest["environment"]["strip"]


def test_manifest_environment_strip_matches_the_adapter_constant():
    manifest = json.loads((Path(__file__).resolve().parents[1] / "config" / "adapters" / "pi.json")
                          .read_text(encoding="utf-8"))
    assert set(manifest["environment"]["strip"]) == set(pa.CREDENTIAL_ENV) | {
        "AWS_CONTAINER_CREDENTIALS_*",
    }
