"""Kilo 7.8.40 ``run --format json`` normalizer: fixture mapping, field fidelity, leak and adversarial cases."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import contracts
import normalize_kilo

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "providers"
RUN_FIXTURE = FIXTURES / "kilo_7.8.40_run.jsonl"
RESUME_FIXTURE = FIXTURES / "kilo_7.8.40_resume.jsonl"

RUN_PER_LINE = [
    ["session.started"],
    ["tool.completed"],
    ["step.completed", "usage.observed"],
    [],
    ["tool.completed"],
    ["step.completed", "usage.observed"],
    [],
    ["message.final"],
    ["step.completed", "usage.observed"],
]
RUN_SEQUENCE = [kind for kinds in RUN_PER_LINE for kind in kinds]

RESUME_PER_LINE = [
    ["session.started"],
    ["tool.completed"],
    ["step.completed", "usage.observed"],
    [],
    ["message.final"],
    ["step.completed", "usage.observed"],
]
RESUME_SEQUENCE = [kind for kinds in RESUME_PER_LINE for kind in kinds]

PAYLOAD_STRING_CAP = normalize_kilo._STR_CAP
BIG = "x" * 10_000


def load_lines(path: Path) -> list[dict]:
    return [json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines() if raw.strip()]


def make_ctx(log_name: str = "kilo-run.jsonl") -> contracts.RunContext:
    return contracts.RunContext("p1", "T1", 1, "T1-1", "kilo", "deepseek/deepseek-flash", "worker", log_name)


def normalize_file(path: Path, log_name: str = "kilo-run.jsonl"):
    """Fresh RunContext per file; returns (ctx, events per line, all events in order)."""
    ctx = make_ctx(log_name)
    per_line = []
    all_events = []
    for line_no, obj in enumerate(load_lines(path), start=1):
        events = normalize_kilo.normalize(obj, line_no, ctx)
        per_line.append(events)
        all_events.extend(events)
    return ctx, per_line, all_events


def expected_observed_at(timestamp_ms: int) -> str:
    return (datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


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
    "path,per_line,sequence,log_name",
    [(RUN_FIXTURE, RUN_PER_LINE, RUN_SEQUENCE, "kilo-run.jsonl"),
     (RESUME_FIXTURE, RESUME_PER_LINE, RESUME_SEQUENCE, "kilo-resume.jsonl")],
)
def test_fixtures_map_line_by_line(path, per_line, sequence, log_name):
    objs = load_lines(path)
    ctx, events_by_line, all_events = normalize_file(path, log_name)

    assert [[e["kind"] for e in events] for events in events_by_line] == per_line
    assert [e["kind"] for e in all_events] == sequence

    started = [e for e in all_events if e["kind"] == "session.started"]
    assert len(started) == 1
    assert all_events[0] is started[0]
    assert ctx.session_id == objs[0]["sessionID"]

    assert all(contracts.validate(event) == [] for event in all_events)

    keys = [e["idempotency_key"] for e in all_events]
    assert len(set(keys)) == len(keys)
    # Within a line, sub numbers are 0..n-1 in returned order.
    for line_no, events in enumerate(events_by_line, start=1):
        assert [e["idempotency_key"] for e in events] == [
            f"T1-1:{line_no}:{sub}" for sub in range(len(events))
        ]


# ------------------------------------------------------------------------------------------------ field fidelity


def test_run_fixture_field_fidelity():
    objs = load_lines(RUN_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_kilo.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    tool = per_line[1][0]
    assert tool["kind"] == "tool.completed"
    assert tool["payload"]["tool"] == "write"
    assert tool["payload"]["call_id"] == objs[1]["part"]["callID"]
    assert tool["payload"]["status"] == "completed"
    assert tool["payload"]["duration_ms"] == 35
    assert tool["content"] == objs[1]["part"]["state"]["title"] == "probe.txt"
    assert tool["visibility"] == "transcript"

    usage = per_line[2][1]
    assert usage["kind"] == "usage.observed"
    assert usage["payload"] == {
        "cost_basis": "provider_reported",
        "input_tokens": 19424,
        "output_tokens": 128,
        "reasoning_tokens": 242,
        "cache_read_tokens": 512,
        "cache_write_tokens": 0,
        "cost": 0.003137136,
    }
    assert "currency" not in usage["payload"]
    assert usage["content"] is None

    final = per_line[7][0]
    text = objs[7]["part"]["text"]
    assert final["kind"] == "message.final"
    assert final["payload"] == {"role": "assistant", "chars": len(text)}
    assert final["content"] == text == "9a551e1 probe: add probe.txt"


def test_observed_at_derived_from_timestamp():
    objs = load_lines(RUN_FIXTURE)
    ctx = make_ctx()
    per_line = [normalize_kilo.normalize(obj, line_no, ctx) for line_no, obj in enumerate(objs, start=1)]

    for line_no, obj in enumerate(objs, start=1):
        expected = expected_observed_at(obj["timestamp"])
        if not per_line[line_no - 1]:
            continue  # step_start maps to no events
        for event in per_line[line_no - 1]:
            assert event["observed_at_utc"] == expected
            assert event["observed_at_utc"].endswith("Z")
            assert "." in event["observed_at_utc"]


# ------------------------------------------------------------------------------------------------------- leak test


def test_tool_state_input_output_metadata_never_leaks():
    objs = load_lines(RUN_FIXTURE)

    allowed_strings: set[str] = set()
    sensitive: set[str] = set()
    for obj in objs:
        if obj.get("type") != "tool_use":
            continue
        part = obj.get("part", {})
        state = part.get("state", {}) if isinstance(part, dict) else {}
        if not isinstance(state, dict):
            continue
        # The mapping explicitly copies tool name, status and title; state metadata may repeat those names
        # (e.g. an approval rule naming the tool), which is a name collision, not a leak.
        for allowed in (state.get("title"), part.get("tool") if isinstance(part, dict) else None,
                        state.get("status")):
            if isinstance(allowed, str):
                allowed_strings.add(allowed)
        for field in ("input", "output", "metadata"):
            sensitive |= string_leaves(state.get(field))
    sensitive -= allowed_strings
    sensitive.discard("")
    assert sensitive, "fixture must contain tool state strings to test against"

    ctx = make_ctx()
    for line_no, obj in enumerate(objs, start=1):
        for event in normalize_kilo.normalize(obj, line_no, ctx):
            serialized = json.dumps(event, ensure_ascii=False)
            for leaked in sensitive:
                assert leaked not in serialized, f"{event['kind']} leaks {leaked!r}"


# --------------------------------------------------------------------------------------------------- adversarial


def test_non_dict_object_becomes_provider_unknown():
    ctx = make_ctx()
    events = normalize_kilo.normalize(["not", "a", "dict"], 1, ctx)
    assert [e["kind"] for e in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "list"}
    assert contracts.validate(events[0]) == []
    assert ctx.session_id is None


def test_missing_part_still_produces_mapped_event():
    ctx = make_ctx()
    events = normalize_kilo.normalize({"type": "tool_use", "sessionID": "ses_fake"}, 1, ctx)
    assert [e["kind"] for e in events] == ["session.started", "tool.completed"]
    assert events[1]["payload"] == {"tool": "unknown", "call_id": "", "status": "unknown"}
    assert "duration_ms" not in events[1]["payload"]
    assert events[1]["content"] is None
    assert all(contracts.validate(e) == [] for e in events)


def test_part_not_a_dict_is_treated_as_absent():
    ctx = make_ctx()
    events = normalize_kilo.normalize({"type": "text", "part": "garbage"}, 1, ctx)
    assert [e["kind"] for e in events] == ["message.final"]
    assert events[0]["payload"] == {"role": "assistant", "chars": 0}
    assert events[0]["content"] == ""
    assert contracts.validate(events[0]) == []


def test_unknown_type_reports_type_and_sorted_keys():
    ctx = make_ctx()
    events = normalize_kilo.normalize(
        {"type": "mystery_type", "zeta": 1, "alpha": 2, "sessionID": "ses_fake"}, 1, ctx
    )
    assert [e["kind"] for e in events] == ["session.started", "provider.unknown"]
    unknown = events[1]["payload"]
    assert unknown["provider_type"] == "mystery_type"
    assert unknown["keys"] == ["alpha", "sessionID", "type", "zeta"]


def test_missing_type_reports_missing():
    ctx = make_ctx()
    events = normalize_kilo.normalize({"foo": 1}, 1, ctx)
    assert [e["kind"] for e in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "missing", "keys": ["foo"]}


@pytest.mark.parametrize("type_value", [None, 5, "", ["list"], {"a": 1}])
def test_non_string_type_never_breaks_the_envelope(type_value):
    events = normalize_kilo.normalize({"foo": 1, "type": type_value}, 1, make_ctx())
    assert [e["kind"] for e in events] == ["provider.unknown"]
    assert isinstance(events[0]["payload"]["provider_type"], str) and events[0]["payload"]["provider_type"]
    assert contracts.validate(events[0]) == []


def test_missing_state_keeps_tool_defaults():
    ctx = make_ctx()
    events = normalize_kilo.normalize(
        {"type": "tool_use", "part": {"tool": "bash", "callID": "call_fake"}}, 1, ctx
    )
    assert events[0]["payload"] == {"tool": "bash", "call_id": "call_fake", "status": "unknown"}
    assert "duration_ms" not in events[0]["payload"]
    assert events[0]["content"] is None


def test_non_numeric_times_and_tokens_are_dropped():
    ctx = make_ctx()
    tool_events = normalize_kilo.normalize(
        {"type": "tool_use", "part": {"tool": "bash", "callID": "c", "state": {
            "status": "completed", "time": {"start": "early", "end": None}, "title": ""}}}, 1, ctx
    )
    assert tool_events[0]["payload"] == {"tool": "bash", "call_id": "c", "status": "completed"}
    assert tool_events[0]["content"] is None

    step_events = normalize_kilo.normalize(
        {"type": "step_finish", "part": {"reason": "stop", "tokens": {
            "input": "many", "output": None, "reasoning": False,
            "cache": {"read": True, "write": "0"}}, "cost": "free"}}, 1, ctx
    )
    assert step_events[0]["payload"] == {"reason": "stop"}
    assert step_events[1]["payload"] == {"cost_basis": "provider_reported"}
    assert all(contracts.validate(e) == [] for e in step_events)


def test_huge_text_is_truncated_in_content():
    ctx = make_ctx()
    text = "x" * 200_000
    events = normalize_kilo.normalize({"type": "text", "part": {"text": text}}, 1, ctx)
    assert len(events) == 1
    assert len(events[0]["content"]) == contracts.MAX_CONTENT_CHARS
    assert events[0]["payload"]["chars"] == len(text)
    assert contracts.validate(events[0]) == []


def test_error_with_name_and_message():
    ctx = make_ctx()
    events = normalize_kilo.normalize(
        {"type": "error", "error": {"name": "ProviderAuthError", "message": "bad key"}}, 1, ctx
    )
    assert [e["kind"] for e in events] == ["error.provider"]
    assert events[0]["payload"] == {"category": "ProviderAuthError"}
    assert events[0]["content"] == "bad key"
    assert "bad key" not in json.dumps(events[0]["payload"])
    assert contracts.validate(events[0]) == []


def test_error_without_name_defaults_to_unknown():
    ctx = make_ctx()
    events = normalize_kilo.normalize({"type": "error", "error": {"message": "boom"}}, 1, ctx)
    assert events[0]["payload"] == {"category": "unknown"}
    assert events[0]["content"] == "boom"

    part_events = normalize_kilo.normalize(
        {"type": "error", "part": {"error": {"name": "RateLimited"}}}, 1, ctx
    )
    assert part_events[0]["payload"] == {"category": "RateLimited"}
    assert part_events[0]["content"] is None


def test_reasoning_reports_chars_without_content():
    ctx = make_ctx()
    events = normalize_kilo.normalize({"type": "reasoning", "part": {"text": "thinking it over"}}, 1, ctx)
    assert [e["kind"] for e in events] == ["reasoning.observed"]
    assert events[0]["payload"] == {"chars": len("thinking it over")}
    assert events[0]["content"] is None
    assert events[0]["visibility"] == "project_local"
    assert contracts.validate(events[0]) == []


def test_unknown_payload_stays_under_contract_limit():
    obj = {"type": "x" * 200_000}
    for index in range(200):
        obj[("ключ" * 200) + str(index)] = index
    events = normalize_kilo.normalize(obj, 1, make_ctx())
    assert [e["kind"] for e in events] == ["provider.unknown"]
    assert len(events[0]["payload"]["provider_type"]) <= 200
    assert len(events[0]["payload"]["keys"]) <= 50
    size = len(json.dumps(events[0]["payload"], ensure_ascii=False).encode("utf-8"))
    assert size <= contracts.MAX_PAYLOAD_BYTES
    assert contracts.validate(events[0]) == []


@pytest.mark.parametrize("obj,kind,field", [
    ({"type": "tool_use", "part": {"tool": BIG}}, "tool.completed", "tool"),
    ({"type": "tool_use", "part": {"callID": BIG, "state": {"status": BIG}}}, "tool.completed", "call_id"),
    ({"type": "tool_use", "part": {"callID": BIG, "state": {"status": BIG}}}, "tool.completed", "status"),
    ({"type": "step_finish", "part": {"reason": BIG}}, "step.completed", "reason"),
    ({"type": "error", "error": {"name": BIG}}, "error.provider", "category"),
])
def test_oversized_provider_payload_strings_are_clipped(obj, kind, field):
    events = normalize_kilo.normalize(obj, 1, make_ctx())  # must not raise

    assert all(contracts.validate(event) == [] for event in events)
    event = next(event for event in events if event["kind"] == kind)
    assert len(event["payload"][field]) == PAYLOAD_STRING_CAP
    assert event["payload"][field] == BIG[:PAYLOAD_STRING_CAP]
    assert len(json.dumps(event["payload"]).encode("utf-8")) <= contracts.MAX_PAYLOAD_BYTES


def test_oversized_session_id_line_does_not_break():
    ctx = make_ctx()
    events = normalize_kilo.normalize({"type": "step_start", "sessionID": BIG}, 1, ctx)  # must not raise
    assert [event["kind"] for event in events] == ["session.started"]
    assert events[0]["provider"]["session_id"] == BIG
    assert contracts.validate(events[0]) == []


class _ExplodingContext(contracts.RunContext):
    """Envelope construction fails for every kind except the provider.unknown safety net."""

    def event(self, kind, line_no, payload=None, *, sub=0, **kwargs):
        if kind != "provider.unknown":
            raise ValueError("synthetic envelope failure")
        return super().event(kind, line_no, payload, sub=sub, **kwargs)


def test_envelope_failure_degrades_to_single_provider_unknown():
    ctx = _ExplodingContext("p1", "T1", 1, "T1-1", "kilo", None, "worker", "x.jsonl")
    events = normalize_kilo.normalize({"type": "step_finish", "part": {"reason": "stop"}}, 1, ctx)
    assert [event["kind"] for event in events] == ["provider.unknown"]
    assert events[0]["payload"] == {"provider_type": "invalid:step.completed"}
    assert events[0]["idempotency_key"] == "T1-1:1:0"
    assert contracts.validate(events[0]) == []


def test_garbage_shapes_never_raise():
    ctx = make_ctx()
    shapes = [
        {}, {"type": "step_start"}, {"type": "tool_use", "part": []},
        {"type": "text", "part": {"text": 42}}, {"type": "step_finish", "part": {"tokens": []}},
        {"type": "error", "error": "text"}, {"type": "error", "part": {"error": None}},
        {"type": "reasoning", "part": None}, {"type": "tool_use", "part": {"state": []}},
        {"type": "step_finish", "part": {"tokens": {"cache": {}}}},
        {"type": None, "part": 1}, {1: "int key", "type": "mystery"},
    ]
    for line_no, obj in enumerate(shapes, start=1):
        events = normalize_kilo.normalize(obj, line_no, ctx)
        assert all(contracts.validate(event) == [] for event in events), obj
