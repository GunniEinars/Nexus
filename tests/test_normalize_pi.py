"""Pi v1.8.0 ``--mode json`` normalizer: documentation-derived fixtures and adversarial cases."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import contracts
import normalize_pi

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "pi"
RUN_FIXTURE = FIXTURES / "pi_1.8.0_run.jsonl"
TOOLS_FIXTURE = FIXTURES / "pi_1.8.0_tools.jsonl"
FAILURES_FIXTURE = FIXTURES / "pi_1.8.0_failures.jsonl"

RUN_PER_LINE = [
    ["session.started"],
    [],  # agent_start
    [],  # turn_start
    [],  # user message_start
    [],  # user message_end
    [],  # assistant message_start
    [],  # message_update text_delta
    ["message.final", "reasoning.observed", "usage.observed"],
    ["tool.started"],
    ["tool.completed"],
    ["step.completed"],
    ["message.final", "usage.observed"],
    ["step.completed"],
    [],  # agent_end
    ["session.ended"],
]
RUN_SEQUENCE = [kind for kinds in RUN_PER_LINE for kind in kinds]

TOOLS_PER_LINE = [
    ["session.started"],
    ["tool.started"],
    ["tool.progress"],
    ["tool.completed"],
    [],  # toolResult message_end is not transcript
    [],  # queue_update
    ["provider.unknown"],
    ["message.final", "usage.observed"],
    ["step.completed"],
    [],  # agent_end
    ["session.ended"],
]
TOOLS_SEQUENCE = [kind for kinds in TOOLS_PER_LINE for kind in kinds]

FAILURES_PER_LINE = [
    ["session.started"],
    ["error.provider"],  # auto_retry_start
    ["error.provider"],  # failed auto_retry_end
    ["usage.observed", "error.provider"],  # assistant message_end stopReason error
    ["step.completed"],
    ["error.provider"],  # extension_error
    ["session.ended"],  # aborted
]
FAILURES_SEQUENCE = [kind for kinds in FAILURES_PER_LINE for kind in kinds]

BIG = "x" * 10_000


def load_lines(path: Path) -> list[dict]:
    return [json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines() if raw.strip()]


def make_ctx(log_name: str = "pi-run.jsonl") -> contracts.RunContext:
    return contracts.RunContext("p1", "T1", 1, "T1-1", "pi", "lmstudio/qwen3.5-4b", "worker", log_name)


def normalize_file(path: Path, log_name: str = "pi-run.jsonl"):
    ctx = make_ctx(log_name)
    per_line = []
    all_events = []
    for line_no, obj in enumerate(load_lines(path), start=1):
        events = normalize_pi.normalize(obj, line_no, ctx)
        per_line.append(events)
        all_events.extend(events)
    return ctx, per_line, all_events


def normalize_text(text: str):
    """The ingester pattern: malformed JSON lines are counted and skipped, valid lines are normalized."""
    ctx = make_ctx()
    malformed = 0
    events = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            malformed += 1
            continue
        events.extend(normalize_pi.normalize(obj, line_no, ctx))
    return ctx, events, malformed


def string_leaves(value) -> set[str]:
    found: set[str] = set()
    if isinstance(value, str):
        if value:
            found.add(value)
    elif isinstance(value, dict):
        for item in value.values():
            found |= string_leaves(item)
    elif isinstance(value, list):
        for item in value:
            found |= string_leaves(item)
    return found


# ----------------------------------------------------------------------------------------------- fixture mapping


@pytest.mark.parametrize(
    "path,per_line,sequence",
    [(RUN_FIXTURE, RUN_PER_LINE, RUN_SEQUENCE), (TOOLS_FIXTURE, TOOLS_PER_LINE, TOOLS_SEQUENCE),
     (FAILURES_FIXTURE, FAILURES_PER_LINE, FAILURES_SEQUENCE)],
)
def test_run_tools_and_failure_fixtures_map_in_order(path, per_line, sequence):
    ctx, events_by_line, all_events = normalize_file(path)

    assert [[event["kind"] for event in events] for events in events_by_line] == per_line
    assert [event["kind"] for event in all_events] == sequence
    assert all_events[0]["kind"] == "session.started"
    assert ctx.session_id == load_lines(path)[0]["id"]
    assert all(contracts.validate(event) == [] for event in all_events)

    keys = [event["idempotency_key"] for event in all_events]
    assert len(set(keys)) == len(keys)
    assert keys[0] == "T1-1:1:0"


def test_run_fixture_field_fidelity():
    objs = load_lines(RUN_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_pi.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    first = per_line[7]
    assert [event["kind"] for event in first] == ["message.final", "reasoning.observed", "usage.observed"]

    final = first[0]
    text = objs[7]["message"]["content"][0]["text"]
    assert final["payload"] == {"role": "assistant", "chars": len(text)}
    assert final["content"] == text
    assert final["visibility"] == "transcript"

    reasoning = first[1]
    thinking = objs[7]["message"]["content"][1]["thinking"]
    assert reasoning["payload"] == {"chars": len(thinking)}
    assert reasoning["content"] is None
    assert reasoning["visibility"] == "project_local"

    usage = first[2]
    assert usage["payload"] == {
        "cost_basis": "unknown",
        "input_tokens": 1200,
        "output_tokens": 40,
        "reasoning_tokens": 0,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
        "total_tokens": 1240,
    }
    assert "cost" not in usage["payload"] and "currency" not in usage["payload"]

    started = per_line[8][0]
    assert started["payload"] == {"tool": "bash", "call_id": "call_1", "status": "in_progress"}
    assert started["content"] is None

    completed = per_line[9][0]
    assert completed["payload"] == {
        "tool": "bash", "call_id": "call_1", "status": "completed", "duration_ms": 37,
    }
    assert completed["content"] is None

    assert per_line[10][0]["payload"] == {"reason": "toolUse"}
    final_usage = per_line[11][1]
    assert final_usage["payload"]["cache_read_tokens"] == 1200
    assert per_line[14][0]["payload"] == {"reason": "completed"}
    assert per_line[14][0]["kind"] == "session.ended"


def test_tools_fixture_field_fidelity_and_error_status():
    objs = load_lines(TOOLS_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_pi.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    assert per_line[1][0]["payload"] == {"tool": "bash", "call_id": "call_2", "status": "in_progress"}
    assert per_line[2][0]["payload"] == {"tool": "bash", "call_id": "call_2", "status": "in_progress"}
    assert per_line[3][0]["payload"] == {
        "tool": "bash", "call_id": "call_2", "status": "failed", "duration_ms": 12,
    }

    unknown = per_line[6][0]
    assert unknown["kind"] == "provider.unknown"
    assert unknown["payload"] == {"provider_type": "event.future_event", "keys": ["count", "payload", "type"]}

    assert per_line[7][0]["payload"] == {"role": "assistant", "chars": len("The command failed.")}
    assert per_line[8][0]["payload"] == {"reason": "stop"}
    assert per_line[10][0]["payload"] == {"reason": "completed"}


def test_failure_fixture_categories_and_aborted_end():
    objs = load_lines(FAILURES_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_pi.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    assert per_line[1][0]["payload"] == {"category": "retry"}
    assert per_line[1][0]["content"] == "529 overloaded"

    assert per_line[2][0]["payload"] == {"category": "retry_exhausted"}
    assert per_line[2][0]["content"] == "terminated"

    # The assistant message_end reports usage and one provider error; the error text is content, never payload.
    usage, error = per_line[3]
    assert usage["payload"]["cost_basis"] == "unknown"
    assert error["payload"] == {"category": "provider_error"}
    assert error["content"] == "provider stream ended with an error"
    assert "provider stream ended with an error" not in json.dumps(error["payload"])

    assert per_line[4][0]["payload"] == {"reason": "error"}
    assert per_line[5][0]["payload"] == {"category": "extension_error"}
    assert per_line[5][0]["content"] == "guard hook failed"
    assert per_line[6][0]["payload"] == {"reason": "aborted"}


# ------------------------------------------------------------------------------------------------------- leak test


def test_prompt_tool_arguments_and_tool_output_never_leak():
    sensitive: set[str] = set()
    for path in (RUN_FIXTURE, TOOLS_FIXTURE, FAILURES_FIXTURE):
        for obj in load_lines(path):
            if obj.get("type") == "message_end":
                message = obj.get("message", {})
                if message.get("role") == "user":
                    sensitive |= string_leaves(message.get("content"))
                elif message.get("role") == "toolResult":
                    sensitive |= string_leaves(message.get("content"))
                elif message.get("role") == "assistant":
                    for block in message.get("content", []):
                        if block.get("type") == "toolCall":
                            sensitive |= string_leaves(block.get("arguments"))
            if obj.get("type") == "tool_execution_start":
                sensitive |= string_leaves(obj.get("args"))
            if obj.get("type") == "tool_execution_update":
                sensitive |= string_leaves(obj.get("partialResult"))
            if obj.get("type") == "tool_execution_end":
                sensitive |= string_leaves(obj.get("result"))
            if obj.get("type") == "extension_error":
                sensitive.add(obj.get("extensionPath", ""))
            if obj.get("type") == "future_event":
                sensitive.add(obj.get("payload", ""))
    sensitive = {value for value in sensitive if value}
    assert "SECRET-COMPLETE-OUTPUT" in sensitive
    assert "Review this repository" in sensitive
    assert "git status --short" in sensitive

    for path in (RUN_FIXTURE, TOOLS_FIXTURE, FAILURES_FIXTURE):
        ctx = make_ctx(path.name)
        for line_no, obj in enumerate(load_lines(path), start=1):
            for event in normalize_pi.normalize(obj, line_no, ctx):
                serialized = json.dumps(event, ensure_ascii=False)
                for leaked in sensitive:
                    assert leaked not in serialized, f"{event['kind']} leaks {leaked!r}"


# --------------------------------------------------------------------------------------------------- adversarial


def test_unknown_top_level_event_reports_type_and_sorted_keys():
    events = normalize_pi.normalize({"type": "mystery.event", "zeta": 1, "alpha": 2}, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "event.mystery.event", "keys": ["alpha", "type", "zeta"]}
    assert contracts.validate(events[0]) == []


def test_missing_type_is_bounded():
    events = normalize_pi.normalize({"zeta": 1}, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"]["provider_type"] == "event.missing"


def test_unknown_message_role_is_not_interpreted():
    events = normalize_pi.normalize(
        {"type": "message_end", "message": {"role": "futureRole", "content": "SECRET"}}, 1, make_ctx()
    )
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"]["provider_type"] == "message.futureRole"
    assert "SECRET" not in json.dumps(events[0])


def test_missing_message_object_is_bounded():
    events = normalize_pi.normalize({"type": "message_end"}, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "invalid_message"}


def test_non_dict_object_becomes_provider_unknown():
    events = normalize_pi.normalize(["not", "a", "dict"], 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "list"}
    assert contracts.validate(events[0]) == []


def test_malformed_lines_are_counted_and_skipped_without_crashing():
    text = (
        '{"type":"session","id":"s1"}\n'
        '{"type":"turn_start"}\n'
        '{"type":"message_end","message":\n'
        'not json at all\n'
        '{"type":"message_end","message":{"role":"assistant","content":[{"type":"text","text":"ok"}]}}\n'
    )
    ctx, events, malformed = normalize_text(text)
    assert malformed == 2
    assert [event["kind"] for event in events] == ["session.started", "message.final"]
    assert ctx.session_id == "s1"
    assert all(contracts.validate(event) == [] for event in events)


def test_session_resumed_when_the_header_id_changes():
    ctx = make_ctx()
    first = normalize_pi.normalize({"type": "session", "id": "s1"}, 1, ctx)
    same = normalize_pi.normalize({"type": "session", "id": "s1"}, 2, ctx)
    second = normalize_pi.normalize({"type": "session", "id": "s2"}, 3, ctx)
    assert [event["kind"] for event in first] == ["session.started"]
    assert same == []
    assert [event["kind"] for event in second] == ["session.resumed"]
    assert ctx.session_id == "s2"


def test_huge_assistant_text_is_truncated_in_content():
    text = BIG * 20
    events = normalize_pi.normalize(
        {"type": "message_end", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}},
        1, make_ctx(),
    )
    assert len(events[0]["content"]) == contracts.MAX_CONTENT_CHARS
    assert events[0]["payload"]["chars"] == len(text)
    assert contracts.validate(events[0]) == []


@pytest.mark.parametrize("obj", [
    {"type": "tool_execution_start", "toolCallId": BIG, "toolName": BIG},
    {"type": "tool_execution_end", "toolCallId": BIG, "toolName": BIG, "isError": False},
    {"type": "session", "id": BIG},
    {"type": "x" * 200_000, "items": [BIG]},
])
def test_oversized_provider_strings_are_clipped(obj):
    events = normalize_pi.normalize(obj, 1, make_ctx())  # must not raise
    assert all(contracts.validate(event) == [] for event in events)
    for event in events:
        assert len(json.dumps(event["payload"], ensure_ascii=False).encode("utf-8")) <= contracts.MAX_PAYLOAD_BYTES
        for value in event["payload"].values():
            if isinstance(value, str) and value.startswith("x"):
                assert len(value) <= normalize_pi.MAX_STRING_CHARS


def test_unknown_payload_stays_under_contract_limit():
    obj = {"type": "x" * 200_000}
    for index in range(200):
        obj[("ключ" * 200) + str(index)] = index
    events = normalize_pi.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert len(events[0]["payload"]["provider_type"]) <= normalize_pi.MAX_STRING_CHARS
    assert len(events[0]["payload"]["keys"]) <= normalize_pi.MAX_KEYS
    assert contracts.validate(events[0]) == []


def test_usage_with_garbage_values_keeps_only_numbers_and_a_valid_cost_basis():
    events = normalize_pi.normalize(
        {"type": "message_end", "message": {"role": "assistant", "content": [],
                                            "usage": {"input": "many", "output": True, "cacheRead": 4,
                                                      "cost": {"total": 99}}}},
        1, make_ctx(),
    )
    kinds = [event["kind"] for event in events]
    assert kinds == ["usage.observed"]
    assert events[0]["payload"] == {"cost_basis": "unknown", "cache_read_tokens": 4}
    assert contracts.validate(events[0]) == []


def test_garbage_shapes_never_raise():
    shapes = [
        {}, {"type": "session"}, {"type": "session", "id": 5},
        {"type": "message_end", "message": []}, {"type": "message_end", "message": {"role": None}},
        {"type": "tool_execution_start"}, {"type": "tool_execution_end", "isError": "yes"},
        {"type": "turn_end"}, {"type": "turn_end", "message": []},
        {"type": "agent_settled", "aborted": "yes"}, {"type": "auto_retry_end"},
        {"type": "extension_error"}, {"type": None}, {1: "int key", "type": "mystery"},
    ]
    ctx = make_ctx()
    for line_no, obj in enumerate(shapes, start=1):
        events = normalize_pi.normalize(obj, line_no, ctx)
        assert all(contracts.validate(event) == [] for event in events), obj


class _ExplodingContext(contracts.RunContext):
    def event(self, kind, line_no, payload=None, *, sub=0, **kwargs):
        if kind != "provider.unknown":
            raise ValueError("synthetic envelope failure")
        return super().event(kind, line_no, payload, sub=sub, **kwargs)


def test_envelope_failure_degrades_each_position_to_provider_unknown():
    ctx = _ExplodingContext("p1", "T1", 1, "T1-1", "pi", None, "worker", "x.jsonl")
    events = normalize_pi.normalize(
        {"type": "message_end", "message": {"role": "assistant", "content": [{"type": "text", "text": "hi"}],
                                            "usage": {"input": 1}}}, 1, ctx,
    )
    assert [event["kind"] for event in events] == ["provider.unknown", "provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "invalid:message.final"}
    assert events[0]["idempotency_key"] == "T1-1:1:0"
    assert events[1]["idempotency_key"] == "T1-1:1:1"
    assert all(contracts.validate(event) == [] for event in events)


def test_import_keeps_the_pi_source_registered_until_contracts_is_wired():
    """R7A: ``contracts.py`` is protected, so the import-time additive registration stays. The principal still has
    to move ``pi`` into ``contracts.SOURCES`` and register the normalizer in ``normalize.NORMALIZERS``."""
    assert "pi" in contracts.SOURCES
    events = normalize_pi.normalize({"type": "session", "id": "s1"}, 1, make_ctx())
    assert events[0]["source"] == "pi"
    assert contracts.validate(events[0]) == []
