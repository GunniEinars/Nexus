"""Tests for ``acp_policy.workspace_policy`` (R11A / D95 §2).

Every allow path is exercised next to every refusal (D26): reads and writes inside the workspace, relative and
absolute paths, commands with a working directory, and a symlink/junction that stays inside; then traversal,
absolute paths elsewhere, UNC, device and alternate-data-stream forms, reserved device names, escaping links,
missing/outside working directories, network and unknown kinds, and missing allow-once/reject-once options.

The workspace is a temporary directory. A real symlink or junction is created where the OS permits it; when the
OS refuses (Windows without Developer Mode and without junction support), the test is skipped with the reason.
No process is launched except ``cmd /c mklink /J`` as a fallback, which exits by itself. No provider, network or
paid session is involved.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import acp_policy

OPTIONS = [
    {"optionId": "allow-once", "kind": "allow_once"},
    {"optionId": "allow-always", "kind": "allow_always"},
    {"optionId": "reject-once", "kind": "reject_once"},
    {"optionId": "reject-always", "kind": "reject_always"},
]

WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt", reason="Windows path semantics")


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "workspace"
    root.mkdir()
    return root


def _request(kind: str | None, *, locations=None, raw=None, content=None, options=None,
             tool_call_extra=None) -> dict:
    tool_call: dict = {"toolCallId": "call-1"}
    if kind is not None:
        tool_call["kind"] = kind
    if locations is not None:
        tool_call["locations"] = [{"path": value} for value in locations]
    if raw is not None:
        tool_call["rawInput"] = raw
    if content is not None:
        tool_call["content"] = content
    if tool_call_extra:
        tool_call.update(tool_call_extra)
    return {
        "sessionId": "stub-session-1",
        "toolCall": tool_call,
        "options": OPTIONS if options is None else options,
    }


def _run(workspace: Path, request) -> tuple[object, dict]:
    records: list[dict] = []
    policy = acp_policy.workspace_policy(str(workspace), records.append)
    selected = policy(request)
    assert len(records) == 1, "every decision must call audit exactly once"
    return selected, records[0]


def _assert_allow(workspace: Path, request, *, reason: str, paths: int, tool_kind: str) -> object:
    selected, record = _run(workspace, request)
    assert selected == "allow-once"
    assert record == {"kind": "acp.permission", "decision": "allow", "tool_kind": tool_kind,
                      "reason": reason, "paths": paths}
    return selected


def _assert_deny(workspace: Path, request, *, reason: str, paths: int, tool_kind: str) -> object:
    selected, record = _run(workspace, request)
    assert selected == "reject-once"
    assert record == {"kind": "acp.permission", "decision": "deny", "tool_kind": tool_kind,
                      "reason": reason, "paths": paths}
    return selected


def _make_link(link: Path, target: Path) -> str:
    """Create a directory symlink, falling back to a junction; skip when the OS refuses both."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError) as exc:
        if os.name == "nt":
            try:  # stdlib junction: needs no privilege and no shell (%ComSpec% may be unset)
                import _winapi
                _winapi.CreateJunction(str(target), str(link))
                return "junction"
            except OSError as jexc:
                pytest.skip(f"OS refused both a symlink ({exc}) and a junction ({jexc})")
        pytest.skip(f"OS refused a directory symlink: {exc}")


# ------------------------------------------------------------------------------------------------ allow cases


def test_read_relative_path_inside_is_allowed(workspace):
    _assert_allow(workspace, _request("read", locations=["notes.txt"]),
                  reason="inside_workspace", paths=1, tool_kind="read")


def test_read_absolute_path_inside_is_allowed(workspace):
    target = workspace / "sub" / "notes.txt"
    _assert_allow(workspace, _request("read", locations=[str(target)]),
                  reason="inside_workspace", paths=1, tool_kind="read")


def test_edit_raw_input_path_inside_is_allowed(workspace):
    _assert_allow(workspace, _request("edit", raw={"file_path": "src/new.py"}),
                  reason="inside_workspace", paths=1, tool_kind="edit")


def test_diff_content_path_inside_is_allowed(workspace):
    _assert_allow(workspace,
                  _request("edit", content=[{"type": "diff", "path": "src/changed.py"}]),
                  reason="inside_workspace", paths=1, tool_kind="edit")


def test_every_path_must_be_inside_but_multiple_inside_paths_are_allowed(workspace):
    _assert_allow(workspace, _request("edit", raw={"paths": ["a.py", "sub/b.py"]}),
                  reason="inside_workspace", paths=2, tool_kind="edit")


