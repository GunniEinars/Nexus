"""``normalize_acp`` tests: re-binding synthetic ``{"nexus_acp": event}`` lines to the ingester context.

Every input is built in this file (no captured run, no provider, no network). The envelope helper uses
``contracts.make_event`` exactly as ``acp.AcpClient`` does, so the fixtures have the shape the runner logs.
"""
from __future__ import annotations

import json

import pytest

import contracts
import normalize_acp

OBSERVED = "2026-12-06T12:00:00.000Z"


def make_ctx(provider: str = "kilo", task: str | None = "T1", attempt: int | None = 1,
             run: str = "T1-1", model: str | None = "m1") -> contracts.RunContext:
    return contracts.RunContext("p1", task, attempt, run, provider, model, "worker", f"{run}.jsonl")


def envelope(kind: str = "message.final", payload: dict | None = None, content: str | None = None,
             session: str | None = "acp-session-1", task: str | None = "CLIENT", attempt: int | None = 9,
             run: str = "CLIENT-9", chosen_observed: str | None = OBSERVED) -> dict:
    if payload is None:
        payload = {"role": "assistant", "chars": len(content or "")}
    return contracts.make_event(kind, project_id="acp", source="kilo", actor_role="worker", payload=payload,
                                task_id=task, attempt=attempt, run_id=run, provider="kilo", model=None,
                                session_id=session, observed_at_utc=chosen_observed, content=content)


def one(event: dict, line_no: int = 1, ctx: contracts.RunContext | None = None) -> tuple[contracts.RunContext, list]:
    ctx = ctx or make_ctx()
    return ctx, normalize_acp.normalize({"nexus_acp": event}, line_no, ctx)


# ------------------------------------------------------------------------------------------------- re-binding


def test_nexus_acp_line_is_rebound_to_the_given_context():
    text = "hello from the agent"
    original = envelope(content=text)
    ctx, events = one(original, line_no=5)

    assert len(events) == 1
    event = events[0]
    assert event["kind"] == "message.final"
    assert event["payload"] == original["payload"]
    assert event["content"] == text
    # the ingest context wins over the client's throwaway identity
    assert event["task_id"] == "T1"
    assert event["attempt"] == 1
    assert event["run_id"] == "T1-1"
    assert event["provider"]["model"] == "m1"  # envelope provider comes from RunContext
    assert event["event_id"] != original["event_id"]
    assert event["idempotency_key"] == "T1-1:5:0"
    assert event["raw_ref"] == {"log": "T1-1.jsonl", "line": 5}
    assert event["source"] == "kilo"
    assert event["observed_at_utc"] == OBSERVED  # the client's observation time is kept
    assert contracts.validate(event) == []
    assert ctx.session_id == "acp-session-1"
    assert ctx.acp_rebound == 1
    assert getattr(ctx, "acp_skipped", 0) == 0


def test_content_stays_in_content_and_never_enters_the_payload():
    text = "SECRET-AGENT-TEXT"
    original = envelope(payload={"role": "assistant", "chars": len(text)}, content=text)
    _, events = one(original)

    assert events[0]["payload"] == {"role": "assistant", "chars": len(text)}
    assert text not in json.dumps(events[0]["payload"])
    assert events[0]["content"] == text
    assert events[0]["visibility"] == "transcript"


def test_event_without_content_is_project_local():
    original = envelope(kind="tool.started", payload={"tool": "read_file", "call_id": "call-1"}, content=None)
    _, events = one(original)

    assert events[0]["content"] is None
    assert events[0]["visibility"] == "project_local"


def test_extra_sibling_keys_on_the_log_line_are_ignored():
    original = envelope(content="ok")
    ctx = make_ctx()
    events = normalize_acp.normalize({"nexus_acp": original, "noise": True}, 1, ctx)

    assert len(events) == 1 and events[0]["content"] == "ok"


def test_provider_acp_is_a_registered_source():
    original = envelope(content="ok")
    ctx, events = one(original, ctx=make_ctx(provider="acp"))

    assert len(events) == 1
    assert events[0]["source"] == "acp"
    assert contracts.validate(events[0]) == []


# -------------------------------------------------------------------------------------------------- session id


def test_session_id_is_learned_and_carried_to_later_events():
    ctx = make_ctx()
    first = envelope(content="one", session="session-abc")
    second = envelope(content="two", session=None)  # a later event may omit it

    out1 = normalize_acp.normalize({"nexus_acp": first}, 1, ctx)
    out2 = normalize_acp.normalize({"nexus_acp": second}, 2, ctx)

    assert ctx.session_id == "session-abc"
    assert out1[0]["provider"]["session_id"] == "session-abc"
    assert out2[0]["provider"]["session_id"] == "session-abc"


def test_a_changed_session_id_updates_the_context():
    ctx = make_ctx()
    normalize_acp.normalize({"nexus_acp": envelope(content="a", session="s1")}, 1, ctx)
    normalize_acp.normalize({"nexus_acp": envelope(content="b", session="s2")}, 2, ctx)
    assert ctx.session_id == "s2"


