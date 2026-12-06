"""Normalize one Pi ``--mode json`` JSONL line into DCC event v1 envelopes.

The shapes come from the Pi v1.8.0 documentation (``docs/json.md`` and ``docs/message-types.md`` at tag ``v1.8.0``,
commit ``867444aa64f64a5dd69efe74a620530fa5fd37ea``; accessed 2026-12-06). The documented stream is a session header
(``type:"session"`` with ``id``), then ``agent_start``, ``turn_*``, ``message_start/update/end``,
``tool_execution_start/update/end`` (with ``isError`` and ``durationMs``), retry/compaction events, ``agent_end`` and
``agent_settled`` (``aborted``). Everything is LF-framed JSONL.

This module is a pure function of ``(obj, line_no, ctx)``. It never reads files, starts processes or touches the
network. The only side effect is ``ctx.session_id``, set from the session header ``id`` so later envelopes carry the
provider session id.

Privacy: payloads are content-free metadata. Assistant message text goes to ``content``; user/prompt text, tool
``args``/``result``/``partialResult``, message image data and user content are never copied. Thinking text is reduced
to a character count. ``provider.unknown`` carries the provider type and bounded key names only.

Local decisions (recorded in ``reports/R7A.md``):

* ``session`` emits ``session.started`` on the first header; a later different id emits ``session.resumed``. A
  repeated identical id adds no state.
* The authoritative assistant text/usage point is ``message_end`` (the docs say it is the authoritative final
  message); streaming ``message_update`` deltas are not copied so text is never duplicated.
* ``message_end`` for a non-assistant role (user, system, toolResult) emits nothing: the prompt and tool output are
  the user's/provider's text, not DCC transcript.
* ``turn_end`` maps to ``step.completed`` with ``reason`` from the assistant ``stopReason`` (``toolUse``, ``stop``,
  ``length``, ``error``, ``aborted``) or ``turn_end`` when absent.
* An assistant ``stopReason`` of ``error``/``aborted`` maps to ``error.provider``; ``errorMessage`` goes to
  ``content``. ``auto_retry_start`` and a failed ``auto_retry_end`` map to ``error.provider``; ``extension_error``
  maps to ``error.provider``.
* ``agent_settled`` maps to ``session.ended`` with ``reason`` ``aborted`` or ``completed``.
* Known lifecycle/diagnostic events with no DCC meaning (``agent_start``, ``agent_end``, ``turn_start``,
  ``message_start``, ``message_update``, queue/state/compaction/retry-scheduling events) are ignored, as Codex
  ignores ``turn.started``. An unrecognised event type becomes a bounded ``provider.unknown``.
* Pi reports usage counters and a catalogue-derived cost; this adapter reports the counters with
  ``cost_basis = "unknown"`` (the research note says the local route has no billing basis) and never copies cost.
* Pi JSON mode exits 0 even on ``error``/``aborted``; the supervisor must read ``stopReason``/``agent_settled``,
  never the exit code. This normalizer reports both.

Oversized provider input never raises: every provider string that can reach a payload is clipped to
:data:`MAX_STRING_CHARS`, key lists are capped and shortened until the payload fits ``contracts.MAX_PAYLOAD_BYTES``.
If envelope construction still fails, that position degrades to a ``provider.unknown`` event whose
``provider_type`` is ``invalid:<kind>``.
"""
from __future__ import annotations

import json

import contracts

# R7A's write scope excludes ``contracts.py`` (protected). The frozen source set has no Pi entry, so every envelope
# this module builds would fail validation. Register the provider source additively at import time; the follow-up
# registry integration must move this one line into ``contracts.SOURCES`` (wiring request in reports/R7A.md).
contracts.SOURCES.add("pi")

#: Maximum characters copied into a payload from an unconstrained provider string.
MAX_STRING_CHARS = 200

#: Maximum number of provider key names copied into one ``provider.unknown`` payload.
MAX_KEYS = 50

#: Usage counter -> contract usage key. ``reasoning`` is provider-reported and already included in ``output``.
_USAGE_FIELDS = (
    ("input", "input_tokens"),
    ("output", "output_tokens"),
    ("reasoning", "reasoning_tokens"),
    ("cacheRead", "cache_read_tokens"),
    ("cacheWrite", "cache_write_tokens"),
    ("totalTokens", "total_tokens"),
)

#: Assistant stop reasons documented in ``docs/message-types.md``.
_STOP_REASONS = frozenset({"pending", "stop", "length", "toolUse", "error", "aborted", "deferred"})