def test_duplicate_path_from_locations_and_raw_input_is_counted_once(workspace):
    _assert_allow(workspace, _request("edit", locations=["a.py"], raw={"path": "a.py"}),
                  reason="inside_workspace", paths=1, tool_kind="edit")


def test_parent_component_that_stays_inside_is_allowed(workspace):
    _assert_allow(workspace, _request("read", locations=["sub/../notes.txt"]),
                  reason="inside_workspace", paths=1, tool_kind="read")


@WINDOWS_ONLY
def test_device_path_that_resolves_inside_is_allowed(workspace):
    target = "\\\\?\\" + str(workspace / "notes.txt")
    _assert_allow(workspace, _request("read", locations=[target]),
                  reason="inside_workspace", paths=1, tool_kind="read")


def test_command_with_relative_working_directory_is_allowed(workspace):
    _assert_allow(workspace, _request("execute", raw={"command": "pytest", "cwd": "."}),
                  reason="cwd_inside_workspace", paths=1, tool_kind="execute")


def test_command_with_absolute_working_directory_inside_is_allowed(workspace):
    _assert_allow(workspace,
                  _request("execute", raw={"command": "pytest", "workdir": str(workspace / "sub")}),
                  reason="cwd_inside_workspace", paths=1, tool_kind="execute")


def test_command_working_directory_on_tool_call_is_allowed(workspace):
    _assert_allow(workspace,
                  _request("execute", raw={"command": "pytest"}, tool_call_extra={"cwd": str(workspace)}),
                  reason="cwd_inside_workspace", paths=1, tool_kind="execute")


def test_symlink_that_stays_inside_is_allowed(workspace):
    real = workspace / "real"
    real.mkdir()
    link = workspace / "alias"
    _make_link(link, real)
    _assert_allow(workspace, _request("read", locations=["alias/notes.txt"]),
                  reason="inside_workspace", paths=1, tool_kind="read")


# ------------------------------------------------------------------------------------------------- deny: paths


def test_parent_traversal_outside_is_denied(workspace):
    _assert_deny(workspace, _request("read", locations=["../outside.txt"]),
                 reason="traversal", paths=1, tool_kind="read")


def test_absolute_path_elsewhere_is_denied(workspace, tmp_path):
    _assert_deny(workspace, _request("edit", locations=[str(tmp_path / "outside.txt")]),
                 reason="outside_workspace", paths=1, tool_kind="edit")


def test_one_path_outside_denies_the_whole_request(workspace, tmp_path):
    _assert_deny(workspace,
                 _request("edit", raw={"paths": ["a.py", str(tmp_path / "outside.py")]}),
                 reason="outside_workspace", paths=2, tool_kind="edit")


def test_clearly_path_shaped_value_under_an_unknown_key_is_denied(workspace, tmp_path):
    _assert_deny(workspace,
                 _request("read", locations=["notes.txt"], raw={"mystery": str(tmp_path / "outside.txt")}),
                 reason="outside_workspace", paths=2, tool_kind="read")


def test_absolute_looking_text_is_not_treated_as_a_path(workspace):
    _assert_allow(workspace,
                  _request("edit", locations=["a.py"],
                           raw={"newString": r"C:\Windows\System32\not-a-path", "oldString": "../x"}),
                  reason="inside_workspace", paths=1, tool_kind="edit")


def test_unc_path_is_denied_without_touching_the_network(workspace):
    _assert_deny(workspace, _request("read", locations=[r"\\server\share\notes.txt"]),
                 reason="unc_path", paths=1, tool_kind="read")


@WINDOWS_ONLY
def test_device_path_outside_is_denied(workspace):
    outside = os.path.splitdrive(str(workspace))[0] + r"\Windows\System32\evil.txt"
    _assert_deny(workspace, _request("edit", locations=["\\\\.\\" + outside]),
                 reason="device_path", paths=1, tool_kind="edit")


@WINDOWS_ONLY
def test_device_path_without_a_file_path_is_denied(workspace):
    _assert_deny(workspace, _request("read", locations=["\\\\.\\PhysicalDrive0"]),
                 reason="device_path", paths=1, tool_kind="read")


@WINDOWS_ONLY
def test_alternate_data_stream_is_denied(workspace):
    _assert_deny(workspace, _request("edit", locations=["notes.txt:hidden"]),
                 reason="ads", paths=1, tool_kind="edit")


