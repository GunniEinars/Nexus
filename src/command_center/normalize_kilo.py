"""Kilo 7.8.40 ``run --format json`` line normalizer (DCC-01 wave 1, N1).

One pure function maps a parsed Kilo JSON line to zero or more DCC v1 events, exactly as the Kilo table in
``docs/architecture/DCC-01_STATE_AND_EVENTS.md`` section 5 describes. There is no I/O here: the ingester owns
byte offsets, complete-line handling and the store. ``contracts`` owns the envelope, idempotency keys, timestamps
and payload/content limits.

The function never raises on odd input. Missing or wrongly typed structures are treated as absent so every
recognised line still yields the event the mapping calls for, with documented defaults. Every provider-supplied
string placed in a payload is clipped to :data:`_STR_CAP`, so a hostile line cannot push a payload over
``contracts.MAX_PAYLOAD_BYTES``. As a final safety net, if building any envelope nevertheless raises ``ValueError``,
the line degrades to a single ``provider.unknown`` event whose ``provider_type`` is ``invalid:<failed kind>``
(clipped), rather than raising.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import contracts

# provider.unknown metadata is free-form, so cap it hard: payloads must stay under MAX_PAYLOAD_BYTES.
_TYPE_CAP = 200
_KEY_CAP = 100
_MAX_KEYS = 50
# Any provider-supplied string that lands in a payload is clipped to this many characters.
_STR_CAP = 200



def normalize(obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Map one parsed Kilo line to DCC events (possibly none). Never raises, never touches I/O."""
    descriptors: list[tuple[str, dict, str | None]] = []
    observed = _observed_at(obj) if isinstance(obj, dict) else None

    if not isinstance(obj, dict):
        # Not a parsed JSON object at all: report the Python type name only.
        descriptors.append(("provider.unknown", {"provider_type": _clip(type(obj).__name__, _TYPE_CAP)}, None))
        return _emit(ctx, line_no, descriptors, observed)

    # The first line that carries a session id establishes the session; later lines never start it again.
    if ctx.session_id is None:
        session_id = obj.get("sessionID")
        if isinstance(session_id, str) and session_id:
            ctx.session_id = session_id
            descriptors.append(("session.started", {}, None))

    event_type = obj.get("type")
    part = _as_dict(obj.get("part"))

    if event_type == "step_start":
        pass
    elif event_type == "tool_use":
        descriptors.append(_tool_completed(part))
    elif event_type == "text":
        text = _part_text(part)
        descriptors.append(("message.final", {"role": "assistant", "chars": len(text)}, _truncate(text)))
    elif event_type == "reasoning":
        descriptors.append(("reasoning.observed", {"chars": len(_part_text(part))}, None))
    elif event_type == "step_finish":
        descriptors.extend(_step_finish(part))
    elif event_type == "error":
        descriptors.append(_error(obj, part))
    else:
        descriptors.append(_unknown(event_type, obj))

    return _emit(ctx, line_no, descriptors, observed)


# ----------------------------------------------------------------------------------------------------------- emit


def _emit(ctx: contracts.RunContext, line_no: int, descriptors: list[tuple[str, dict, str | None]],
          observed: str | None) -> list[dict]:
    """Build envelopes in order; ``sub`` follows the returned order so keys are unique per line.

    Final safety net: if any envelope is still rejected (``ValueError`` from ``contracts``), discard the line's
    events and return one ``provider.unknown`` saying which kind failed. That keeps the "never raises" promise
    even if a future mapping change lets an oversized value through.
    """
    events = []
    for sub, (kind, payload, content) in enumerate(descriptors):
        try:
            events.append(ctx.event(kind, line_no, payload, sub=sub, content=content, observed_at_utc=observed))
        except ValueError:
            provider_type = _clip(f"invalid:{kind}", _TYPE_CAP)
            return [ctx.event("provider.unknown", line_no, {"provider_type": provider_type}, sub=0,
                              observed_at_utc=observed)]
    return events


# -------------------------------------------------------------------------------------------------------- mapping


