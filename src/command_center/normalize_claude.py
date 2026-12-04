"""Normalize one Claude Code 2.1.336 ``stream-json`` line into DCC event v1 envelopes.

The mapping is specified by the design record
``docs/architecture/DCC-01_STATE_AND_EVENTS.md`` §5 (Claude table). This module is a pure function of
``(obj, line_no, ctx)``: it never reads files, starts processes or touches the network. The only side effect is the
run state the ingester lets the normalizer keep on the supplied :class:`contracts.RunContext`:

* ``ctx.session_id`` — first ``session_id`` seen on any line type;
* ``ctx.model`` — the model named by ``system``/``init`` (so ``provider.model`` is exactly what was observed);
  if the observed string exceeds :data:`MAX_STRING_CHARS` the clipped value is stored on ``ctx`` as well;
* ``ctx.api_key_source`` — ``apiKeySource`` from ``system``/``init`` (chooses the usage ``cost_basis``), clipped
  to the same cap;
* ``ctx.claude_tools`` — call id -> tool name remembered from ``tool_use`` blocks so a later ``tool_result`` can
  name the tool without copying any tool input or result text. A ``tool_progress`` line may also use this map when it
  carries no ``tool_name`` of its own.

``tool_progress`` (top-level ``type: "tool_progress"``, a long-running-tool heartbeat) maps to exactly one
``tool.progress`` event with ``tool`` (``tool_name`` when a non-empty string, else the name remembered for
``tool_use_id``, else ``"unknown"``), ``call_id`` (``tool_use_id`` when a string, else ``""``) and ``elapsed_s``
(``elapsed_time_seconds`` only when it is a real number, never a bool; otherwise omitted). ``description`` is free
text and is never copied; ``heartbeat``, ``parent_tool_use_id``, ``uuid`` and ``written_at`` are not copied either.
For these lines ``observed_at_utc`` comes from ``written_at`` when it is a parseable UTC timestamp, else from
``timestamp``.

Privacy: payloads are content-free metadata. Visible assistant text goes to ``content`` (transcript visibility);
tool inputs, tool result text, ``wire_tool_inputs``, ``tool_use_result``, ``tool_result_meta``, ``cwd`` and the
``tool_progress`` ``description`` are never copied. ``reasoning.observed`` carries only a character count because Claude does not expose visible thinking text
in these fixtures (``thinking`` is empty); reasoning is never invented.

Decisions taken locally (documented in ``reports/N2.md``):

* The ``result`` text is **omitted** (neither payload nor content): it can echo tool output and the payload must
  stay content-free.
* ``message.final`` ``chars`` is the length of the observed text; ``content`` is that text truncated to
  ``contracts.MAX_CONTENT_CHARS``.
* ``resource.observed`` copies only a small allow-list of scalar rate-limit status keys, so ids such as ``uuid`` and
  ``session_id`` never leak into a payload.
* A timestamp is accepted only when it is timezone-aware with a zero UTC offset; anything else yields ``None`` and
  ``contracts`` fills ``observed_at_utc``.

Oversized provider input never raises: every provider-supplied string that can reach a payload (``provider_type``,
block type, tool name, call id, model, permission mode, API-key source, result reason/category, rate-limit string
values and key names) is clipped to :data:`MAX_STRING_CHARS`; ``keys`` lists are capped at :data:`MAX_KEYS` entries
and then shortened until the payload fits ``contracts.MAX_PAYLOAD_BYTES``. As a final safety net, if envelope
construction still raises ``ValueError``, that position is replaced by a ``provider.unknown`` event whose
``provider_type`` is ``"invalid:<kind>"`` (clipped), so ``sub`` stays ``0..n-1`` over the returned list.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import contracts

#: Maximum characters copied into a payload from an unconstrained provider string.
MAX_STRING_CHARS = 200

#: Maximum number of provider key names copied into a ``provider.unknown`` payload (also bounded by bytes).
MAX_KEYS = 50

#: Top-level ``rate_limit_event`` keys that may be copied as metadata (scalars only).
_RATE_LIMIT_KEYS = (
    "status",
    "rateLimitType",
    "resetsAt",
    "overageStatus",
    "overageResetsAt",
    "isUsingOverage",
)

#: ``result.usage`` key -> DCC token key.
_USAGE_KEYS = (
    ("input_tokens", "input_tokens"),
    ("output_tokens", "output_tokens"),
    ("cache_read_tokens", "cache_read_input_tokens"),
    ("cache_write_tokens", "cache_creation_input_tokens"),
)


def _observed_at(value: object) -> str | None:
    """Return ``value`` as a ``...Z`` UTC timestamp, or ``None`` when it is not a parseable UTC ISO-8601 time."""
    if not isinstance(value, str):
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        dt = datetime.fromisoformat(text)
    except (ValueError, OverflowError):
        return None
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        return None
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _number(value: object) -> int | float | None:
    """Numeric provider value, excluding booleans (which are ``int`` subclasses in Python)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _scalar(value: object) -> bool:
    return isinstance(value, (str, int, float, bool))


