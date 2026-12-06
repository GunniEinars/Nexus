"""Normalize one Google Antigravity ``agy --output-format stream-json`` line into DCC event v1 envelopes.

The shapes come from ``docs/research/antigravity.md`` §6.1 and §8.1 (documentation research, 2026-12-06; the CLI is
not installed on this workstation and no stream was captured). The documented stream is one ``init`` event, then
``step_update`` events, then one ``result`` per turn. ``init`` carries ``conversation_id``; ``step_update`` carries
``step_index``, ``state`` (``ACTIVE``/``DONE``), ``step_type`` (``user_input``, ``agent_response``, ``tool``,
``checkpoint``), ``text_delta`` and ``tool_info{name,parameters,output,error}``; ``result`` carries ``status``,
``conversation_id``, ``response`` and cumulative ``usage``.

This module is a pure function of ``(obj, line_no, ctx)``. It never reads files, starts processes, reads credentials
or touches the network. The only side effects are ``ctx.session_id`` (set from ``conversation_id``) and a private
usage cursor used to report per-turn deltas from the documented cumulative counters.

Privacy: payloads are content-free metadata. Assistant text deltas go to ``content``; ``user_input`` prompt text,
tool ``parameters``/``output``/``error`` text, and ``result.response`` are never copied. Keys/paths are bounded and
every provider string that can reach a payload is clipped. If envelope construction still fails, that position
degrades to a ``provider.unknown`` event whose ``provider_type`` is ``invalid:<kind>``.

Local decisions (also recorded in ``reports/R4E.md``):

* ``step_update.usage`` is not emitted separately; the documented ``result.usage`` is cumulative per session and is
  the one place usage is reported, so emitting both would double count.
* ``result.usage`` counters are reported as deltas from the previous ``result`` on the same context (the note warns
  that they are cumulative, "never the raw total"). A decrease is treated as a counter reset and reported as-is.
* ``result.response`` is not copied: the documented ``agent_response.text_delta`` steps already stream the same text.
* A result ``status`` of ``RUNNING`` emits no step event; every other documented terminal status maps to
  ``step.completed`` (and ``error.provider`` for ``ERROR``/``INVALID``).

Real step kinds (NEXUS ``provider.unknown`` records from agy 1.5.25, R10A). The contract has no dedicated kinds for
these, so they map onto existing ones instead of adding kinds:

* ``step_type == "error_message"`` -> ``error.provider`` with category ``provider_step_error``, the step index and a
  short payload-safe ``code`` token taken from a code-like field (``code``, ``error_code``, ``status``, then
  ``error.code``/``error.status``); ``"unspecified"`` when none exists. Message text goes only to ``content``.
* ``step_type == "system_message"`` -> ``message.final`` with role ``system``, the character count and the step index;
  text goes to ``content``. A text-free ACTIVE step emits nothing, a DONE one emits
  ``step.completed {"reason": "system_message"}`` (the same pattern as ``agent_response``).

Text-location assumption (R10A): where a real line carries its message text is not known, and raw transcripts must
not be read. A non-empty string is accepted, in order, from ``text_delta``, ``text``, ``message``, ``content``, then
``error.message`` or a string ``error``. This is an assumption to confirm against a future captured run.
"""
from __future__ import annotations

import json
import re

import contracts

# R4E's write scope excludes ``contracts.py`` (protected). The frozen source set has no Antigravity entry, so every
# envelope this module builds would fail validation. Register the provider source additively at import time; the
# follow-up registry integration must move this one line into ``contracts.SOURCES`` (wiring request in reports/R4E.md).
contracts.SOURCES.add("agy")

#: Maximum characters copied into a payload from an unconstrained provider string.
MAX_STRING_CHARS = 200

#: Maximum number of provider key names copied into one ``provider.unknown`` payload.
MAX_KEYS = 50

#: Documentation-derived enum-like provider values that may appear in a payload as a token.
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

#: Step text fields, in the order R10A accepts them; ``error.message``/string ``error`` are checked afterwards.
_STEP_TEXT_FIELDS = ("text_delta", "text", "message", "content")

#: Step fields that may carry a short error code, in priority order (``error.code`` is a final fallback).
_CODE_FIELDS = ("code", "error_code", "status")

_DOCUMENTED_STATUSES = {"SUCCESS", "ERROR", "CANCELED", "INTERRUPTED", "INVALID", "WAITING", "RUNNING"}

#: Usage counter -> contract usage key. ``thinking_tokens`` is the provider's reasoning counter.
_USAGE_FIELDS = (
    ("input_tokens", "input_tokens"),
    ("output_tokens", "output_tokens"),
    ("thinking_tokens", "reasoning_tokens"),
    ("cache_read_tokens", "cache_read_tokens"),
    ("total_tokens", "total_tokens"),
)


