"""Unit tests for the supervisor's pure helpers: child_env() and stream_session_id().

These use literal data and tmp_path only: no processes, no real CLIs, no network.
"""
from __future__ import annotations

import json
import os

import orch


# ---------------------------------------------------------------- child_env
def test_child_env_removes_every_parent_session_var():
    """Every name in PARENT_SESSION_VARS is dropped from an explicit base mapping."""
    base = {name: f"value-{i}" for i, name in enumerate(orch.PARENT_SESSION_VARS)}
    base["KEEP_ME"] = "kept"
    env = orch.child_env(base)
    for name in orch.PARENT_SESSION_VARS:
        assert name not in env
    assert env["KEEP_ME"] == "kept"


def test_child_env_preserves_other_variables_unchanged():
    """Non-session variables keep their exact values (including empty ones)."""
    base = {"PATH": "/usr/bin", "HOME": "/home/x", "ADCC_TASK_ID": "S2", "EMPTY": ""}
    assert orch.child_env(base) == base


def test_child_env_does_not_mutate_input():
    """The caller's mapping still contains the session vars after child_env() returns."""
    base = {name: "present" for name in orch.PARENT_SESSION_VARS}
    base["KEEP_ME"] = "kept"
    before = dict(base)
    orch.child_env(base)
    assert base == before


def test_child_env_returns_independent_copy():
    """Mutating the returned env never reaches the input mapping."""
    base = {"KEEP_ME": "kept"}
    env = orch.child_env(base)
    env["KEEP_ME"] = "changed"
    env["ADDED"] = "x"
    assert base == {"KEEP_ME": "kept"}


def test_child_env_defaults_to_os_environ(monkeypatch):
    """base=None copies os.environ, still stripping every parent-session variable."""
    for name in orch.PARENT_SESSION_VARS:
        monkeypatch.setenv(name, "from-parent-session")
    monkeypatch.setenv("S2_SENTINEL", "kept")
    env = orch.child_env()
    for name in orch.PARENT_SESSION_VARS:
        assert name not in env
    assert env["S2_SENTINEL"] == "kept"
    assert env is not os.environ


# ---------------------------------------------------------------- stream_session_id
def _write_lines(path, *events) -> "object":
    """Write JSON-lines data as a real file under tmp_path and return the path."""
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    return path


def test_stream_session_id_init_only(tmp_path):
    """A stream with only an init event returns that event's session id."""
    p = _write_lines(tmp_path / "init.jsonl",
                     {"type": "system", "subtype": "init", "session_id": "sid-init"})
    assert orch.stream_session_id(p) == "sid-init"


def test_stream_session_id_result_wins_over_init(tmp_path):
    """When a result event follows the init event, the result's session id is returned."""
    p = _write_lines(tmp_path / "stream.jsonl",
                     {"type": "system", "subtype": "init", "session_id": "sid-init"},
                     {"type": "assistant", "session_id": "sid-mid"},
                     {"type": "result", "session_id": "sid-result"})
    assert orch.stream_session_id(p) == "sid-result"


def test_stream_session_id_first_result_wins(tmp_path):
    """The first result event stops the scan; a later result cannot override it."""
    p = _write_lines(tmp_path / "stream.jsonl",
                     {"type": "system", "subtype": "init", "session_id": "sid-init"},
                     {"type": "result", "session_id": "sid-result-1"},
                     {"type": "result", "session_id": "sid-result-2"})
    assert orch.stream_session_id(p) == "sid-result-1"


def test_stream_session_id_last_seen_without_result(tmp_path):
    """With no result event, the last session id seen in any event is returned."""
    p = _write_lines(tmp_path / "stream.jsonl",
                     {"type": "system", "subtype": "init", "session_id": "sid-a"},
                     {"type": "assistant", "session_id": "sid-b"})
    assert orch.stream_session_id(p) == "sid-b"


def test_stream_session_id_ignores_garbage_lines(tmp_path):
    """Invalid JSON and non-object lines are skipped; surrounding events still parse."""
    p = tmp_path / "mixed.jsonl"
    p.write_text("\n".join([
        '{"type": "system", "subtype": "init", "session_id": "sid-init"}',
        "not json at all",
        '{"truncated": ',
        '"just a string"',
        "[1, 2, 3]",
        '{"type": "assistant", "session_id": "sid-mid"}',
        '{"type": "result", "session_id": "sid-result"}',
        "",
    ]) + "\n", encoding="utf-8")
    assert orch.stream_session_id(p) == "sid-result"


def test_stream_session_id_single_json_object(tmp_path):
    """The old --output-format json shape (one object, no trailing newline) also works."""
    p = tmp_path / "single.json"
    p.write_text(json.dumps({"type": "result", "session_id": "sid-single", "result": "ok"}),
                 encoding="utf-8")
    assert orch.stream_session_id(p) == "sid-single"


def test_stream_session_id_missing_file(tmp_path):
    """A path that does not exist returns None instead of raising."""
    assert orch.stream_session_id(tmp_path / "does-not-exist.jsonl") is None


def test_stream_session_id_file_without_session_id(tmp_path):
    """Events without a session_id (and blank lines) yield None."""
    p = tmp_path / "no-session.jsonl"
    p.write_text('{"type": "system"}\n\n{"type": "result"}\n', encoding="utf-8")
    assert orch.stream_session_id(p) is None


def test_stream_session_id_non_dict_json_is_ignored(tmp_path):
    """JSON scalars/arrays are parsed but carry no dict session_id and are skipped."""
    p = tmp_path / "scalars.jsonl"
    p.write_text('"string"\n42\nnull\n[1]\n{"type": "system", "session_id": "sid-after"}\n',
                 encoding="utf-8")
    assert orch.stream_session_id(p) == "sid-after"