def _clip(value: str) -> str:
    """Clip a provider-supplied string to ``MAX_STRING_CHARS``; make it UTF-8 encodable (lone surrogates)."""
    text = value[:MAX_STRING_CHARS]
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        text = text.encode("utf-8", "replace").decode("utf-8")
    return text


def _bounded_keys(mapping: dict) -> list[str]:
    keys = sorted(_clip(str(key)) for key in mapping)
    return keys[:MAX_KEYS]


def _unknown_payload(provider_type: str, keys: list[str]) -> dict:
    """A ``provider.unknown`` payload that is guaranteed to fit the contract's payload byte limit."""
    payload: dict = {"provider_type": _clip(provider_type), "keys": keys[:MAX_KEYS]}
    while payload["keys"] and len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) \
            > contracts.MAX_PAYLOAD_BYTES:
        payload["keys"].pop()
    return payload


def _tool_name(block: dict) -> str:
    name = block.get("name")
    return _clip(name) if isinstance(name, str) and name else "unknown"


def _call_id(value: object) -> str:
    return _clip(value) if isinstance(value, str) else ""


def _cost_basis(ctx: contracts.RunContext) -> str:
    source = getattr(ctx, "api_key_source", None)
    if source == "none":
        return "estimated_subscription"
    if isinstance(source, str) and source:
        return "provider_reported"
    return "unknown"


def _remember_tool(ctx: contracts.RunContext, call_id: str, name: str) -> None:
    tools = getattr(ctx, "claude_tools", None)
    if not isinstance(tools, dict):
        tools = {}
        ctx.claude_tools = tools
    tools[call_id] = name


def _known_tool(ctx: contracts.RunContext, call_id: str) -> str:
    tools = getattr(ctx, "claude_tools", None)
    if isinstance(tools, dict):
        name = tools.get(call_id)
        if isinstance(name, str) and name:
            return name
    return "unknown"