# ------------------------------------------------------------------------------------------- ignored lines


@pytest.mark.parametrize("obj", [{}, {"type": "session/update"}, {"event": "step_update"}, [], ["nexus_acp"],
                                 "text", 7, None])
def test_lines_without_nexus_acp_are_ignored_without_counting(obj):
    ctx = make_ctx()
    assert normalize_acp.normalize(obj, 1, ctx) == []
    assert getattr(ctx, "acp_skipped", 0) == 0
    assert getattr(ctx, "acp_rebound", 0) == 0


# ------------------------------------------------------------------------------------------ unknown shapes


@pytest.mark.parametrize("obj", [
    {"nexus_acp": None},
    {"nexus_acp": []},
    {"nexus_acp": "event"},
    {"nexus_acp": {}},                                                   # missing kind
    {"nexus_acp": {"kind": 5, "payload": {}}},                           # non-string kind
    {"nexus_acp": {"kind": "", "payload": {}}},                          # empty kind
    {"nexus_acp": {"kind": "message.final", "payload": None}},           # non-object payload
    {"nexus_acp": {"kind": "message.final", "payload": ["x"]}},
    {"nexus_acp": {"kind": "message.final", "payload": {"role": "assistant", "chars": 1}, "content": 5}},
    {"nexus_acp": {"kind": "not.a.kind", "payload": {}}},                # unregistered kind
    {"nexus_acp": {"kind": "message.final", "payload": {}}},             # missing required payload keys
    {"nexus_acp": {"kind": "provider.unknown",
                   "payload": {"provider_type": "x", "blob": "y" * (contracts.MAX_PAYLOAD_BYTES + 10)}}},
])
def test_unknown_event_shapes_are_counted_and_skipped(obj):
    ctx = make_ctx()
    assert normalize_acp.normalize(obj, 1, ctx) == []
    assert ctx.acp_skipped == 1
    assert getattr(ctx, "acp_rebound", 0) == 0


def test_one_skip_per_bad_line():
    ctx = make_ctx()
    for line_no in range(1, 4):
        normalize_acp.normalize({"nexus_acp": {"kind": "not.a.kind", "payload": {}}}, line_no, ctx)
    assert ctx.acp_skipped == 3


# ---------------------------------------------------------------------------------------------- robustness


def test_oversize_content_is_clipped_not_dropped():
    text = "x" * (contracts.MAX_CONTENT_CHARS + 10)
    event = {"kind": "message.final", "payload": {"role": "assistant", "chars": len(text)}, "content": text}
    ctx, events = one(event)

    assert len(events) == 1
    assert len(events[0]["content"]) == contracts.MAX_CONTENT_CHARS
    assert contracts.validate(events[0]) == []


def test_non_string_observed_at_falls_back_to_ingestion_time():
    event = {"kind": "message.final", "payload": {"role": "assistant", "chars": 0},
             "content": None, "observed_at_utc": 123}
    _, events = one(event)

    assert isinstance(events[0]["observed_at_utc"], str)
    assert events[0]["observed_at_utc"] != 123


def test_reingesting_the_same_log_yields_identical_keys():
    original = envelope(content="again")
    _, first = one(original, line_no=7, ctx=make_ctx())
    _, second = one(original, line_no=7, ctx=make_ctx())

    assert [e["idempotency_key"] for e in first] == [e["idempotency_key"] for e in second]
    assert [e["kind"] for e in first] == [e["kind"] for e in second]


def test_two_lines_get_distinct_idempotency_keys():
    ctx = make_ctx()
    out1 = normalize_acp.normalize({"nexus_acp": envelope(content="a")}, 1, ctx)
    out2 = normalize_acp.normalize({"nexus_acp": envelope(content="b")}, 2, ctx)

    assert out1[0]["idempotency_key"] == "T1-1:1:0"
    assert out2[0]["idempotency_key"] == "T1-1:2:0"
    assert ctx.acp_rebound == 2


def test_consecutive_reasoning_chunks_are_coalesced_into_one_observation():
    """D111: a real ACP turn streamed 18,766 thought chunks; consecutive ones are one event (counted)."""
    import contracts
    import normalize_acp
    ctx = contracts.RunContext("p", "T1", 1, "T1-1", "acp", "deepseek/deepseek-flash", "worker", "T1-1.jsonl")
    def line(kind, n):
        payload = {"chars": 7} if kind == "reasoning.observed" else {"role": "assistant", "chars": 7}
        return {"nexus_acp": {"kind": kind, "payload": payload, "content": f"chunk {n}"}}
    out = []
    for n, kind in enumerate(["reasoning.observed"] * 5 + ["message.final"] + ["reasoning.observed"] * 3):
        out += normalize_acp.normalize(line(kind, n), n + 1, ctx)
    assert [e["kind"] for e in out] == ["reasoning.observed", "message.final", "reasoning.observed"]
    assert ctx.acp_coalesced == 6