def _tool_completed(part: dict) -> tuple[str, dict, str | None]:
    state = _as_dict(part.get("state"))
    tool = _payload_string(part.get("tool"), "unknown")
    call_id = _payload_string(part.get("callID"), "")
    status = _payload_string(state.get("status"), "unknown")
    payload: dict = {"tool": tool, "call_id": call_id, "status": status}

    timing = _as_dict(state.get("time"))
    end, start = timing.get("end"), timing.get("start")
    if _is_number(end) and _is_number(start):
        payload["duration_ms"] = end - start

    # Only the human-readable title may become content: never input, output or metadata.
    title = state.get("title")
    content = _truncate(title) if isinstance(title, str) and title else None
    return "tool.completed", payload, content


def _step_finish(part: dict) -> list[tuple[str, dict, str | None]]:
    raw_reason = part.get("reason")
    reason = _clip(raw_reason, _STR_CAP) if isinstance(raw_reason, str) and raw_reason else "unknown"
    completed = ("step.completed", {"reason": reason}, None)

    usage: dict = {"cost_basis": "provider_reported"}
    tokens = _as_dict(part.get("tokens"))
    for key, path in (("input_tokens", ("input",)), ("output_tokens", ("output",)),
                      ("reasoning_tokens", ("reasoning",)), ("cache_read_tokens", ("cache", "read")),
                      ("cache_write_tokens", ("cache", "write"))):
        value = _dig(tokens, path)
        if _is_number(value):
            usage[key] = value
    cost = part.get("cost")
    if _is_number(cost):
        usage["cost"] = cost
    # Kilo does not state a currency for its per-step cost, so no currency key is emitted.
    return [completed, ("usage.observed", usage, None)]


def _error(obj: dict, part: dict) -> tuple[str, dict, str | None]:
    names = (_as_dict(obj.get("error")), _as_dict(part.get("error")))
    category = "unknown"
    for error in names:
        candidate = error.get("name")
        if isinstance(candidate, str) and candidate:
            category = _clip(candidate, _STR_CAP)
            break
    content = None
    for error in names:
        message = error.get("message")
        if isinstance(message, str) and message:
            content = _truncate(message)
            break
    return "error.provider", {"category": category}, content


def _unknown(event_type: object, obj: dict) -> tuple[str, dict, None]:
    if isinstance(event_type, str) and event_type:
        provider_type = event_type
    elif event_type is None:
        provider_type = "missing"
    else:
        provider_type = _safe_str(event_type) or "missing"
    keys = sorted({_safe_str(key) for key in obj.keys()})
    payload = {"provider_type": _clip(provider_type, _TYPE_CAP), "keys": keys[:_MAX_KEYS]}
    # Pathological key names (long or multi-byte) must still leave a contract-valid payload.
    while payload["keys"] and _payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
        payload["keys"].pop()
    return "provider.unknown", payload, None


# --------------------------------------------------------------------------------------------------------- helpers


def _observed_at(obj: object) -> str | None:
    """ISO-8601 UTC with milliseconds and ``Z`` from Kilo's ``timestamp`` (ms epoch), or None if unusable."""
    if not isinstance(obj, dict):
        return None
    timestamp = obj.get("timestamp")
    if not _is_number(timestamp):
        return None
    try:
        moment = datetime.fromtimestamp(timestamp / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _as_dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _dig(mapping: dict, path: tuple[str, ...]) -> object:
    current: object = mapping
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _is_number(value: object) -> bool:
    # bool is an int subclass, but a JSON boolean is not a count or a duration.
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _payload_string(value: object, default: str) -> str:
    """A provider string that goes into a payload: clipped, or ``default`` when the value is not a string."""
    return _clip(value, _STR_CAP) if isinstance(value, str) else default


def _part_text(part: dict) -> str:
    text = part.get("text")
    return text if isinstance(text, str) else ""


def _truncate(text: str) -> str:
    return text[: contracts.MAX_CONTENT_CHARS]


def _clip(text: str, cap: int) -> str:
    return text[:cap]


def _safe_str(value: object) -> str:
    try:
        return str(value)
    except Exception:  # pragma: no cover - only for exotic objects with a broken __str__
        return type(value).__name__


def _payload_bytes(payload: dict) -> int:
    try:
        return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):  # pragma: no cover - payload is always built from strings/numbers
        return contracts.MAX_PAYLOAD_BYTES + 1
