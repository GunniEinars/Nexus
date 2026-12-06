"""Normalize one Codex CLI 0.174.0 ``codex exec --json`` line into DCC event v1 envelopes.

The event schema is the one implemented by the pinned open-source release
``openai/codex`` tag ``rust-v0.174.0`` (commit ``2d42293d1d32079068f1e4ed8aa70fdbf146ec01``):
``codex-rs/exec/src/exec_events.rs`` defines the top-level ``thread.started``, ``turn.started``,
``turn.completed``, ``turn.failed``, ``item.started``/``item.updated``/``item.completed`` and ``error``
events. ``--json`` (alias ``--experimental-json``) makes stdout a JSON Lines stream.

This module is a pure function of ``(obj, line_no, ctx)``. It never reads files, starts processes or touches
the network. The only side effect is ``ctx.session_id``, set from the first ``thread.started.thread_id`` so later
envelopes carry the provider session id.

Privacy: payloads are content-free metadata. Assistant message text goes to ``content``; command text,
``aggregated_output``, MCP arguments/results, web-search queries, collab prompts and reasoning text are never
copied. File changes expose paths only, as the event contract permits names/ids but no file content.

Local decisions (recorded in ``reports/R2D.md``):

* ``session.started`` is emitted for the first ``thread.started``; a later, different thread id emits
  ``session.resumed``. A repeated identical id emits nothing (the stream is one thread).
* ``turn.started`` maps to no event; ``turn.completed`` maps to ``step.completed`` plus ``usage.observed``.
  Codex reports token counts but no cost or currency, so ``cost_basis`` is ``unknown``.
* ``turn.failed`` maps to ``error.provider`` plus ``step.completed``; the error message goes to ``content``.
* ``item.started``/``item.updated``/``item.completed`` map by ``item.type``. ``agent_message`` completes as
  ``message.final``; ``reasoning`` completes as ``reasoning.observed`` with a character count only;
  ``command_execution``, ``file_change``, ``mcp_tool_call``, ``collab_tool_call`` and ``web_search`` map to
  ``tool.started``/``tool.progress``/``tool.completed``. A known-but-unmapped item type (``todo_list``) and an
  unknown item type both become bounded ``provider.unknown`` events.
* Codex stream lines carry no timestamp, so ``observed_at_utc`` is the ingestion time supplied by
  :class:`contracts.RunContext`.

Oversized provider input never raises: every provider string that can reach a payload is clipped to
:data:`MAX_STRING_CHARS`, key/path lists are capped and then shortened until the payload fits
``contracts.MAX_PAYLOAD_BYTES``. If envelope construction still fails, that position degrades to a
``provider.unknown`` event whose ``provider_type`` is ``invalid:<kind>``.
"""
from __future__ import annotations

import json

import contracts

# R2D's write scope excludes ``contracts.py``, but the frozen source set has no Codex entry, so every envelope
# this module builds would fail validation. Register the provider source additively at import time; the follow-up
# registry integration must move this one line into ``contracts.SOURCES`` (recorded in reports/R2D.md). R4D keeps
# the stopgap because ``contracts.py`` is still protected; the principal must still wire the source and
# ``normalize.NORMALIZERS`` (see reports/R4D.md).
contracts.SOURCES.add("codex")

#: Maximum characters copied into a payload from an unconstrained provider string.
MAX_STRING_CHARS = 200

#: Maximum number of provider key names or file paths copied into one payload.
MAX_KEYS = 50

#: Status vocabulary observed in ``exec_events.rs``.
_TOOL_STATUSES = {"in_progress", "completed", "failed", "declined"}


