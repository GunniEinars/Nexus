"""CXQ1 coverage for the Codex adapter's pure argv and environment builders."""
from __future__ import annotations

import pytest

import codex_adapter as ca


MODEL = "gpt-5-codex"
EFFORT = "medium"
WORKTREE = r"C:\work trees\wt-cxq1"
OPTIONS = [
    "codex", "exec", "--json",
    "--sandbox", "workspace-write",
    "-m", MODEL,
    "-c", "model_reasoning_effort=medium",
    "--cd", WORKTREE,
]


def test_build_argv_keeps_options_in_order_and_stdin_last():
    assert ca.build_argv(MODEL, EFFORT, WORKTREE) == OPTIONS + ["-"]


@pytest.mark.parametrize(
    "model,effort,worktree",
    [
        pytest.param(MODEL, "unknown", WORKTREE, id="invalid-effort"),
        pytest.param("gpt codex", EFFORT, WORKTREE, id="model-with-spaces"),
        pytest.param(MODEL, EFFORT, "", id="empty-worktree"),
    ],
)
def test_build_argv_rejects_invalid_inputs(model, effort, worktree):
    with pytest.raises(ValueError):
        ca.build_argv(model, effort, worktree)


def test_build_argv_places_resume_after_options_and_before_stdin():
    resume = "synthetic-thread"
    assert ca.build_argv(MODEL, EFFORT, WORKTREE, resume=resume) == OPTIONS + ["resume", resume, "-"]


def test_build_argv_rejects_invalid_resume_id():
    with pytest.raises(ValueError):
        ca.build_argv(MODEL, EFFORT, WORKTREE, resume="invalid thread")


@pytest.mark.parametrize(
    "selectors",
    [
        pytest.param(("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"), id="uppercase"),
        pytest.param(("openai_api_key", "codex_api_key", "openai_base_url"), id="lowercase"),
        pytest.param(("OpenAI_Api_Key", "Codex_Api_Key", "OpenAI_Base_Url"), id="mixed-case"),
    ],
)
def test_child_env_removes_selectors_case_insensitively_and_keeps_path(selectors):
    base_env = dict.fromkeys(selectors, "synthetic-value")
    base_env["PATH"] = r"C:\Tools"

    assert ca.child_env(base_env) == {"PATH": r"C:\Tools"}