def normalize(obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Map one parsed Claude line to zero or more DCC events. Never raises on odd input."""
    events: list[dict] = []

    if not isinstance(obj, dict):
        _emit(events, ctx, "provider.unknown", line_no, {"provider_type": type(obj).__name__}, None, None)
        return events

    # Run state from any line type, applied before building this line's events.
    session_id = obj.get("session_id")
    if isinstance(session_id, str) and session_id and ctx.session_id is None:
        ctx.session_id = session_id

    kind = obj.get("type")
    # Claude 2.1.336 stamps its stream lines with ``written_at`` (init, result, tool_progress, ...); use it so
    # observed_at_utc is when the provider wrote the line, not when DCC ingested it (D29). Fallback: timestamp.
    observed_at_utc = _observed_at(obj.get("written_at"))
    if observed_at_utc is None:
        observed_at_utc = _observed_at(obj.get("timestamp"))

    def emit(kind: str, payload: dict | None = None, content: str | None = None) -> None:
        _emit(events, ctx, kind, line_no, payload, content, observed_at_utc)

    if kind == "system":
        _normalize_system(obj, ctx, emit)
    elif kind == "assistant":
        _normalize_assistant(obj, ctx, emit)
    elif kind == "user":
        _normalize_user(obj, ctx, emit)
    elif kind == "result":
        _normalize_result(obj, ctx, emit)
    elif kind == "rate_limit_event":
        _normalize_rate_limit(obj, emit)
    elif kind == "tool_progress":
        _normalize_tool_progress(obj, ctx, emit)
    else:
        provider_type = _clip(kind) if isinstance(kind, str) and kind else "missing"
        emit("provider.unknown", _unknown_payload(provider_type, _bounded_keys(obj)))

    return events


def _emit(events: list[dict], ctx: contracts.RunContext, kind: str, line_no: int, payload: dict | None,
          content: str | None, observed_at_utc: str | None) -> None:
    """Append one event; if envelope construction still fails, degrade to ``provider.unknown`` at this position."""
    try:
        event = ctx.event(kind, line_no, payload, sub=len(events), content=content,
                          observed_at_utc=observed_at_utc)
    except ValueError:
        fallback = {"provider_type": _clip(f"invalid:{kind}")}
        try:
            event = ctx.event("provider.unknown", line_no, fallback, sub=len(events), observed_at_utc=observed_at_utc)
        except ValueError:  # pragma: no cover - the fallback payload is tiny and always valid
            return
    events.append(event)


def _normalize_system(obj: dict, ctx: contracts.RunContext, emit) -> None:
    if obj.get("subtype") != "init":
        return  # other system subtypes are ignored (rate_limit_event is a top-level type)
    payload: dict = {}
    model = obj.get("model")
    if isinstance(model, str):
        model = _clip(model)
        if model != ctx.model:
            ctx.model = model
        payload["model"] = model
    api_key_source = obj.get("apiKeySource")
    if isinstance(api_key_source, str):
        api_key_source = _clip(api_key_source)
        ctx.api_key_source = api_key_source
        payload["api_key_source"] = api_key_source
    permission_mode = obj.get("permissionMode")
    if isinstance(permission_mode, str):
        payload["permission_mode"] = _clip(permission_mode)
    servers = obj.get("mcp_servers")
    if isinstance(servers, list):
        payload["mcp_server_count"] = len(servers)
    tools = obj.get("tools")
    if isinstance(tools, list):
        payload["tool_count"] = len(tools)
    emit("session.started", payload)


def _normalize_assistant(obj: dict, ctx: contracts.RunContext, emit) -> None:
    message = obj.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        blocks: list = [{"type": "text", "text": content}]
    elif isinstance(content, list):
        blocks = content
    else:
        return
    for block in blocks:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if block_type == "text":
            text = _text(block.get("text"))
            emit("message.final", {"role": "assistant", "chars": len(text)}, text[:contracts.MAX_CONTENT_CHARS])
        elif block_type == "tool_use":
            call_id = _call_id(block.get("id"))
            name = _tool_name(block)
            _remember_tool(ctx, call_id, name)
            emit("tool.started", {"tool": name, "call_id": call_id})
        elif block_type == "thinking":
            thinking = block.get("thinking")
            chars = len(thinking) if isinstance(thinking, str) else 0
            emit("reasoning.observed", {"chars": chars})
        else:
            name = _clip(block_type) if isinstance(block_type, str) and block_type else "missing"
            emit("provider.unknown", _unknown_payload(f"assistant.{name}", _bounded_keys(block)))


def _normalize_user(obj: dict, ctx: contracts.RunContext, emit) -> None:
    message = obj.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "tool_result":
            continue
        call_id = _call_id(block.get("tool_use_id"))
        status = "error" if block.get("is_error") is True else "completed"
        emit("tool.completed", {"tool": _known_tool(ctx, call_id), "call_id": call_id, "status": status})


def _normalize_result(obj: dict, ctx: contracts.RunContext, emit) -> None:
    subtype = obj.get("subtype")
    reason = _clip(subtype) if isinstance(subtype, str) and subtype else "unknown"
    is_error = obj.get("is_error") is True

    ended: dict = {"reason": reason, "is_error": is_error}
    num_turns = obj.get("num_turns")
    if isinstance(num_turns, int) and not isinstance(num_turns, bool):
        ended["num_turns"] = num_turns
    emit("session.ended", ended)

    usage_payload: dict = {"cost_basis": _cost_basis(ctx)}
    usage = obj.get("usage")
    if isinstance(usage, dict):
        for target, source in _USAGE_KEYS:
            value = _number(usage.get(source))
            if value is not None:
                usage_payload[target] = value
        details = usage.get("output_tokens_details")
        if isinstance(details, dict):
            value = _number(details.get("thinking_tokens"))
            if value is not None:
                usage_payload["reasoning_tokens"] = value
    cost = _number(obj.get("total_cost_usd"))
    if cost is not None:
        usage_payload["cost"] = cost
        usage_payload["currency"] = "USD"
    emit("usage.observed", usage_payload)

    if is_error:
        emit("error.provider", {"category": reason})


def _normalize_tool_progress(obj: dict, ctx: contracts.RunContext, emit) -> None:
    """Map a long-running-tool heartbeat to one content-free ``tool.progress`` event."""
    call_id = _call_id(obj.get("tool_use_id"))
    tool_name = obj.get("tool_name")
    if isinstance(tool_name, str) and tool_name:
        tool = _clip(tool_name)
    else:
        tool = _known_tool(ctx, call_id)
    payload: dict = {"tool": tool, "call_id": call_id}
    elapsed = _number(obj.get("elapsed_time_seconds"))
    if elapsed is not None:
        payload["elapsed_s"] = elapsed
    emit("tool.progress", payload)


def _normalize_rate_limit(obj: dict, emit) -> None:
    payload: dict = {"resource": "rate_limit"}
    for key in _RATE_LIMIT_KEYS:
        value = obj.get(key)
        if key in obj and _scalar(value):
            payload[key] = _clip(value) if isinstance(value, str) else value
    emit("resource.observed", payload)