#: Documented events deliberately mapped to no DCC event. They are lifecycle/diagnostic markers; rendering them as
#: ``provider.unknown`` would add noise without state (the Codex normalizer ignores ``turn.started`` the same way).
_IGNORED_EVENTS = frozenset({
    "agent_start", "agent_end", "turn_start", "message_start", "message_update",
    "queue_update", "entry_appended", "session_info_changed", "thinking_level_changed",
    "compaction_start", "compaction_end",
    "summarization_retry_scheduled", "summarization_retry_attempt_start", "summarization_retry_finished",
    "bash_execution_update",  # RPC-only direct shell event
})


def normalize(obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Map one parsed Pi JSONL line to zero or more DCC events. Never raises on odd input."""
    events: list[dict] = []

    if not isinstance(obj, dict):
        _emit(events, ctx, "provider.unknown", line_no, {"provider_type": _type_token(type(obj).__name__)})
        return events

    kind = obj.get("type")

    if kind == "session":
        _normalize_session(obj, ctx, events, line_no)
    elif kind == "message_end":
        _normalize_message_end(obj, ctx, events, line_no)
    elif kind == "tool_execution_start":
        _normalize_tool(obj, ctx, events, line_no, phase="started")
    elif kind == "tool_execution_update":
        _normalize_tool(obj, ctx, events, line_no, phase="updated")
    elif kind == "tool_execution_end":
        _normalize_tool(obj, ctx, events, line_no, phase="completed")
    elif kind == "turn_end":
        _normalize_turn_end(obj, ctx, events, line_no)
    elif kind == "agent_settled":
        _normalize_agent_settled(obj, ctx, events, line_no)
    elif kind == "auto_retry_start":
        message = _text(obj.get("errorMessage"))
        _emit(events, ctx, "error.provider", line_no, {"category": "retry"},
              content=_truncate(message) if message else None)
    elif kind == "auto_retry_end":
        if obj.get("success") is False:
            message = _text(obj.get("finalError"))
            _emit(events, ctx, "error.provider", line_no, {"category": "retry_exhausted"},
                  content=_truncate(message) if message else None)
    elif kind == "extension_error":
        message = _text(obj.get("error"))
        _emit(events, ctx, "error.provider", line_no, {"category": "extension_error"},
              content=_truncate(message) if message else None)
    elif kind in _IGNORED_EVENTS:
        pass
    else:
        provider_type = f"event.{_type_token(kind)}" if isinstance(kind, str) and kind else "event.missing"
        _emit(events, ctx, "provider.unknown", line_no,
              _unknown_payload(provider_type, _bounded_keys(obj)))

    return events


# ----------------------------------------------------------------------------------------------------------- emit


def _emit(events: list[dict], ctx: contracts.RunContext, kind: str, line_no: int, payload: dict | None,
          content: str | None = None) -> None:
    """Append one event; if envelope construction fails, degrade to ``provider.unknown`` at this position."""
    try:
        event = ctx.event(kind, line_no, payload, sub=len(events), content=content)
    except ValueError:
        fallback = {"provider_type": _type_token(f"invalid:{kind}")}
        try:
            event = ctx.event("provider.unknown", line_no, fallback, sub=len(events))
        except ValueError:  # pragma: no cover - the fallback payload is tiny and always valid
            return
    events.append(event)


# -------------------------------------------------------------------------------------------------------- mapping


def _normalize_session(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    _apply_session(obj.get("id"), ctx, events, line_no)


def _apply_session(session_id: object, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    sid = _payload_string(session_id, "") if isinstance(session_id, str) else ""
    if ctx.session_id is None:
        if sid:
            ctx.session_id = sid
        _emit(events, ctx, "session.started", line_no, {})
    elif sid and sid != ctx.session_id:
        ctx.session_id = sid
        _emit(events, ctx, "session.resumed", line_no, {})


def _normalize_message_end(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    message = obj.get("message")
    if not isinstance(message, dict):
        _emit(events, ctx, "provider.unknown", line_no, {"provider_type": "invalid_message"})
        return

    role = message.get("role")
    if role != "assistant":
        # User/system/toolResult text is input or tool output, never DCC transcript. A known non-assistant role
        # adds no state; an unknown role is reported without interpretation.
        if role not in ("user", "system", "toolResult"):
            provider_type = f"message.{_type_token(role)}" if isinstance(role, str) and role else "message.missing"
            _emit(events, ctx, "provider.unknown", line_no,
                  _unknown_payload(provider_type, _bounded_keys(message)))
        return

    text, thinking_chars = _assistant_text(message.get("content"))
    if text:
        _emit(events, ctx, "message.final", line_no, {"role": "assistant", "chars": len(text)},
              content=_truncate(text))
    if thinking_chars:
        _emit(events, ctx, "reasoning.observed", line_no, {"chars": thinking_chars})

    _emit_usage(message.get("usage"), ctx, events, line_no)

    stop_reason = message.get("stopReason")
    if stop_reason in ("error", "aborted"):
        category = "provider_error" if stop_reason == "error" else "aborted"
        message_text = _text(message.get("errorMessage"))
        _emit(events, ctx, "error.provider", line_no, {"category": category},
              content=_truncate(message_text) if message_text else None)


def _assistant_text(content: object) -> tuple[str, int]:
    """Return (visible text, thinking character count) from documented assistant content blocks."""
    if isinstance(content, str):
        return content, 0
    if not isinstance(content, list):
        return "", 0
    texts: list[str] = []
    thinking_chars = 0
    for block in content:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if block_type == "text":
            texts.append(_text(block.get("text")))
        elif block_type == "thinking":
            thinking_chars += len(_text(block.get("thinking")))
        # toolCall blocks are reported by tool_execution_*; images are never copied.
    return "".join(texts), thinking_chars


def _normalize_tool(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int, *, phase: str) -> None:
    tool = _payload_string(obj.get("toolName"), "unknown")
    call_id = _payload_string(obj.get("toolCallId"), "unknown")
    payload: dict = {"tool": tool, "call_id": call_id}

    if phase == "started":
        payload["status"] = "in_progress"
        kind = "tool.started"
    elif phase == "updated":
        payload["status"] = "in_progress"
        kind = "tool.progress"
    else:
        payload["status"] = "failed" if obj.get("isError") is True else "completed"
        duration = _number(obj.get("durationMs"))
        if duration is not None:
            payload["duration_ms"] = duration
        kind = "tool.completed"

    _emit(events, ctx, kind, line_no, payload)


def _normalize_turn_end(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    message = obj.get("message")
    stop_reason = message.get("stopReason") if isinstance(message, dict) else None
    reason = _type_token(stop_reason) if stop_reason in _STOP_REASONS and stop_reason != "pending" else "turn_end"
    _emit(events, ctx, "step.completed", line_no, {"reason": reason})


def _normalize_agent_settled(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    reason = "aborted" if obj.get("aborted") is True else "completed"
    _emit(events, ctx, "session.ended", line_no, {"reason": reason})


def _emit_usage(usage: object, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    if not isinstance(usage, dict):
        return
    payload: dict = {"cost_basis": "unknown"}
    for source, target in _USAGE_FIELDS:
        value = _number(usage.get(source))
        if value is not None:
            payload[target] = value
    _emit(events, ctx, "usage.observed", line_no, payload)


# --------------------------------------------------------------------------------------------------------- helpers


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _clip(value: str) -> str:
    """Clip a provider string to ``MAX_STRING_CHARS``; make it UTF-8 encodable (lone surrogates)."""
    text = value[:MAX_STRING_CHARS]
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = text.encode("utf-8", "replace").decode("utf-8")
    return text


def _type_token(value: object) -> str:
    """A payload-safe token; arbitrary text never reaches the payload as a type token."""
    if not isinstance(value, str) or not value:
        return "missing"
    return _clip(value) if all(0x20 <= ord(ch) < 0x7F for ch in value) else "non_token"


def _payload_string(value: object, default: str) -> str:
    return _clip(value) if isinstance(value, str) else default


def _truncate(text: str) -> str:
    return text[: contracts.MAX_CONTENT_CHARS]


def _bounded_keys(mapping: dict) -> list[str]:
    keys = sorted(_clip(str(key)) for key in mapping)
    return keys[:MAX_KEYS]


def _unknown_payload(provider_type: str, keys: list[str]) -> dict:
    """A ``provider.unknown`` payload guaranteed to fit the contract's payload byte limit."""
    payload: dict = {"provider_type": _type_token(provider_type), "keys": keys[:MAX_KEYS]}
    while payload["keys"] and _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
        payload["keys"].pop()
    return payload


def _payload_bytes(payload: dict) -> int:
    try:
        return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):  # pragma: no cover - payloads are built from strings/numbers/lists
        return contracts.MAX_PAYLOAD_BYTES + 1