def normalize(obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Map one parsed Codex exec JSONL line to zero or more DCC events. Never raises on odd input."""
    events: list[dict] = []

    if not isinstance(obj, dict):
        _emit(events, ctx, "provider.unknown", line_no, {"provider_type": type(obj).__name__})
        return events

    kind = obj.get("type")

    if kind == "thread.started":
        _normalize_thread_started(obj, ctx, events, line_no)
    elif kind == "turn.started":
        pass  # the turn beginning carries no DCC state of its own
    elif kind == "turn.completed":
        _normalize_turn_completed(obj, ctx, events, line_no)
    elif kind == "turn.failed":
        _normalize_turn_failed(obj, ctx, events, line_no)
    elif kind in ("item.started", "item.updated", "item.completed"):
        phase = kind.split(".", 1)[1]
        _normalize_item(obj, phase, ctx, events, line_no)
    elif kind == "error":
        message = _text(obj.get("message"))
        _emit(events, ctx, "error.provider", line_no, {"category": "provider_error"},
              content=_truncate(message) if message else None)
    else:
        provider_type = _clip(kind) if isinstance(kind, str) and kind else "missing"
        _emit(events, ctx, "provider.unknown", line_no, _unknown_payload(provider_type, _bounded_keys(obj)))

    return events


# ----------------------------------------------------------------------------------------------------------- emit


def _emit(events: list[dict], ctx: contracts.RunContext, kind: str, line_no: int, payload: dict | None,
          content: str | None = None) -> None:
    """Append one event; if envelope construction fails, degrade to ``provider.unknown`` at this position."""
    try:
        event = ctx.event(kind, line_no, payload, sub=len(events), content=content)
    except ValueError:
        fallback = {"provider_type": _clip(f"invalid:{kind}")}
        try:
            event = ctx.event("provider.unknown", line_no, fallback, sub=len(events))
        except ValueError:  # pragma: no cover - the fallback payload is tiny and always valid
            return
    events.append(event)


# -------------------------------------------------------------------------------------------------------- mapping


def _normalize_thread_started(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    thread_id = obj.get("thread_id")
    thread_id = _clip(thread_id) if isinstance(thread_id, str) and thread_id else None

    if ctx.session_id is None:
        if thread_id is not None:
            ctx.session_id = thread_id
        _emit(events, ctx, "session.started", line_no, {})
    elif thread_id is not None and thread_id != ctx.session_id:
        ctx.session_id = thread_id
        _emit(events, ctx, "session.resumed", line_no, {})
    # A repeated thread.started for the same id adds no state.


def _normalize_turn_completed(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    _emit(events, ctx, "step.completed", line_no, {"reason": "turn_completed"})

    usage_payload: dict = {"cost_basis": "unknown"}
    usage = obj.get("usage")
    if isinstance(usage, dict):
        for target, source in (("input_tokens", "input_tokens"),
                               ("output_tokens", "output_tokens"),
                               ("reasoning_tokens", "reasoning_output_tokens"),
                               ("cache_read_tokens", "cached_input_tokens"),
                               ("cache_write_tokens", "cache_write_input_tokens")):
            value = _number(usage.get(source))
            if value is not None:
                usage_payload[target] = value
    _emit(events, ctx, "usage.observed", line_no, usage_payload)


def _normalize_turn_failed(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    error = obj.get("error")
    message = _text(error.get("message")) if isinstance(error, dict) else ""
    _emit(events, ctx, "error.provider", line_no, {"category": "turn_failed"},
          content=_truncate(message) if message else None)
    _emit(events, ctx, "step.completed", line_no, {"reason": "turn_failed"})


def _normalize_item(obj: dict, phase: str, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    item = obj.get("item")
    if not isinstance(item, dict):
        _emit(events, ctx, "provider.unknown", line_no, {"provider_type": "invalid_item"})
        return

    item_type = item.get("type")
    if not isinstance(item_type, str) or not item_type:
        _emit(events, ctx, "provider.unknown", line_no, _unknown_payload("item.missing", _bounded_keys(item)))
        return

    call_id = _payload_string(item.get("id"), "")

    if item_type == "agent_message":
        if phase == "completed":
            text = _text(item.get("text"))
            _emit(events, ctx, "message.final", line_no, {"role": "assistant", "chars": len(text)},
                  content=_truncate(text))
        return

    if item_type == "reasoning":
        if phase == "completed":
            _emit(events, ctx, "reasoning.observed", line_no, {"chars": len(_text(item.get("text")))})
        return

    if item_type == "command_execution":
        payload = {"tool": "command_execution", "call_id": call_id,
                   "status": _status(item.get("status"))}
        if phase == "completed" and _is_number(item.get("exit_code")):
            payload["exit_code"] = item["exit_code"]
        _emit_tool(events, ctx, phase, line_no, payload)
        return

    if item_type == "file_change":
        payload = {"tool": "file_change", "call_id": call_id, "status": _status(item.get("status")),
                   "paths": _bounded_paths(item.get("changes"))}
        _emit_tool(events, ctx, phase, line_no, payload)
        return

    if item_type == "mcp_tool_call":
        payload = {"tool": "mcp_tool_call", "call_id": call_id, "status": _status(item.get("status")),
                   "server": _payload_string(item.get("server"), ""),
                   "mcp_tool": _payload_string(item.get("tool"), "")}
        _emit_tool(events, ctx, phase, line_no, payload)
        return

    if item_type == "collab_tool_call":
        payload = {"tool": "collab_tool_call", "call_id": call_id, "status": _status(item.get("status")),
                   "collab_tool": _payload_string(item.get("tool"), "")}
        _emit_tool(events, ctx, phase, line_no, payload)
        return

    if item_type == "web_search":
        query = _text(item.get("query"))
        payload = {"tool": "web_search", "call_id": call_id,
                   "status": "in_progress" if phase == "started" else "completed",
                   "query_chars": len(query)}
        _emit_tool(events, ctx, phase, line_no, payload)
        return

    if item_type == "error":
        message = _text(item.get("message"))
        _emit(events, ctx, "error.provider", line_no, {"category": "item_error"},
              content=_truncate(message) if message else None)
        return

    # A known item type with no DCC mapping (todo_list) and genuinely unknown item types are both reported
    # without interpretation, with bounded key names only.
    _emit(events, ctx, "provider.unknown", line_no,
          _unknown_payload(f"item.{item_type}", _bounded_keys(item)))


def _emit_tool(events: list[dict], ctx: contracts.RunContext, phase: str, line_no: int, payload: dict) -> None:
    payload = _fit_payload(payload)
    kind = {"started": "tool.started", "updated": "tool.progress", "completed": "tool.completed"}[phase]
    _emit(events, ctx, kind, line_no, payload)


# --------------------------------------------------------------------------------------------------------- helpers


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _status(value: object) -> str:
    if isinstance(value, str) and value in _TOOL_STATUSES:
        return value
    return "unknown"


def _clip(value: str) -> str:
    """Clip a provider string to ``MAX_STRING_CHARS``; make it UTF-8 encodable (lone surrogates)."""
    text = value[:MAX_STRING_CHARS]
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = text.encode("utf-8", "replace").decode("utf-8")
    return text


def _payload_string(value: object, default: str) -> str:
    return _clip(value) if isinstance(value, str) else default


def _truncate(text: str) -> str:
    return text[: contracts.MAX_CONTENT_CHARS]


def _bounded_keys(mapping: dict) -> list[str]:
    keys = sorted(_clip(str(key)) for key in mapping)
    return keys[:MAX_KEYS]


def _bounded_paths(changes: object) -> list[str]:
    if not isinstance(changes, list):
        return []
    paths = []
    for change in changes:
        if isinstance(change, dict):
            path = change.get("path")
            if isinstance(path, str) and path:
                paths.append(_clip(path))
        if len(paths) >= MAX_KEYS:
            break
    return paths


def _unknown_payload(provider_type: str, keys: list[str]) -> dict:
    """A ``provider.unknown`` payload guaranteed to fit the contract's payload byte limit."""
    payload: dict = {"provider_type": _clip(provider_type), "keys": keys[:MAX_KEYS]}
    while payload["keys"] and _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
        payload["keys"].pop()
    return payload


def _fit_payload(payload: dict) -> dict:
    """Trim a bounded list field until the payload fits the contract's byte limit."""
    for key in ("paths", "keys"):
        values = payload.get(key)
        if not isinstance(values, list):
            continue
        while values and _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
            values.pop()
    return payload


def _payload_bytes(payload: dict) -> int:
    try:
        return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):  # pragma: no cover - payloads are built from strings/numbers/lists
        return contracts.MAX_PAYLOAD_BYTES + 1
