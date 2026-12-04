"""Claude Code 2.1.336 stream-json normalizer: fixture kind sequences, payload mapping, leak safety."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import contracts
import normalize_claude

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "providers"
RUN = "claude_2.1.336_run.jsonl"
MAX_TURNS = "claude_2.1.336_max_turns.jsonl"
TOOL_PROGRESS = "claude_2.1.336_tool_progress.jsonl"


def make_ctx(model: str | None = None) -> contracts.RunContext:
    return contracts.RunContext(
        project_id="p1", task_id="T1", attempt=1, run_id="T1-1",
        provider="claude", model=model, actor_role="principal", log_name="claude.jsonl",
    )


def lines(name: str) -> list[dict]:
    raw = (FIXTURES / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in raw if line.strip()]


def run_file(name: str, ctx: contracts.RunContext | None = None) -> tuple[list[dict], contracts.RunContext]:
    ctx = ctx or make_ctx()
    events: list[dict] = []
    for line_no, obj in enumerate(lines(name), start=1):
        events.extend(normalize_claude.normalize(obj, line_no, ctx))
    return events, ctx


def kinds(events: list[dict]) -> list[str]:
    return [e["kind"] for e in events]


def only(events: list[dict], kind: str) -> dict:
    found = [e for e in events if e["kind"] == kind]
    assert len(found) == 1, f"expected exactly one {kind}, got {len(found)}"
    return found[0]


EXPECTED = {
    RUN: [
        "session.started", "tool.started", "resource.observed", "tool.completed", "message.final",
        "session.ended", "usage.observed",
    ],
    MAX_TURNS: [
        "session.started", "tool.started", "resource.observed", "tool.completed", "reasoning.observed",
        "tool.started", "tool.completed", "session.ended", "usage.observed", "error.provider",
    ],
}


@pytest.mark.parametrize("name", [RUN, MAX_TURNS])
def test_fixture_kind_sequence_and_contract(name):
    events, ctx = run_file(name)
    assert kinds(events) == EXPECTED[name]
    for event in events:
        assert contracts.validate(event) == [], event
    keys = [e["idempotency_key"] for e in events]
    assert len(set(keys)) == len(keys)
    first = lines(name)[0]
    assert isinstance(ctx.session_id, str) and ctx.session_id
    assert ctx.session_id == first["session_id"]
    started = next(i for i, e in enumerate(events) if e["kind"] == "session.started")
    assert all(e["provider"]["model"] == "claude-opus-5-5" for e in events[started:])
    assert all(e["provider"]["session_id"] == ctx.session_id for e in events)


def test_run_fixture_payloads():
    events, _ = run_file(RUN)
    started = only(events, "session.started")
    assert started["payload"] == {
        "model": "claude-opus-5-5",
        "api_key_source": "none",
        "permission_mode": "acceptEdits",
        "mcp_server_count": 0,
        "tool_count": 3,
    }

    tool_started = only(events, "tool.started")
    assert tool_started["payload"]["tool"] == "Bash"
    assert tool_started["payload"]["call_id"] == "toolu_01LYLPHP5Ube9WBaayGUzzRa"
    # tool input is never copied
    assert "printf" not in json.dumps(tool_started)

    completed = only(events, "tool.completed")
    assert completed["payload"] == {
        "tool": "Bash", "call_id": "toolu_01LYLPHP5Ube9WBaayGUzzRa", "status": "completed",
    }

    ended = only(events, "session.ended")
    assert ended["payload"] == {"reason": "success", "is_error": False, "num_turns": 2}

    usage = only(events, "usage.observed")["payload"]
    assert usage["cost_basis"] == "estimated_subscription"
    assert usage["cost"] == pytest.approx(0.1658288)
    assert usage["currency"] == "USD"
    assert usage["input_tokens"] == 4
    assert usage["output_tokens"] == 167
    assert usage["cache_read_tokens"] == 54924
    assert usage["cache_write_tokens"] == 18936
    assert usage["reasoning_tokens"] == 0

    text = only(events, "message.final")
    assert text["payload"] == {"role": "assistant", "chars": 24}
    assert text["content"] == "d60f2e2 probe: principal"


def test_max_turns_result_and_error():
    events, _ = run_file(MAX_TURNS)
    ended = only(events, "session.ended")
    assert ended["payload"]["reason"] == "error_max_turns"
    result_line = lines(MAX_TURNS)[-1]
    assert ended["payload"]["is_error"] is result_line["is_error"]
    has_error = result_line["is_error"] is True
    assert bool([e for e in events if e["kind"] == "error.provider"]) is has_error
    if has_error:
        assert only(events, "error.provider")["payload"] == {"category": "error_max_turns"}


def test_tool_result_error_and_result_error_event():
    ctx = make_ctx()
    started = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "call-1", "name": "Bash"}]}},
        1, ctx,
    )
    assert kinds(started) == ["tool.started"]
    result = normalize_claude.normalize(
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "call-1", "is_error": True, "content": "SECRET-TOOL-OUTPUT"},
        ]}},
        2, ctx,
    )
    assert kinds(result) == ["tool.completed"]
    assert result[0]["payload"] == {"tool": "Bash", "call_id": "call-1", "status": "error"}
    assert "SECRET-TOOL-OUTPUT" not in json.dumps(result[0])

    ended = normalize_claude.normalize(
        {"type": "result", "subtype": "error_during_execution", "is_error": True, "usage": {}}, 3, ctx,
    )
    assert kinds(ended) == ["session.ended", "usage.observed", "error.provider"]
    assert ended[2]["payload"] == {"category": "error_during_execution"}
    for event in ended:
        assert contracts.validate(event) == []


def test_thinking_without_text_has_zero_chars_and_no_content():
    events = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": [{"type": "thinking", "signature": "sig"}]}}, 1, make_ctx(),
    )
    assert kinds(events) == ["reasoning.observed"]
    assert events[0]["payload"] == {"chars": 0}
    assert events[0]["content"] is None


def test_unknown_top_level_type():
    events = normalize_claude.normalize({"type": "mystery", "alpha": 1, "beta": 2}, 1, make_ctx())
    assert kinds(events) == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "mystery", "keys": ["alpha", "beta", "type"]}
    assert contracts.validate(events[0]) == []


def test_missing_top_level_type():
    events = normalize_claude.normalize({"alpha": 1}, 1, make_ctx())
    assert events[0]["payload"] == {"provider_type": "missing", "keys": ["alpha"]}


def test_unknown_block_type():
    events = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": [{"type": "image", "source": "x", "id": "y"}]}}, 1, make_ctx(),
    )
    assert kinds(events) == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "assistant.image", "keys": ["id", "source", "type"]}


@pytest.mark.parametrize("obj,type_name", [
    (42, "int"), (None, "NoneType"), ("text", "str"), ([1, 2], "list"), (True, "bool"),
])
def test_non_dict_object_never_raises(obj, type_name):
    events = normalize_claude.normalize(obj, 1, make_ctx())
    assert kinds(events) == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": type_name}
    assert contracts.validate(events[0]) == []


def test_assistant_message_shapes():
    ctx = make_ctx()
    assert normalize_claude.normalize({"type": "assistant"}, 1, ctx) == []
    assert normalize_claude.normalize({"type": "assistant", "message": {}}, 2, ctx) == []
    string_content = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": "hello"}}, 3, ctx,
    )
    assert kinds(string_content) == ["message.final"]
    assert string_content[0]["content"] == "hello"
    assert string_content[0]["payload"]["chars"] == 5
    # non-dict blocks are skipped, dict blocks still map
    mixed = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": ["junk", {"type": "text", "text": "ok"}]}}, 4, ctx,
    )
    assert kinds(mixed) == ["message.final"]


def test_user_message_shapes_produce_no_events():
    ctx = make_ctx()
    assert normalize_claude.normalize({"type": "user", "message": {"content": "plain"}}, 1, ctx) == []
    assert normalize_claude.normalize({"type": "user", "message": {}}, 2, ctx) == []
    assert normalize_claude.normalize({"type": "user"}, 3, ctx) == []
    other = normalize_claude.normalize(
        {"type": "user", "message": {"content": [{"type": "text", "text": "ignored"}]}}, 4, ctx,
    )
    assert other == []


def test_other_system_subtype_is_ignored():
    events = normalize_claude.normalize({"type": "system", "subtype": "permission_denied"}, 1, make_ctx())
    assert events == []


def test_result_before_init_has_unknown_cost_basis():
    events = normalize_claude.normalize(
        {"type": "result", "subtype": "success", "is_error": False, "usage": {}}, 1, make_ctx(),
    )
    assert kinds(events) == ["session.ended", "usage.observed"]
    assert events[1]["payload"] == {"cost_basis": "unknown"}


def test_api_key_source_uses_provider_reported():
    ctx = make_ctx()
    init = normalize_claude.normalize(
        {"type": "system", "subtype": "init", "session_id": "sess-fake", "model": "claude-test",
         "apiKeySource": "ANTHROPIC_API_KEY"},
        1, ctx,
    )
    assert kinds(init) == ["session.started"]
    assert init[0]["payload"]["api_key_source"] == "ANTHROPIC_API_KEY"
    result = normalize_claude.normalize(
        {"type": "result", "subtype": "success", "is_error": False, "usage": {}}, 2, ctx,
    )
    assert only(result, "usage.observed")["payload"] == {"cost_basis": "provider_reported"}


def test_long_text_content_is_truncated():
    big = "x" * 200_000
    events = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": [{"type": "text", "text": big}]}}, 1, make_ctx(),
    )
    assert len(events[0]["content"]) == contracts.MAX_CONTENT_CHARS
    assert events[0]["payload"]["chars"] == 200_000
    assert contracts.validate(events[0]) == []


def test_observed_at_is_normalized_and_bad_value_falls_back():
    events = normalize_claude.normalize(
        {"type": "assistant", "timestamp": "2026-12-04T11:16:31.950Z",
         "message": {"content": [{"type": "text", "text": "hi"}]}},
        1, make_ctx(),
    )
    assert events[0]["observed_at_utc"] == "2026-12-04T11:16:31.950Z"
    bad = normalize_claude.normalize(
        {"type": "assistant", "timestamp": "not-a-time",
         "message": {"content": [{"type": "text", "text": "hi"}]}},
        2, make_ctx(),
    )
    # contracts filled it because the provider value was unusable
    assert bad[0]["observed_at_utc"].endswith("Z")


def test_rate_limit_status_keys_only():
    events = normalize_claude.normalize(
        {"type": "rate_limit_event", "uuid": "u-1", "session_id": "s-1",
         "status": "allowed", "rateLimitType": "five_hour", "resetsAt": "2026-12-04T12:00:00Z",
         "nested": {"secret": "x"}},
        1, make_ctx(),
    )
    assert kinds(events) == ["resource.observed"]
    assert events[0]["payload"] == {
        "resource": "rate_limit", "status": "allowed", "rateLimitType": "five_hour",
        "resetsAt": "2026-12-04T12:00:00Z",
    }
    dump = json.dumps(events[0])
    assert "u-1" not in dump
    assert "s-1" not in json.dumps(events[0]["payload"])
    assert "secret" not in json.dumps(events[0]["payload"])
    # session_id is legitimate envelope metadata from the line, never payload content
    assert events[0]["provider"]["session_id"] == "s-1"


def test_no_tool_input_result_or_cwd_leaks():
    """Forged fixture strings (commands, tool output, cwd) never appear except allowed assistant text."""
    for name in (RUN, MAX_TURNS):
        objs = lines(name)
        events, _ = run_file(name)
        dumps = "\n".join(json.dumps(event) for event in events)
        allowed_text = ""
        forbidden: set[str] = {"C:/synthetic/repo"}
        for obj in objs:
            if obj.get("type") == "assistant":
                content = (obj.get("message") or {}).get("content")
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "text":
                        allowed_text += block.get("text") or ""
        for obj in objs:
            if obj.get("type") == "assistant":
                content = (obj.get("message") or {}).get("content")
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        command = (block.get("input") or {}).get("command")
                        if isinstance(command, str):
                            forbidden.add(command)
            if obj.get("type") == "user":
                content = (obj.get("message") or {}).get("content")
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict) or block.get("type") != "tool_result":
                        continue
                    value = block.get("content")
                    if isinstance(value, str) and value not in allowed_text:
                        forbidden.add(value)
                tool_result = obj.get("tool_use_result")
                if isinstance(tool_result, dict):
                    for value in tool_result.values():
                        if isinstance(value, str) and value and value not in allowed_text:
                            forbidden.add(value)
        if name == RUN:
            assert allowed_text  # the run fixture legitimately carries assistant text
        for secret in forbidden:
            assert secret not in dumps, f"leaked {secret!r} from {name}"


def test_assistant_text_is_the_only_visible_content():
    events, _ = run_file(RUN)
    contents = [e["content"] for e in events if e["content"] is not None]
    assert contents == ["d60f2e2 probe: principal"]


# ------------------------------------------------------------------------------------------------------------
# Correction 1: oversized provider strings/key sets never raise and stay within the payload limits.
# ------------------------------------------------------------------------------------------------------------

BIG = "B" * 10_000


def _many_keys(count: int = 400, width: int = 146) -> dict:
    return {"type": "x", **{f"{i:04d}-" + "k" * width: i for i in range(count)}}


OVERLONG_CASES = {
    "unknown_type": {"type": BIG},
    "unknown_keys": _many_keys(),
    "unknown_block_type": {"type": "assistant", "message": {"content": [{"type": BIG}]}},
    "big_tool_name": {"type": "assistant",
                      "message": {"content": [{"type": "tool_use", "name": BIG, "id": "a"}]}},
    "big_model": {"type": "system", "subtype": "init", "model": BIG},
    "big_init_strings": {"type": "system", "subtype": "init", "model": BIG,
                         "permissionMode": BIG, "apiKeySource": BIG},
    "big_rate_limit": {"type": "rate_limit_event", "status": BIG},
    "big_result": {"type": "result", "subtype": BIG, "is_error": True},
}


def _payload_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _payload_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _payload_strings(item)


def _assert_within_limits(event):
    assert contracts.validate(event) == [], event
    payload = event["payload"]
    size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    assert size <= contracts.MAX_PAYLOAD_BYTES, (size, event)
    for text in _payload_strings(payload):
        assert len(text) <= normalize_claude.MAX_STRING_CHARS, text
    keys = payload.get("keys")
    if isinstance(keys, list):
        assert len(keys) <= normalize_claude.MAX_KEYS


@pytest.mark.parametrize("name", sorted(OVERLONG_CASES))
def test_oversized_provider_strings_are_clipped_without_raising(name):
    obj = OVERLONG_CASES[name]
    ctx = make_ctx()
    events = normalize_claude.normalize(obj, 1, ctx)  # must not raise
    assert events, name
    for event in events:
        _assert_within_limits(event)
        if event["provider"] is not None:
            assert len(event["provider"]["model"] or "") <= normalize_claude.MAX_STRING_CHARS

    cap = normalize_claude.MAX_STRING_CHARS
    if name == "unknown_type":
        assert kinds(events) == ["provider.unknown"]
        assert len(events[0]["payload"]["provider_type"]) == cap
    elif name == "unknown_keys":
        assert kinds(events) == ["provider.unknown"]
        assert len(events[0]["payload"]["keys"]) <= normalize_claude.MAX_KEYS
    elif name == "unknown_block_type":
        assert kinds(events) == ["provider.unknown"]
        assert events[0]["payload"]["provider_type"].startswith("assistant.")
        assert len(events[0]["payload"]["provider_type"]) == cap
    elif name == "big_tool_name":
        assert kinds(events) == ["tool.started"]
        assert len(events[0]["payload"]["tool"]) == cap
        assert ctx.claude_tools["a"] == events[0]["payload"]["tool"]
    elif name in ("big_model", "big_init_strings"):
        assert kinds(events) == ["session.started"]
        payload = events[0]["payload"]
        assert len(payload["model"]) == cap and ctx.model == payload["model"]
        if name == "big_init_strings":
            assert len(payload["permission_mode"]) == cap
            assert len(payload["api_key_source"]) == cap
            assert ctx.api_key_source == payload["api_key_source"]
    elif name == "big_rate_limit":
        assert kinds(events) == ["resource.observed"]
        assert len(events[0]["payload"]["status"]) == cap
    elif name == "big_result":
        assert kinds(events) == ["session.ended", "usage.observed", "error.provider"]
        assert len(events[0]["payload"]["reason"]) == cap
        assert events[2]["payload"]["category"] == events[0]["payload"]["reason"]


def test_unknown_key_list_is_byte_bounded_even_with_max_length_keys():
    obj = {"type": "x", **{f"{i:04d}-" + "k" * 300: i for i in range(400)}}
    events = normalize_claude.normalize(obj, 1, make_ctx())
    payload = events[0]["payload"]
    assert len(payload["keys"]) <= normalize_claude.MAX_KEYS
    assert len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) <= contracts.MAX_PAYLOAD_BYTES
    assert all(len(key) <= normalize_claude.MAX_STRING_CHARS for key in payload["keys"])


class _FailingEventCtx(contracts.RunContext):
    """Context whose first ``message.final`` envelope construction fails (safety-net test only)."""

    def event(self, kind, line_no, payload=None, **kw):
        if kind == "message.final":
            raise ValueError("synthetic envelope failure")
        return super().event(kind, line_no, payload, **kw)


def test_envelope_failure_degrades_to_provider_unknown_with_contiguous_subs():
    ctx = _FailingEventCtx("p1", "T1", 1, "T1-1", "claude", None, "principal", "claude.jsonl")
    events = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": [
            {"type": "text", "text": "hi"},
            {"type": "tool_use", "name": "Bash", "id": "c1"},
        ]}},
        1, ctx,
    )
    assert kinds(events) == ["provider.unknown", "tool.started"]
    assert events[0]["payload"] == {"provider_type": "invalid:message.final"}
    assert [e["idempotency_key"] for e in events] == ["T1-1:1:0", "T1-1:1:1"]
    for event in events:
        assert contracts.validate(event) == []


# ------------------------------------------------------------------------------------------------------------
# P5: Claude ``tool_progress`` (long-running-tool heartbeat) -> ``tool.progress``.
# ------------------------------------------------------------------------------------------------------------


def test_tool_progress_fixture_sequence_and_contract():
    events, ctx = run_file(TOOL_PROGRESS)
    assert kinds(events) == [
        "session.started", "tool.started", "tool.progress", "tool.progress",
        "tool.completed", "session.ended", "usage.observed",
    ]
    for event in events:
        assert contracts.validate(event) == [], event
    keys = [e["idempotency_key"] for e in events]
    assert len(set(keys)) == len(keys)
    first = lines(TOOL_PROGRESS)[0]
    assert ctx.session_id == first["session_id"]


def test_tool_progress_payloads():
    events, _ = run_file(TOOL_PROGRESS)
    progress = [e for e in events if e["kind"] == "tool.progress"]
    assert len(progress) == 2
    call_id = "toolu_TEST0000000000000000001"
    # numeric elapsed_time_seconds -> elapsed_s copied; tool name and call id present
    assert progress[0]["payload"] == {"tool": "Bash", "call_id": call_id, "elapsed_s": 5}
    # non-numeric elapsed_time_seconds -> elapsed_s omitted
    assert progress[1]["payload"] == {"tool": "Bash", "call_id": call_id}


def test_tool_progress_observed_at_prefers_written_at():
    first = normalize_claude.normalize(
        {"type": "tool_progress", "tool_use_id": "c1",
         "written_at": "2026-12-04T11:16:31.950Z", "timestamp": "2026-12-04T10:00:00.000Z"},
        1, make_ctx(),
    )
    assert first[0]["observed_at_utc"] == "2026-12-04T11:16:31.950Z"
    # unparseable written_at falls back to timestamp
    second = normalize_claude.normalize(
        {"type": "tool_progress", "tool_use_id": "c1",
         "written_at": "not-a-time", "timestamp": "2026-12-04T10:00:00.000Z"},
        2, make_ctx(),
    )
    assert second[0]["observed_at_utc"] == "2026-12-04T10:00:00.000Z"
    # neither present -> envelope fills a fresh UTC timestamp
    third = normalize_claude.normalize({"type": "tool_progress"}, 3, make_ctx())
    assert third[0]["observed_at_utc"].endswith("Z")


def test_tool_progress_tool_name_fallback_and_shapes():
    ctx = make_ctx()
    remembered = normalize_claude.normalize(
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "c1", "name": "Bash"}]}},
        1, ctx,
    )
    assert kinds(remembered) == ["tool.started"]

    # no tool_name -> remembered name for the call id
    fallback = normalize_claude.normalize({"type": "tool_progress", "tool_use_id": "c1"}, 2, ctx)
    assert kinds(fallback) == ["tool.progress"]
    assert fallback[0]["payload"] == {"tool": "Bash", "call_id": "c1"}

    # nothing known -> "unknown"
    nothing = normalize_claude.normalize({"type": "tool_progress", "tool_use_id": "c9"}, 3, ctx)
    assert nothing[0]["payload"] == {"tool": "unknown", "call_id": "c9"}

    # empty-string tool_name falls back to the remembered name
    empty = normalize_claude.normalize(
        {"type": "tool_progress", "tool_name": "", "tool_use_id": "c1"}, 4, ctx,
    )
    assert empty[0]["payload"] == {"tool": "Bash", "call_id": "c1"}

    # non-string tool_name falls back; non-string tool_use_id -> ""
    wrong_types = normalize_claude.normalize(
        {"type": "tool_progress", "tool_name": 123, "tool_use_id": 99}, 5, ctx,
    )
    assert wrong_types[0]["payload"] == {"tool": "unknown", "call_id": ""}

    # bool is not a numeric elapsed value
    bool_elapsed = normalize_claude.normalize(
        {"type": "tool_progress", "tool_use_id": "c1", "elapsed_time_seconds": True}, 6, ctx,
    )
    assert "elapsed_s" not in bool_elapsed[0]["payload"]

    # non-dict-safe shapes never raise
    for obj in (None, 42, "text", [1], True):
        events = normalize_claude.normalize(obj, 7, make_ctx())
        assert events and contracts.validate(events[0]) == []

    for event in (fallback, nothing, empty, wrong_types, bool_elapsed):
        assert contracts.validate(event[0]) == []


def test_tool_progress_description_marker_never_leaks():
    events, _ = run_file(TOOL_PROGRESS)
    dump = json.dumps(events)
    assert "DESC-MARKER-do-not-copy" not in dump
    for progress in (e for e in events if e["kind"] == "tool.progress"):
        payload = progress["payload"]
        assert "description" not in payload
        assert "heartbeat" not in payload
        assert "parent_tool_use_id" not in payload
        assert "written_at" not in payload
        assert progress["content"] is None


def test_tool_progress_oversized_strings_clipped():
    big = "B" * 10_000
    events = normalize_claude.normalize(
        {"type": "tool_progress", "tool_name": big, "tool_use_id": big, "elapsed_time_seconds": 1},
        1, make_ctx(),
    )
    assert kinds(events) == ["tool.progress"]
    assert contracts.validate(events[0]) == []
    payload = events[0]["payload"]
    assert len(payload["tool"]) == normalize_claude.MAX_STRING_CHARS
    assert len(payload["call_id"]) == normalize_claude.MAX_STRING_CHARS
    assert payload["elapsed_s"] == 1
