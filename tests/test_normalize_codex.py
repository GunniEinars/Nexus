"""Codex CLI 0.174.0 ``codex exec --json`` normalizer: documentation-derived fixtures and adversarial cases."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import contracts
import normalize_codex

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "codex"
RUN_FIXTURE = FIXTURES / "codex_0.174.0_run.jsonl"
TOOLS_FIXTURE = FIXTURES / "codex_0.174.0_tools.jsonl"
RESUME_FIXTURE = FIXTURES / "codex_0.174.0_resume.jsonl"
FAILURES_FIXTURE = FIXTURES / "codex_0.174.0_failures.jsonl"

RUN_PER_LINE = [
    ["session.started"],
    [],
    ["tool.started"],
    ["tool.completed"],
    ["message.final"],
    ["reasoning.observed"],
    ["step.completed", "usage.observed"],
]
RUN_SEQUENCE = [kind for kinds in RUN_PER_LINE for kind in kinds]

TOOLS_SEQUENCE = [
    "session.started", "tool.completed", "tool.started", "tool.completed", "tool.started",
    "tool.completed", "tool.started", "tool.completed", "provider.unknown", "provider.unknown",
    "step.completed", "usage.observed",
]
RESUME_SEQUENCE = ["session.started", "message.final", "step.completed", "usage.observed"]
FAILURES_SEQUENCE = ["session.started", "error.provider", "error.provider", "error.provider", "step.completed"]

BIG = "x" * 10_000


def load_lines(path: Path) -> list[dict]:
    return [json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines() if raw.strip()]


def make_ctx(log_name: str = "codex-run.jsonl") -> contracts.RunContext:
    return contracts.RunContext("p1", "T1", 1, "T1-1", "codex", None, "worker", log_name)


def normalize_file(path: Path, log_name: str = "codex-run.jsonl"):
    ctx = make_ctx(log_name)
    per_line = []
    all_events = []
    for line_no, obj in enumerate(load_lines(path), start=1):
        events = normalize_codex.normalize(obj, line_no, ctx)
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
        events.extend(normalize_codex.normalize(obj, line_no, ctx))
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
    [(RUN_FIXTURE, RUN_PER_LINE, RUN_SEQUENCE), (RESUME_FIXTURE, None, RESUME_SEQUENCE),
     (FAILURES_FIXTURE, None, FAILURES_SEQUENCE)],
)
def test_run_resume_and_failure_fixtures_map_in_order(path, per_line, sequence):
    ctx, events_by_line, all_events = normalize_file(path)

    if per_line is not None:
        assert [[event["kind"] for event in events] for events in events_by_line] == per_line
    assert [event["kind"] for event in all_events] == sequence
    assert all_events[0]["kind"] == "session.started"
    assert ctx.session_id == load_lines(path)[0]["thread_id"]
    assert all(contracts.validate(event) == [] for event in all_events)

    keys = [event["idempotency_key"] for event in all_events]
    assert len(set(keys)) == len(keys)


def test_tools_fixture_maps_expected_sequence():
    ctx, events_by_line, all_events = normalize_file(TOOLS_FIXTURE, "codex-tools.jsonl")
    assert [event["kind"] for event in all_events] == TOOLS_SEQUENCE
    assert [[event["kind"] for event in events] for events in events_by_line][1] == []
    assert ctx.session_id == "0199aaaa-1111-7000-8000-000000000002"
    assert all(contracts.validate(event) == [] for event in all_events)
    assert [event["idempotency_key"] for event in all_events] == [
        f"T1-1:{line_no}:{sub}" for line_no, events in enumerate(events_by_line, start=1)
        for sub in range(len(events))
    ]


# ------------------------------------------------------------------------------------------------ field fidelity


def test_run_fixture_field_fidelity():
    objs = load_lines(RUN_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_codex.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    started = per_line[2][0]
    assert started["payload"] == {"tool": "command_execution", "call_id": "item_1", "status": "in_progress"}
    assert "exit_code" not in started["payload"]
    assert started["content"] is None

    completed = per_line[3][0]
    assert completed["payload"] == {
        "tool": "command_execution", "call_id": "item_1", "status": "completed", "exit_code": 0,
    }
    assert completed["content"] is None

    final = per_line[4][0]
    text = objs[4]["item"]["text"]
    assert final["payload"] == {"role": "assistant", "chars": len(text)}
    assert final["content"] == text
    assert final["visibility"] == "transcript"

    reasoning = per_line[5][0]
    assert reasoning["payload"] == {"chars": len(objs[5]["item"]["text"])}
    assert reasoning["content"] is None
    assert reasoning["visibility"] == "project_local"

    completed_turn, usage = per_line[6]
    assert completed_turn["payload"] == {"reason": "turn_completed"}
    assert usage["payload"] == {
        "cost_basis": "unknown",
        "input_tokens": 24763,
        "output_tokens": 122,
        "reasoning_tokens": 0,
        "cache_read_tokens": 24448,
    }
    assert "cost" not in usage["payload"] and "currency" not in usage["payload"]


def test_tools_fixture_field_fidelity():
    objs = load_lines(TOOLS_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_codex.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    file_change = per_line[2][0]
    assert file_change["payload"] == {
        "tool": "file_change", "call_id": "item_4", "status": "completed",
        "paths": ["src/example.py", "docs/old.md"],
    }
    assert file_change["content"] is None

    mcp_started, mcp_completed = per_line[3][0], per_line[4][0]
    assert mcp_started["payload"] == {
        "tool": "mcp_tool_call", "call_id": "item_5", "status": "in_progress",
        "server": "filesystem", "mcp_tool": "read_file",
    }
    assert mcp_completed["payload"] == {
        "tool": "mcp_tool_call", "call_id": "item_5", "status": "completed",
        "server": "filesystem", "mcp_tool": "read_file",
    }

    search_started, search_completed = per_line[5][0], per_line[6][0]
    assert search_started["payload"] == {
        "tool": "web_search", "call_id": "item_6", "status": "in_progress",
        "query_chars": len("WEB-SEARCH-QUERY-NEVER-COPIED"),
    }
    assert search_completed["payload"]["status"] == "completed"

    collab_completed = per_line[8][0]
    assert collab_completed["payload"] == {
        "tool": "collab_tool_call", "call_id": "item_7", "status": "completed", "collab_tool": "spawn_agent",
    }

    unknown = per_line[9][0]
    assert unknown["kind"] == "provider.unknown"
    assert unknown["payload"]["provider_type"] == "item.todo_list"
    assert unknown["payload"]["keys"] == ["id", "items", "type"]

    usage = per_line[11][1]
    assert usage["payload"]["cache_write_tokens"] == 7
    assert usage["payload"]["cost_basis"] == "unknown"


def test_failure_fixture_contents_are_content_not_payload():
    objs = load_lines(FAILURES_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_codex.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    top_error = per_line[2][0]
    assert top_error["payload"] == {"category": "provider_error"}
    assert top_error["content"] == objs[2]["message"]
    assert "transient stream warning" not in json.dumps(top_error["payload"])

    item_error = per_line[3][0]
    assert item_error["payload"] == {"category": "item_error"}
    assert item_error["content"] == objs[3]["item"]["message"]

    turn_error, step = per_line[4]
    assert turn_error["payload"] == {"category": "turn_failed"}
    assert turn_error["content"] == objs[4]["error"]["message"]
    assert step["payload"] == {"reason": "turn_failed"}


# ------------------------------------------------------------------------------------------------------- leak test


def test_command_output_reasoning_and_tool_payload_text_never_leak():
    sensitive: set[str] = set()
    for path in (RUN_FIXTURE, TOOLS_FIXTURE):
        for obj in load_lines(path):
            if obj["type"] not in ("item.started", "item.completed"):
                continue
            item = obj["item"]
            kind = item.get("type")
            if kind == "command_execution":
                sensitive |= {item.get("command", ""), item.get("aggregated_output", "")}
            elif kind == "reasoning":
                sensitive.add(item.get("text", ""))
            elif kind == "mcp_tool_call":
                sensitive |= string_leaves(item.get("arguments"))
                sensitive |= string_leaves(item.get("result"))
            elif kind == "web_search":
                sensitive |= string_leaves(item.get("results"))
                sensitive.add(item.get("query", ""))
            elif kind == "collab_tool_call":
                sensitive.add(item.get("prompt", ""))
                sensitive |= string_leaves(item.get("agents_states"))
            elif kind == "todo_list":
                sensitive |= string_leaves(item.get("items"))
    sensitive = {value for value in sensitive if value and value not in {"src/example.py"}}
    assert sensitive, "fixtures must contain text that must not be copied"

    for path in (RUN_FIXTURE, TOOLS_FIXTURE):
        ctx = make_ctx(path.name)
        for line_no, obj in enumerate(load_lines(path), start=1):
            for event in normalize_codex.normalize(obj, line_no, ctx):
                serialized = json.dumps(event, ensure_ascii=False)
                for leaked in sensitive:
                    assert leaked not in serialized, f"{event['kind']} leaks {leaked!r}"


# --------------------------------------------------------------------------------------------------- adversarial


def test_unknown_top_level_event_reports_type_and_sorted_keys():
    events = normalize_codex.normalize({"type": "mystery.event", "zeta": 1, "alpha": 2}, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "mystery.event", "keys": ["alpha", "type", "zeta"]}
    assert contracts.validate(events[0]) == []


def test_unknown_item_type_becomes_provider_unknown():
    events = normalize_codex.normalize(
        {"type": "item.completed", "item": {"id": "i", "type": "future_item", "payload": "text"}},
        1, make_ctx(),
    )
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"]["provider_type"] == "item.future_item"
    assert events[0]["payload"]["keys"] == ["id", "payload", "type"]


def test_missing_item_type_is_bounded():
    events = normalize_codex.normalize({"type": "item.completed", "item": {"id": "i"}}, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"]["provider_type"] == "item.missing"


def test_known_but_unmapped_todo_list_is_not_interpreted():
    events = normalize_codex.normalize(
        {"type": "item.updated", "item": {"id": "todo", "type": "todo_list", "items": []}}, 1, make_ctx()
    )
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"]["provider_type"] == "item.todo_list"


def test_non_dict_object_becomes_provider_unknown():
    events = normalize_codex.normalize(["not", "a", "dict"], 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "list"}
    assert contracts.validate(events[0]) == []


def test_malformed_lines_are_counted_and_skipped_without_crashing():
    text = (
        '{"type":"thread.started","thread_id":"th_1"}\n'
        '{"type":"turn.started"}\n'
        '{"type":"item.completed","item":\n'
        'not json at all\n'
        '{"type":"item.completed","item":{"id":"i","type":"agent_message","text":"ok"}}\n'
    )
    ctx, events, malformed = normalize_text(text)
    assert malformed == 2
    assert [event["kind"] for event in events] == ["session.started", "message.final"]
    assert ctx.session_id == "th_1"
    assert all(contracts.validate(event) == [] for event in events)


def test_session_resumed_when_thread_id_changes():
    ctx = make_ctx()
    first = normalize_codex.normalize({"type": "thread.started", "thread_id": "th_1"}, 1, ctx)
    same = normalize_codex.normalize({"type": "thread.started", "thread_id": "th_1"}, 2, ctx)
    second = normalize_codex.normalize({"type": "thread.started", "thread_id": "th_2"}, 3, ctx)
    assert [event["kind"] for event in first] == ["session.started"]
    assert same == []
    assert [event["kind"] for event in second] == ["session.resumed"]
    assert ctx.session_id == "th_2"


def test_huge_assistant_text_is_truncated_in_content():
    text = BIG * 20
    events = normalize_codex.normalize(
        {"type": "item.completed", "item": {"id": "i", "type": "agent_message", "text": text}}, 1, make_ctx()
    )
    assert len(events[0]["content"]) == contracts.MAX_CONTENT_CHARS
    assert events[0]["payload"]["chars"] == len(text)
    assert contracts.validate(events[0]) == []


@pytest.mark.parametrize("obj", [
    {"type": "item.completed", "item": {"id": BIG, "type": "command_execution", "status": "completed"}},
    {"type": "item.completed", "item": {"id": "i", "type": "mcp_tool_call", "server": BIG, "tool": BIG}},
    {"type": "item.completed", "item": {"id": "i", "type": "file_change",
                                        "changes": [{"path": BIG, "kind": "add"}]}},
    {"type": "x" * 200_000, "items": [BIG]},
])
def test_oversized_provider_strings_are_clipped(obj):
    events = normalize_codex.normalize(obj, 1, make_ctx())  # must not raise
    assert all(contracts.validate(event) == [] for event in events)
    for event in events:
        assert len(json.dumps(event["payload"], ensure_ascii=False).encode("utf-8")) <= contracts.MAX_PAYLOAD_BYTES
        for value in event["payload"].values():
            if isinstance(value, str) and value.startswith("x"):
                assert len(value) <= normalize_codex.MAX_STRING_CHARS


def test_many_paths_are_bounded_to_the_payload_limit():
    changes = [{"path": (BIG + str(index)), "kind": "update"} for index in range(100)]
    events = normalize_codex.normalize(
        {"type": "item.completed", "item": {"id": "i", "type": "file_change", "changes": changes,
                                            "status": "completed"}}, 1, make_ctx()
    )
    assert events[0]["kind"] == "tool.completed"
    assert len(events[0]["payload"]["paths"]) <= normalize_codex.MAX_KEYS
    assert contracts.validate(events[0]) == []


def test_unknown_payload_stays_under_contract_limit():
    obj = {"type": "x" * 200_000}
    for index in range(200):
        obj[("ключ" * 200) + str(index)] = index
    events = normalize_codex.normalize(obj, 1, make_ctx())
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert len(events[0]["payload"]["provider_type"]) <= normalize_codex.MAX_STRING_CHARS
    assert len(events[0]["payload"]["keys"]) <= normalize_codex.MAX_KEYS
    assert contracts.validate(events[0]) == []


def test_garbage_shapes_never_raise():
    shapes = [
        {}, {"type": "thread.started"}, {"type": "thread.started", "thread_id": 5},
        {"type": "turn.completed", "usage": []}, {"type": "turn.failed", "error": "text"},
        {"type": "item.started"}, {"type": "item.started", "item": []},
        {"type": "item.completed", "item": {"type": 5}}, {"type": "item.completed", "item": None},
        {"type": "error"}, {"type": None}, {1: "int key", "type": "mystery"},
    ]
    ctx = make_ctx()
    for line_no, obj in enumerate(shapes, start=1):
        events = normalize_codex.normalize(obj, line_no, ctx)
        assert all(contracts.validate(event) == [] for event in events), obj


class _ExplodingContext(contracts.RunContext):
    def event(self, kind, line_no, payload=None, *, sub=0, **kwargs):
        if kind != "provider.unknown":
            raise ValueError("synthetic envelope failure")
        return super().event(kind, line_no, payload, sub=sub, **kwargs)


def test_envelope_failure_degrades_each_position_to_provider_unknown():
    ctx = _ExplodingContext("p1", "T1", 1, "T1-1", "codex", None, "worker", "x.jsonl")
    events = normalize_codex.normalize(
        {"type": "turn.completed", "usage": {"input_tokens": 1}}, 1, ctx
    )
    assert [event["kind"] for event in events] == ["provider.unknown", "provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "invalid:step.completed"}
    assert events[0]["idempotency_key"] == "T1-1:1:0"
    assert events[1]["idempotency_key"] == "T1-1:1:1"
    assert all(contracts.validate(event) == [] for event in events)


def test_import_keeps_the_codex_source_registered_until_contracts_is_wired():
    """R4D: ``contracts.py`` is protected, so the import-time additive registration stays. The principal still has
    to move ``codex`` into ``contracts.SOURCES`` and register the normalizer in ``normalize.NORMALIZERS``."""
    assert "codex" in contracts.SOURCES
    events = normalize_codex.normalize({"type": "thread.started", "thread_id": "th_1"}, 1, make_ctx())
    assert events[0]["source"] == "codex"
    assert contracts.validate(events[0]) == []
