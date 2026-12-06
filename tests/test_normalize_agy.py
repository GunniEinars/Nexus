"""Antigravity ``agy`` stream-json normalizer: documentation-derived fixtures and adversarial cases."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import contracts
import normalize_agy

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "agy"
RUN_FIXTURE = FIXTURES / "agy_1.5.25_run.jsonl"
MULTI_FIXTURE = FIXTURES / "agy_1.5.25_multi_turn.jsonl"
FAILURES_FIXTURE = FIXTURES / "agy_1.5.25_failures.jsonl"

RUN_PER_LINE = [
    ["session.started"],
    [],
    ["message.final"],
    ["step.completed"],
    ["tool.started"],
    ["tool.completed"],
    ["step.completed"],
    ["step.completed", "usage.observed"],
]
RUN_SEQUENCE = [kind for kinds in RUN_PER_LINE for kind in kinds]

MULTI_PER_LINE = [
    ["session.started"],
    ["step.completed"],
    ["message.final"],
    ["step.completed", "usage.observed"],
    ["step.completed"],
    ["message.final"],
    ["step.completed", "usage.observed"],
]
MULTI_SEQUENCE = [kind for kinds in MULTI_PER_LINE for kind in kinds]

FAILURES_SEQUENCE = [
    "session.started", "step.completed", "tool.started", "tool.completed",
    "error.provider", "step.completed", "usage.observed",
    "step.completed", "error.provider", "step.completed", "provider.unknown",
]

STEP_MESSAGES_FIXTURE = FIXTURES / "agy_1.5.25_step_messages.jsonl"
STEP_MESSAGES_PER_LINE = [
    ["session.started"],
    ["error.provider"],
    ["message.final"],
    ["step.completed"],
    ["provider.unknown"],
    ["error.provider"],
    ["step.completed"],
]

BIG = "x" * 10_000


def load_lines(path: Path) -> list[dict]:
    return [json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines() if raw.strip()]


def make_ctx(log_name: str = "agy-run.jsonl") -> contracts.RunContext:
    return contracts.RunContext("p1", "T1", 1, "T1-1", "agy", None, "worker", log_name)


def normalize_file(path: Path):
    ctx = make_ctx(path.name)
    per_line = []
    all_events = []
    for line_no, obj in enumerate(load_lines(path), start=1):
        events = normalize_agy.normalize(obj, line_no, ctx)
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
        events.extend(normalize_agy.normalize(obj, line_no, ctx))
    return ctx, events, malformed


# ----------------------------------------------------------------------------------------------- fixture mapping


@pytest.mark.parametrize(
    "path,per_line,sequence",
    [(RUN_FIXTURE, RUN_PER_LINE, RUN_SEQUENCE), (MULTI_FIXTURE, MULTI_PER_LINE, MULTI_SEQUENCE),
     (FAILURES_FIXTURE, None, FAILURES_SEQUENCE)],
)
def test_documented_fixtures_map_in_order(path, per_line, sequence):
    ctx, events_by_line, all_events = normalize_file(path)

    if per_line is not None:
        assert [[event["kind"] for event in events] for events in events_by_line] == per_line
    assert [event["kind"] for event in all_events] == sequence
    assert all_events[0]["kind"] == "session.started"
    assert ctx.session_id == load_lines(path)[0]["conversation_id"]
    assert all(event["source"] == "agy" for event in all_events)
    assert all(contracts.validate(event) == [] for event in all_events)

    keys = [event["idempotency_key"] for event in all_events]
    assert len(set(keys)) == len(keys)


def test_idempotency_keys_follow_line_and_sub_order():
    _, events_by_line, _ = normalize_file(RUN_FIXTURE)
    assert [event["idempotency_key"] for event in events_by_line[-1]] == ["T1-1:8:0", "T1-1:8:1"]


# ------------------------------------------------------------------------------------------------ field fidelity


def test_run_fixture_field_fidelity():
    objs = load_lines(RUN_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_agy.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    final = per_line[2][0]
    delta = objs[2]["text_delta"]
    assert final["payload"] == {"role": "assistant", "chars": len(delta)}
    assert final["content"] == delta
    assert final["visibility"] == "transcript"

    assert per_line[3][0]["payload"] == {"reason": "agent_response"}
    assert per_line[4][0]["payload"] == {"tool": "read_file", "call_id": "step-2", "status": "in_progress"}
    assert per_line[5][0]["payload"] == {"tool": "read_file", "call_id": "step-2", "status": "completed"}
    assert per_line[5][0]["content"] is None
    assert per_line[6][0]["payload"] == {"reason": "checkpoint"}

    completed, usage = per_line[7]
    assert completed["payload"] == {"reason": "success"}
    assert usage["payload"] == {
        "cost_basis": "unknown",
        "input_tokens": 1200,
        "output_tokens": 300,
        "reasoning_tokens": 40,
        "cache_read_tokens": 800,
        "total_tokens": 2340,
    }
    assert "cost" not in usage["payload"] and "currency" not in usage["payload"]


def test_multi_turn_usage_is_reported_as_per_turn_deltas():
    _, per_line, _ = normalize_file(MULTI_FIXTURE)
    first = per_line[3][1]["payload"]
    second = per_line[6][1]["payload"]
    assert first == {"cost_basis": "unknown", "input_tokens": 1000, "output_tokens": 200,
                     "reasoning_tokens": 10, "cache_read_tokens": 500, "total_tokens": 1210}
    assert second == {"cost_basis": "unknown", "input_tokens": 500, "output_tokens": 150,
                      "reasoning_tokens": 15, "cache_read_tokens": 400, "total_tokens": 665}


def test_failure_fixture_field_fidelity():
    objs = load_lines(FAILURES_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_agy.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    failed_tool = per_line[3][0]
    assert failed_tool["payload"] == {"tool": "run_command", "call_id": "step-1", "status": "failed", "error": True}
    assert failed_tool["content"] is None

    error, step, usage = per_line[4]
    assert error["kind"] == "error.provider" and error["payload"] == {"category": "provider_error"}
    assert error["content"] == "AUTH-DETAIL-NOT-IN-PAYLOAD"
    assert step["payload"] == {"reason": "error"}
    assert usage["payload"] == {"cost_basis": "unknown", "input_tokens": 300, "output_tokens": 50,
                                "reasoning_tokens": 0, "cache_read_tokens": 0, "total_tokens": 350}

    assert per_line[5][0]["payload"] == {"reason": "canceled"}

    invalid, invalid_step = per_line[6]
    assert invalid["payload"] == {"category": "invalid_result"}
    assert invalid["content"] == "INVALID-DETAIL-NOT-IN-PAYLOAD"
    assert invalid_step["payload"] == {"reason": "invalid"}

    unknown = per_line[7][0]
    assert unknown["kind"] == "provider.unknown"
    assert unknown["payload"]["provider_type"] == "step.subagent"
    assert unknown["payload"]["keys"] == ["state", "step_index", "step_type", "type"]


# ------------------------------------------------------------------------------------------------------- privacy


def test_tool_text_prompt_and_result_response_are_never_copied():
    """Tool parameters/output/errors, user prompt text and result.response never reach any event."""
    sensitive = {
        "TOOL-INPUT-NEVER-COPIED", "TOOL-OUTPUT-NEVER-COPIED", "TOOL-COMMAND-NEVER-COPIED",
        "DENIED-TOOL-ERROR-NEVER-COPIED", "RESULT-RESPONSE-NOT-COPIED",
    }
    for path in (RUN_FIXTURE, FAILURES_FIXTURE):
        ctx = make_ctx(path.name)
        for line_no, obj in enumerate(load_lines(path), start=1):
            for event in normalize_agy.normalize(obj, line_no, ctx):
                serialized = json.dumps(event, ensure_ascii=False)
                for leaked in sensitive:
                    assert leaked not in serialized, f"{event['kind']} leaks {leaked!r}"


def test_user_input_prompt_is_not_copied_in_payload_or_content():
    ctx = make_ctx()
    active = normalize_agy.normalize(
        {"type": "step_update", "step_index": 0, "state": "ACTIVE", "step_type": "user_input",
         "prompt": "SECRET-PROMPT", "text": "SECRET-PROMPT"}, 1, ctx)
    done = normalize_agy.normalize(
        {"type": "step_update", "step_index": 0, "state": "DONE", "step_type": "user_input",
         "prompt": "SECRET-PROMPT"}, 2, ctx)
    assert active == []
    assert [event["kind"] for event in done] == ["step.completed"]
    assert done[0]["payload"] == {"reason": "user_input"}
    assert "SECRET-PROMPT" not in json.dumps(done[0])


# --------------------------------------------------------------------------------------------------- statuses


@pytest.mark.parametrize("status,expected", [
    ("SUCCESS", ["step.completed"]),
    ("WAITING", ["step.completed"]),
    ("CANCELED", ["step.completed"]),
    ("INTERRUPTED", ["step.completed"]),
])
def test_documented_terminal_statuses_map_to_step_completed(status, expected):
    ctx = make_ctx()
    normalize_agy.normalize({"type": "init", "conversation_id": "c1"}, 1, ctx)
    events = normalize_agy.normalize({"type": "result", "conversation_id": "c1", "status": status}, 2, ctx)
    assert [event["kind"] for event in events] == expected
    assert events[0]["payload"] == {"reason": status.lower()}


def test_running_status_is_not_a_terminal_event():
    ctx = make_ctx()
    normalize_agy.normalize({"type": "init", "conversation_id": "c1"}, 1, ctx)
    assert normalize_agy.normalize({"type": "result", "status": "RUNNING"}, 2, ctx) == []


def test_unknown_result_status_is_bounded_provider_unknown():
    ctx = make_ctx()
    normalize_agy.normalize({"type": "init", "conversation_id": "c1"}, 1, ctx)
    events = normalize_agy.normalize({"type": "result", "status": "FUTURE"}, 2, ctx)
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"]["provider_type"] == "result.FUTURE"
    assert contracts.validate(events[0]) == []


def test_session_resumed_when_conversation_id_changes():
    ctx = make_ctx()
    first = normalize_agy.normalize({"type": "init", "conversation_id": "c1"}, 1, ctx)
    same = normalize_agy.normalize({"type": "init", "conversation_id": "c1"}, 2, ctx)
    second = normalize_agy.normalize({"type": "init", "conversation_id": "c2"}, 3, ctx)
    assert [event["kind"] for event in first] == ["session.started"]
    assert same == []
    assert [event["kind"] for event in second] == ["session.resumed"]
    assert ctx.session_id == "c2"


# --------------------------------------------------------------------------------------------- adversarial input


def test_unknown_top_level_event_reports_type_and_sorted_keys():
    events = normalize_agy.normalize({"type": "mystery.event", "zeta": 1, "alpha": 2}, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {
        "provider_type": "event.mystery.event", "keys": ["alpha", "type", "zeta"],
        "shape": {"alpha": "int", "type": "str", "zeta": "int"},   # types only, never values
    }
    assert contracts.validate(events[0]) == []


def test_missing_and_non_token_event_types_are_bounded():
    missing = normalize_agy.normalize({"payload": 1}, 1, make_ctx())
    oversized = normalize_agy.normalize({"type": "x" * 200}, 2, make_ctx())
    assert missing[0]["payload"]["provider_type"] == "event.missing"
    assert oversized[0]["payload"]["provider_type"] == "event.non_token"
    assert all(contracts.validate(event) == [] for event in missing + oversized)


def test_non_dict_object_becomes_provider_unknown():
    events = normalize_agy.normalize(["not", "a", "dict"], 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "list"}
    assert contracts.validate(events[0]) == []


def test_malformed_lines_are_counted_and_skipped_without_crashing():
    text = (
        '{"type":"init","conversation_id":"c1"}\n'
        '{"type":"step_update","step_index":\n'
        'not json at all\n'
        '{"type":"step_update","step_index":1,"state":"ACTIVE","step_type":"agent_response","text_delta":"ok"}\n'
    )
    ctx, events, malformed = normalize_text(text)
    assert malformed == 2
    assert [event["kind"] for event in events] == ["session.started", "message.final"]
    assert ctx.session_id == "c1"
    assert all(contracts.validate(event) == [] for event in events)


def test_huge_assistant_text_is_truncated_in_content():
    text = BIG * 20
    events = normalize_agy.normalize(
        {"type": "step_update", "step_index": 1, "state": "ACTIVE", "step_type": "agent_response",
         "text_delta": text}, 1, make_ctx())
    assert len(events[0]["content"]) == contracts.MAX_CONTENT_CHARS
    assert events[0]["payload"]["chars"] == len(text)
    assert contracts.validate(events[0]) == []


@pytest.mark.parametrize("obj", [
    {"type": "step_update", "step_index": BIG, "state": "DONE", "step_type": "tool",
     "tool_info": {"name": BIG, "error": "bad"}},
    {"type": "result", "status": "SUCCESS", "usage": "not-a-dict"},
    {"type": "result", "status": "ERROR", "error": BIG},
    {"type": "x" * 200_000, "items": [BIG]},
])
def test_oversized_provider_strings_are_clipped(obj):
    events = normalize_agy.normalize(obj, 1, make_ctx())  # must not raise
    assert all(contracts.validate(event) == [] for event in events)
    for event in events:
        assert len(json.dumps(event["payload"], ensure_ascii=False).encode("utf-8")) <= contracts.MAX_PAYLOAD_BYTES
        for value in event["payload"].values():
            if isinstance(value, str) and value.startswith("x"):
                assert len(value) <= normalize_agy.MAX_STRING_CHARS


def test_unknown_payload_stays_under_contract_limit():
    obj = {"type": "mystery"}
    for index in range(200):
        obj[("ключ" * 200) + str(index)] = index
    events = normalize_agy.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert len(events[0]["payload"]["keys"]) <= normalize_agy.MAX_KEYS
    assert contracts.validate(events[0]) == []


def test_garbage_shapes_never_raise():
    shapes = [
        {}, {"type": "init"}, {"type": "init", "conversation_id": 5},
        {"type": "step_update"}, {"type": "step_update", "tool_info": []},
        {"type": "step_update", "step_type": "tool", "tool_info": None, "state": 5},
        {"type": "result"}, {"type": "result", "status": 5}, {"type": None},
        {1: "int key", "type": "mystery"},
    ]
    ctx = make_ctx()
    for line_no, obj in enumerate(shapes, start=1):
        events = normalize_agy.normalize(obj, line_no, ctx)
        assert all(contracts.validate(event) == [] for event in events), obj


class _ExplodingContext(contracts.RunContext):
    def event(self, kind, line_no, payload=None, *, sub=0, **kwargs):
        if kind != "provider.unknown":
            raise ValueError("synthetic envelope failure")
        return super().event(kind, line_no, payload, sub=sub, **kwargs)


def test_envelope_failure_degrades_each_position_to_provider_unknown():
    ctx = _ExplodingContext("p1", "T1", 1, "T1-1", "agy", None, "worker", "x.jsonl")
    ctx.session_id = "c1"  # the session is already known, so only the result's own events are exercised
    events = normalize_agy.normalize(
        {"type": "result", "status": "SUCCESS", "usage": {"input_tokens": 1}}, 1, ctx)
    assert [event["kind"] for event in events] == ["provider.unknown", "provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "invalid:step.completed"}
    assert events[1]["payload"] == {"provider_type": "invalid:usage.observed"}
    assert all(contracts.validate(event) == [] for event in events)


def test_agy_is_registered_as_a_contract_source():
    assert "agy" in contracts.SOURCES


def test_real_1_5_25_event_envelope_normalizes_like_the_flat_fixture_shape():
    """Verified on the first real NEXUS agy runs: {"event": K, K: {...}} instead of {"type": K, ...}."""
    import json as _json
    from pathlib import Path as _Path
    fixture = _Path(__file__).parent / "fixtures" / "agy" / "agy_1.5.25_run.jsonl"
    for i, line in enumerate(fixture.read_text(encoding="utf-8").splitlines(), 1):
        flat = _json.loads(line)
        kind = flat.pop("type")
        wrapped = {"event": kind, kind: flat}
        a = [(e["kind"], e["payload"]) for e in normalize_agy.normalize(dict(_json.loads(line)), i, make_ctx())]
        b = [(e["kind"], e["payload"]) for e in normalize_agy.normalize(wrapped, i, make_ctx())]
        assert a == b, (line, a, b)
        assert not any(k == "provider.unknown" for k, _ in b)


# --------------------------------------------------------------------------------------- real step kinds (R10A)


def test_step_messages_fixture_covers_enveloped_and_flat_lines():
    ctx, per_line, all_events = normalize_file(STEP_MESSAGES_FIXTURE)
    assert [[event["kind"] for event in events] for events in per_line] == STEP_MESSAGES_PER_LINE
    assert all(event["source"] == "agy" for event in all_events)
    assert all(contracts.validate(event) == [] for event in all_events)
    assert ctx.session_id == load_lines(STEP_MESSAGES_FIXTURE)[0]["conversation_id"]
    keys = [event["idempotency_key"] for event in all_events]
    assert len(set(keys)) == len(keys)


@pytest.mark.parametrize("obj,text,step,code", [
    ({"event": "step_update",
      "step_update": {"step_index": 1, "state": "ACTIVE", "step_type": "error_message",
                      "text_delta": "ENV-ERROR-TEXT", "code": "E_AUTH_42"},
      "conversation_id": "c1", "duration_seconds": 1.2}, "ENV-ERROR-TEXT", 1, "E_AUTH_42"),
    ({"type": "step_update", "step_index": 2, "state": "DONE", "step_type": "error_message",
      "text": "FLAT-ERROR-TEXT", "error_code": "E_FLAT"}, "FLAT-ERROR-TEXT", 2, "E_FLAT"),
])
def test_error_message_maps_to_error_provider_with_exact_payload(obj, text, step, code):
    events = normalize_agy.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["error.provider"]
    assert events[0]["payload"] == {"category": "provider_step_error", "step": step, "code": code}
    assert text in events[0]["content"]
    assert events[0]["visibility"] == "transcript"
    assert contracts.validate(events[0]) == []


@pytest.mark.parametrize("obj,text,step", [
    ({"event": "step_update",
      "step_update": {"step_index": 3, "state": "ACTIVE", "step_type": "system_message",
                      "text": "ENV-SYSTEM-TEXT"},
      "conversation_id": "c1", "duration_seconds": 0.4}, "ENV-SYSTEM-TEXT", 3),
    ({"type": "step_update", "step_index": 4, "state": "ACTIVE", "step_type": "system_message",
      "message": "FLAT-SYSTEM-TEXT"}, "FLAT-SYSTEM-TEXT", 4),
])
def test_system_message_maps_to_message_final_role_system(obj, text, step):
    events = normalize_agy.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["message.final"]
    assert events[0]["payload"] == {"role": "system", "chars": len(text), "step": step}
    assert events[0]["content"] == text
    assert contracts.validate(events[0]) == []


def test_text_free_system_message_is_silent_active_and_completes_done():
    active = normalize_agy.normalize(
        {"type": "step_update", "step_index": 5, "state": "ACTIVE", "step_type": "system_message"},
        1, make_ctx())
    done = normalize_agy.normalize(
        {"type": "step_update", "step_index": 5, "state": "DONE", "step_type": "system_message"},
        2, make_ctx())
    assert active == []
    assert [event["kind"] for event in done] == ["step.completed"]
    assert done[0]["payload"] == {"reason": "system_message"}


def test_step_message_text_never_reaches_a_payload():
    marker = "R10A-TEXT-MARKER-DO-NOT-PAYLOAD"
    objs = [
        {"type": "step_update", "step_index": 1, "state": "ACTIVE", "step_type": "error_message",
         "text_delta": marker, "code": "E1"},
        {"type": "step_update", "step_index": 2, "state": "ACTIVE", "step_type": "system_message",
         "text": marker},
        {"type": "step_update", "step_index": 3, "state": "DONE", "step_type": "error_message",
         "error": marker},
        {"event": "step_update",
         "step_update": {"step_index": 4, "state": "DONE", "step_type": "system_message", "content": marker},
         "conversation_id": "c1"},
    ]
    for line_no, obj in enumerate(objs, 1):
        events = normalize_agy.normalize(obj, line_no, make_ctx())
        assert events
        for event in events:
            assert marker not in json.dumps(event["payload"], ensure_ascii=False)
            if event["kind"] in ("error.provider", "message.final"):
                assert marker in event["content"]

    # The fixture's invented texts must not leak into any payload either.
    fixture_texts = {"STEP-ERROR-TEXT-NOT-IN-PAYLOAD", "SYSTEM-NOTICE-TEXT-NOT-IN-PAYLOAD"}
    ctx = make_ctx()
    for line_no, obj in enumerate(load_lines(STEP_MESSAGES_FIXTURE), 1):
        for event in normalize_agy.normalize(obj, line_no, ctx):
            serialized = json.dumps(event["payload"], ensure_ascii=False)
            for text in fixture_texts:
                assert text not in serialized


@pytest.mark.parametrize("code_like,expected", [
    ({"code": "E_AUTH_42"}, "E_AUTH_42"),
    ({"error_code": "TIMEOUT"}, "TIMEOUT"),
    ({"status": "RATE_LIMITED"}, "RATE_LIMITED"),
    ({"error_code": 429}, "429"),
    ({"error": {"code": "E_NESTED", "message": "boom"}}, "E_NESTED"),
    ({"code": "a" * 64}, "a" * 64),
    ({"code": "a" * 65}, "non_token"),
    ({"code": "x" * 500}, "non_token"),
    ({"code": 'has spaces "quotes"\nand a newline'}, "non_token"),
    ({}, "unspecified"),
])
def test_error_code_is_a_sanitised_bounded_token(code_like, expected):
    obj = {"type": "step_update", "step_index": 1, "state": "DONE", "step_type": "error_message",
           "text": "STEP-ERROR-TEXT-NOT-IN-PAYLOAD", **code_like}
    events = normalize_agy.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["error.provider"]
    payload = events[0]["payload"]
    assert payload["code"] == expected
    assert len(payload["code"]) <= 64
    assert "STEP-ERROR-TEXT-NOT-IN-PAYLOAD" not in json.dumps(payload, ensure_ascii=False)
    assert contracts.validate(events[0]) == []


def test_unknown_step_type_reports_content_free_shape():
    marker = "UNKNOWN-STEP-MARKER-NOT-IN-SHAPE"
    obj = {"type": "step_update", "step_index": 7, "state": "ACTIVE", "step_type": "tool_call_progress",
           "future_field": marker, "count": 3}
    events = normalize_agy.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    payload = events[0]["payload"]
    assert payload["provider_type"] == "step.tool_call_progress"
    assert payload["shape"] == {
        "count": "int", "future_field": "str", "state": "str",
        "step_index": "int", "step_type": "str", "type": "str",
    }
    assert marker not in json.dumps(payload, ensure_ascii=False)
    assert contracts.validate(events[0]) == []


def test_oversize_unknown_step_drops_shape_but_still_emits():
    obj = {"type": "step_update", "step_index": 1, "state": "ACTIVE", "step_type": "future_kind"}
    for index in range(50):  # 50 distinct 200-char keys: keys fit after trimming, the shape cannot
        obj[f"k{index:03d}" + "x" * 196] = "value"
    events = normalize_agy.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    payload = events[0]["payload"]
    assert payload["provider_type"] == "step.future_kind"
    assert "shape" not in payload
    assert len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) <= contracts.MAX_PAYLOAD_BYTES
    assert contracts.validate(events[0]) == []