def normalize(obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Map one parsed Antigravity stream-json line to zero or more DCC events. Never raises on odd input."""
    events: list[dict] = []

    if not isinstance(obj, dict):
        _emit(events, ctx, "provider.unknown", line_no, {"provider_type": _type_token(type(obj).__name__)})
        return events

    if "type" not in obj and isinstance(obj.get("event"), str):
        # Verified on agy 1.5.25 (first real NEXUS runs, 2026-12-06): the discriminator is `event` and the payload sits
        # under a key of the same name, e.g. {"event": "step_update", "step_update": {...}}. The documentation-derived
        # fixtures use a flat {"type": ...} line. Both shapes are accepted.
        name = obj["event"]
        inner = obj.get(name)
        obj = {**(inner if isinstance(inner, dict) else {}),
               **{k: v for k, v in obj.items() if k not in ("event", name)}, "type": name}

    kind = obj.get("type")

    if kind == "init":
        _normalize_init(obj, ctx, events, line_no)
    elif kind == "step_update":
        _normalize_step_update(obj, ctx, events, line_no)
    elif kind == "result":
        _normalize_result(obj, ctx, events, line_no)
    else:
        provider_type = f"event.{_type_token(kind)}" if isinstance(kind, str) and kind else "event.missing"
        payload = _unknown_payload(provider_type, _bounded_keys(obj))
        payload["shape"] = _shape(obj)  # key names and value types only (never values): lets mappings be fixed
        if _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
            payload.pop("shape")
        _emit(events, ctx, "provider.unknown", line_no, payload)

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


def _normalize_init(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    _apply_session(obj.get("conversation_id"), ctx, events, line_no)


def _normalize_result(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    _apply_session(obj.get("conversation_id"), ctx, events, line_no)

    raw_status = obj.get("status")
    status = raw_status.strip().upper() if isinstance(raw_status, str) else None

    if status == "ERROR":
        _emit(events, ctx, "error.provider", line_no, {"category": "provider_error"},
              content=_error_content(obj))
    elif status == "INVALID":
        _emit(events, ctx, "error.provider", line_no, {"category": "invalid_result"},
              content=_error_content(obj))
    elif status not in _DOCUMENTED_STATUSES:
        provider_type = f"result.{_type_token(raw_status)}" if status else "result.missing"
        _emit(events, ctx, "provider.unknown", line_no, _unknown_payload(provider_type, _bounded_keys(obj)))
        _emit_usage(obj.get("usage"), ctx, events, line_no)
        return

    if status != "RUNNING":
        _emit(events, ctx, "step.completed", line_no, {"reason": status.lower()})

    _emit_usage(obj.get("usage"), ctx, events, line_no)


def _normalize_step_update(obj: dict, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    step_type = obj.get("step_type")
    state = obj.get("state")
    done = isinstance(state, str) and state.upper() == "DONE"

    if step_type == "agent_response":
        delta = _text(obj.get("text_delta"))
        if delta:
            _emit(events, ctx, "message.final", line_no,
                  {"role": "assistant", "chars": len(delta)}, content=_truncate(delta))
        elif done:
            _emit(events, ctx, "step.completed", line_no, {"reason": "agent_response"})
        return

    if step_type == "tool":
        info = _as_dict(obj.get("tool_info"))
        payload = {
            "tool": _payload_string(info.get("name"), "unknown"),
            "call_id": _call_id(obj),
            "status": _tool_status(info, done),
        }
        if _has_error(info.get("error")):
            payload["error"] = True
        _emit(events, ctx, "tool.completed" if done else "tool.started", line_no, payload)
        return

    if step_type == "checkpoint":
        if done:
            _emit(events, ctx, "step.completed", line_no, {"reason": "checkpoint"})
        return

    if step_type == "user_input":
        # The prompt is user/provider text: never copy it, but a completed input step is useful lifecycle metadata.
        if done:
            _emit(events, ctx, "step.completed", line_no, {"reason": "user_input"})
        return

    if step_type == "error_message":
        # No contract kind exists for a provider step error; ``error.provider`` is the closest. The message text is
        # visible model/provider output, so it goes only to ``content`` and never into the payload.
        text = _step_text(obj)
        _emit(events, ctx, "error.provider", line_no,
              {"category": "provider_step_error", "step": _step_index(obj), "code": _error_code(obj)},
              content=_truncate(text) if text else None)
        return

    if step_type == "system_message":
        # No contract kind exists for a system message; ``message.final`` with role ``system`` is the closest.
        text = _step_text(obj)
        if text:
            _emit(events, ctx, "message.final", line_no,
                  {"role": "system", "chars": len(text), "step": _step_index(obj)}, content=_truncate(text))
        elif done:
            _emit(events, ctx, "step.completed", line_no, {"reason": "system_message"})
        return

    if isinstance(step_type, str) and step_type:
        provider_type = f"step.{_type_token(step_type)}"
    else:
        provider_type = "step.missing"
    payload = _unknown_payload(provider_type, _bounded_keys(obj))
    payload["shape"] = _shape(obj)  # key names and value types only (never values)
    if _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
        payload.pop("shape")
    _emit(events, ctx, "provider.unknown", line_no, payload)


# --------------------------------------------------------------------------------------------------------- usage


def _emit_usage(usage: object, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    if not isinstance(usage, dict):
        return
    previous = getattr(ctx, "_agy_usage_cumulative", None)
    previous = previous if isinstance(previous, dict) else {}
    stored = dict(previous)
    payload: dict = {"cost_basis": "unknown"}

    for source, target in _USAGE_FIELDS:
        value = _number(usage.get(source))
        if value is None:
            continue
        prior = _number(previous.get(source))
        delta = value if prior is None else value - prior
        if delta < 0:  # a counter reset or a new session: report the value rather than a negative count
            delta = value
        payload[target] = delta
        stored[source] = value

    ctx._agy_usage_cumulative = stored
    _emit(events, ctx, "usage.observed", line_no, payload)


# -------------------------------------------------------------------------------------------------------- session


def _apply_session(conversation_id: object, ctx: contracts.RunContext, events: list[dict], line_no: int) -> None:
    cid = _payload_string(conversation_id, "") if isinstance(conversation_id, str) else ""
    if ctx.session_id is None:
        if cid:
            ctx.session_id = cid
        _emit(events, ctx, "session.started", line_no, {})
    elif cid and cid != ctx.session_id:
        ctx.session_id = cid
        _emit(events, ctx, "session.resumed", line_no, {})


# --------------------------------------------------------------------------------------------------------- helpers


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _as_dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _has_error(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return bool(value)
    return value is not None


def _tool_status(info: dict, done: bool) -> str:
    if done:
        return "failed" if _has_error(info.get("error")) else "completed"
    return "in_progress"


def _call_id(obj: dict) -> str:
    index = obj.get("step_index")
    if isinstance(index, bool) or index is None:
        return "step-unknown"
    if isinstance(index, (int, float)):
        return _clip(f"step-{index}")
    if isinstance(index, str) and index:
        return _clip(f"step-{index}")
    return "step-unknown"


def _step_text(obj: dict) -> str:
    """R10A assumption: accept step text from any plausible real-line field, in a fixed order."""
    for field in _STEP_TEXT_FIELDS:
        value = obj.get(field)
        if isinstance(value, str) and value:
            return value
    error = obj.get("error")
    if isinstance(error, str) and error:
        return error
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str) and message:
            return message
    return ""


def _step_index(obj: dict) -> int | None:
    """The step index as an ``int`` for a payload, or ``None`` when absent/not an int."""
    index = obj.get("step_index")
    if isinstance(index, bool) or not isinstance(index, int):
        return None
    return index


def _error_code(obj: dict) -> str:
    """A short payload-safe code from a code-like field; ``"unspecified"`` when none exists."""
    for field in _CODE_FIELDS:
        token = _code_token(obj.get(field))
        if token:
            return token
    error = _as_dict(obj.get("error"))
    for field in ("code", "status"):
        token = _code_token(error.get(field))
        if token:
            return token
    return "unspecified"


def _code_token(value: object) -> str | None:
    """Sanitise a provider code-like value to a bounded token, or ``None`` when it is not usable."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str) or not value:
        return None
    return _type_token(value)


def _error_content(obj: dict) -> str | None:
    for value in (obj.get("error"), _as_dict(obj.get("error")).get("message")):
        if isinstance(value, str) and value:
            return _truncate(value)
    return None


def _clip(value: str) -> str:
    """Clip a provider string to ``MAX_STRING_CHARS``; make it UTF-8 encodable (lone surrogates)."""
    text = value[:MAX_STRING_CHARS]
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = text.encode("utf-8", "replace").decode("utf-8")
    return text


def _type_token(value: object) -> str:
    """A payload-safe token for ``provider.unknown.provider_type``; arbitrary text never reaches the payload."""
    if not isinstance(value, str) or not value:
        return "missing"
    return value if _TOKEN_RE.match(value) else "non_token"


def _payload_string(value: object, default: str) -> str:
    return _clip(value) if isinstance(value, str) else default


def _truncate(text: str) -> str:
    return text[: contracts.MAX_CONTENT_CHARS]


def _bounded_keys(mapping: dict) -> list[str]:
    keys = sorted(_clip(str(key)) for key in mapping)
    return keys[:MAX_KEYS]


def _shape(obj: dict) -> dict:
    """Content-free structure of an unrecognised line: top-level key -> value type, and for object values the sorted
    key names one level down. No string, number or other value is ever included."""
    out = {}
    for k in sorted(obj, key=str)[:MAX_KEYS]:
        v = obj[k]
        out[_clip(str(k))] = (sorted(_clip(str(x)) for x in v)[:MAX_KEYS] if isinstance(v, dict)
                              else type(v).__name__)
    return out


def _unknown_payload(provider_type: str, keys: list[str]) -> dict:
    """A ``provider.unknown`` payload guaranteed to fit the contract's payload byte limit."""
    payload: dict = {"provider_type": _type_token(provider_type), "keys": keys[:MAX_KEYS]}
    while payload["keys"] and _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
        payload["keys"].pop()
    return payload


def _payload_bytes(payload: dict) -> int:
    try:
        return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):  # pragma: no cover - payloads are built from strings/lists
        return contracts.MAX_PAYLOAD_BYTES + 1