@WINDOWS_ONLY
@pytest.mark.parametrize("name", ["CON", "NUL", "COM1", "LPT9", "CONIN$", "CONOUT$", "con.txt", "NUL "])
def test_reserved_device_names_are_denied(workspace, name):
    _assert_deny(workspace, _request("edit", locations=[f"sub/{name}"]),
                 reason="reserved_name", paths=1, tool_kind="edit")


@WINDOWS_ONLY
def test_drive_relative_path_is_denied(workspace):
    _assert_deny(workspace, _request("read", locations=["C:notes.txt"]),
                 reason="drive_relative", paths=1, tool_kind="read")


def test_symlink_target_leaving_the_workspace_is_denied(workspace, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = workspace / "escape"
    _make_link(link, outside)
    _assert_deny(workspace, _request("edit", locations=["escape/secret.txt"]),
                 reason="symlink_escape", paths=1, tool_kind="edit")


def test_missing_path_is_denied(workspace):
    _assert_deny(workspace, _request("read", raw={"query": "nothing path-like"}),
                 reason="missing_path", paths=0, tool_kind="read")


@pytest.mark.parametrize("value", ["", "a\x00b", 123, None])
def test_invalid_path_values_are_denied(workspace, value):
    request = _request("read")
    request["toolCall"]["locations"] = [{"path": value}]
    _assert_deny(workspace, request, reason="invalid_path", paths=1, tool_kind="read")


def test_every_invalid_path_value_is_counted(workspace):
    request = _request("read", locations=[None, 123])
    _assert_deny(workspace, request, reason="invalid_path", paths=2, tool_kind="read")


# ----------------------------------------------------------------------------------------------- deny: commands


def test_command_without_a_working_directory_is_denied(workspace):
    _assert_deny(workspace, _request("execute", raw={"command": "pytest"}),
                 reason="missing_cwd", paths=0, tool_kind="execute")


def test_command_without_a_working_directory_runs_in_the_session_workspace_when_enabled(workspace):
    """D111: ACP dispatch creates the session with cwd = workspace, so a cwd-less command runs there."""
    records = []
    policy = acp_policy.workspace_policy(str(workspace), records.append, session_cwd_default=True)
    req = _request("execute", raw={"command": "pytest"})
    assert policy(req) == "allow-once"
    assert records[-1]["decision"] == "allow" and records[-1]["reason"] == "cwd_session_workspace"
    outside = _request("execute", raw={"command": "pytest", "cwd": str(workspace.parent)})
    assert policy(outside) == "reject-once"                         # an explicit outside cwd is still denied


def test_command_with_working_directory_outside_is_denied(workspace, tmp_path):
    _assert_deny(workspace, _request("execute", raw={"command": "pytest", "cwd": str(tmp_path)}),
                 reason="outside_workspace", paths=1, tool_kind="execute")


def test_command_with_traversal_working_directory_is_denied(workspace):
    _assert_deny(workspace, _request("execute", raw={"command": "pytest", "cwd": "../outside"}),
                 reason="traversal", paths=1, tool_kind="execute")


def test_command_with_ambiguous_working_directories_is_denied(workspace):
    _assert_deny(workspace, _request("execute", raw={"command": "pytest", "cwd": ".", "workdir": ".."}),
                 reason="ambiguous_cwd", paths=2, tool_kind="execute")


def test_command_with_invalid_working_directory_is_denied(workspace):
    _assert_deny(workspace, _request("execute", raw={"command": "pytest", "cwd": None}),
                 reason="invalid_cwd", paths=1, tool_kind="execute")


# ------------------------------------------------------------------------------------------------- deny: kinds


def test_fetch_kind_is_denied(workspace):
    _assert_deny(workspace, _request("fetch", raw={"url": "https://example.invalid"}),
                 reason="network_kind", paths=0, tool_kind="fetch")


@pytest.mark.parametrize("kind", ["delete", "move", "search", "think", "switch_mode", "other"])
def test_known_but_unlisted_kinds_are_denied(workspace, kind):
    _assert_deny(workspace, _request(kind, locations=["notes.txt"]),
                 reason="kind_not_allowed", paths=0, tool_kind=kind)


@pytest.mark.parametrize("kind,expected", [
    ("teleport", "teleport"),
    ("read/write", "unknown"),
    ("", "unknown"),
    (None, "unknown"),
])
def test_unknown_kinds_are_denied(workspace, kind, expected):
    _assert_deny(workspace, _request(kind, locations=["notes.txt"]),
                 reason="unknown_kind", paths=0, tool_kind=expected)


def test_missing_tool_call_is_denied(workspace):
    _assert_deny(workspace, {"sessionId": "s", "options": OPTIONS},
                 reason="invalid_request", paths=0, tool_kind="unknown")


def test_non_mapping_request_is_denied(workspace):
    selected, record = _run(workspace, "not a request")
    assert selected is None  # no options can be read from a non-mapping request
    assert record == {"kind": "acp.permission", "decision": "deny", "tool_kind": "unknown",
                      "reason": "invalid_request", "paths": 0}


def test_missing_workspace_denies_every_request(tmp_path):
    _assert_deny(tmp_path / "does-not-exist", _request("read", locations=["notes.txt"]),
                 reason="workspace_missing", paths=0, tool_kind="read")


# --------------------------------------------------------------------------------------------------- options


def test_allow_selects_allow_once_over_allow_always(workspace):
    options = [
        {"optionId": "always", "kind": "allow_always"},
        {"optionId": "once", "kind": "allow_once"},
        {"optionId": "reject", "kind": "reject_once"},
    ]
    selected, record = _run(workspace, _request("read", locations=["notes.txt"], options=options))
    assert selected == "once"
    assert record["decision"] == "allow"
    assert record["reason"] == "inside_workspace"


def test_allow_without_allow_once_is_denied(workspace):
    options = [
        {"optionId": "always", "kind": "allow_always"},
        {"optionId": "reject", "kind": "reject_once"},
    ]
    selected, record = _run(workspace, _request("read", locations=["notes.txt"], options=options))
    assert selected == "reject"
    assert record["decision"] == "deny"
    assert record["reason"] == "no_allow_option"


def test_allow_with_only_always_options_returns_none(workspace):
    options = [
        {"optionId": "always", "kind": "allow_always"},
        {"optionId": "never", "kind": "reject_always"},
    ]
    selected, record = _run(workspace, _request("read", locations=["notes.txt"], options=options))
    assert selected is None  # never select an "always" option; the client then cancels or rejects
    assert record["decision"] == "deny"
    assert record["reason"] == "no_allow_option"


def test_deny_selects_reject_once_not_reject_always(workspace):
    options = [
        {"optionId": "always-reject", "kind": "reject_always"},
        {"optionId": "allow", "kind": "allow_once"},
        {"optionId": "once-reject", "kind": "reject_once"},
    ]
    selected, record = _run(workspace, _request("read", locations=["../outside"], options=options))
    assert selected == "once-reject"
    assert record["decision"] == "deny"


def test_deny_with_only_always_reject_returns_none(workspace):
    options = [{"optionId": "never", "kind": "reject_always"}]
    selected, record = _run(workspace, _request("read", locations=["../outside"], options=options))
    assert selected is None
    assert record["decision"] == "deny"


def test_missing_options_denies_an_allowed_path(workspace):
    request = _request("read", locations=["notes.txt"])
    request.pop("options")
    selected, record = _run(workspace, request)
    assert selected is None
    assert record["decision"] == "deny"
    assert record["reason"] == "no_allow_option"


# --------------------------------------------------------------------------------------------------- audit


def test_audit_record_is_content_free(workspace):
    secret = "TOP-SECRET-PATH-NAME"
    request = _request("read", raw={"file_path": str(workspace / secret),
                                    "command": "echo TOP-SECRET-COMMAND"})
    selected, record = _run(workspace, request)
    assert selected == "allow-once"
    assert set(record) == {"kind", "decision", "tool_kind", "reason", "paths"}
    rendered = json.dumps(record)
    assert secret not in rendered
    assert "TOP-SECRET" not in rendered
    assert str(workspace) not in rendered
    assert "echo" not in rendered


def test_workspace_argument_must_be_a_non_empty_path(tmp_path):
    for bad in ["", None, 123, "a\x00b"]:
        with pytest.raises(ValueError):
            acp_policy.workspace_policy(bad, lambda record: None)  # type: ignore[arg-type]


def test_policy_works_with_the_deny_all_call_signature(workspace):
    """The returned callable takes exactly the request dict ``acp.AcpClient`` passes (D26)."""
    policy = acp_policy.workspace_policy(str(workspace), lambda record: None)
    request = _request("read", locations=["notes.txt"])
    assert policy(request) == "allow-once"
    assert callable(policy)
