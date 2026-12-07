"""Normalize one ACP run-log line written by ``acp_runner.run_acp_worker`` into DCC event v1 envelopes (D95 §5).

``run_acp_worker`` writes every event the ACP client yields to the run log as one JSON line
``{"nexus_acp": <event>}``. That event is already a contract envelope, but it was built in the ACP client's own
throwaway run context (``acp-<pid>``, no task id or attempt). This module re-binds it to the ingester's
:class:`contracts.RunContext` (task id, attempt, run id, model, log name) so ACP output is stored exactly like the
other providers, and ignores every other line in the log.

The interface is the same pure function as the other normalizers: ``normalize(obj, line_no, ctx) -> list[dict]``.
It never reads files, starts processes, reads credentials or touches the network. The only side effects are
``ctx.session_id`` (learned from the event's ``provider.session_id`` so later envelopes keep it) and the counters
``ctx.acp_rebound`` / ``ctx.acp_skipped`` / ``ctx.acp_coalesced``, plus the coalescing buffer
``ctx.acp_pending_message`` described below.

Local decisions:

* Re-binding keeps the ACP event's ``kind``, ``payload``, ``content`` and its client ``observed_at_utc``; it replaces
  the envelope identity with the context it is given and lets :meth:`contracts.RunContext.event` rebuild the
  idempotency key, so re-ingesting the same run log never duplicates events.
* Content stays in ``content``. The payload is copied unchanged and is never augmented with event text; a content
  string longer than the contract limit is clipped to :data:`contracts.MAX_CONTENT_CHARS`.
* Chunk coalescing (D111, R15A). ACP streams an agent message as many ``message.final`` chunks: one real turn
  produced 334 of them. Consecutive chunks of the *same* message role are therefore one message: the first chunk
  starts a pending event on ``ctx.acp_pending_message``, each following chunk accumulates into it (``payload.chars``
  is the run total, ``content`` keeps the first ``MAX_CONTENT_CHARS`` of the joined text, and
  ``ctx.acp_coalesced`` counts every absorbed chunk), and the event is returned when the run ends. A run ends at
  any other event, at a message chunk of a different role, and at a line this module must skip. ``flush(ctx)``
  returns and clears the pending event; the ingester should call it at the end of a batch (see the report for
  R15A: ``ingest.py`` is outside this task's write scope and does not call it yet).
* Reasoning chunks are coalesced the same way but without storing text: consecutive ``reasoning.observed`` events
  after the first are dropped and counted (reasoning content is not kept anyway).
* Unknown event shapes are counted in ``ctx.acp_skipped`` and skipped, never raised: a ``nexus_acp`` value that is not
  an object, a missing/non-string ``kind``, a non-object ``payload``, a non-string ``content``, or a kind/payload the
  contract refuses. Lines without ``nexus_acp`` are ignored silently because they belong to another stream.
"""
from __future__ import annotations

import contracts

# The ACP normalizer registry key is ``acp``. Register the source additively at import time like the other provider
# normalizers (``contracts.py`` is protected); the follow-up registry integration may move it into
# ``contracts.SOURCES`` (wiring request in reports/R11B.md).
contracts.SOURCES.add("acp")

#: A provider session id is opaque but bounded; the same bound the ACP client validates against.
MAX_SESSION_ID_CHARS = 256


def normalize(obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Re-bind one ``{"nexus_acp": event}`` line to ``ctx``; return zero or more events. Never raises."""
    if not isinstance(obj, dict) or "nexus_acp" not in obj:
        return []  # a line from another stream, not an ACP event

    event = obj.get("nexus_acp")
    if not isinstance(event, dict):
        pending = flush(ctx)  # every nexus_acp line ends a pending message run
        _skip(ctx)
        return pending

    kind = event.get("kind")
    payload = event.get("payload", {})
    content = event.get("content")
    if not isinstance(kind, str) or not kind or not isinstance(payload, dict) \
            or (content is not None and not isinstance(content, str)):
        pending = flush(ctx)
        _skip(ctx)
        return pending

    _learn_session(event, ctx)

    if kind == "message.final" and isinstance(content, str):
        # A message chunk is coalescible only with the immediately preceding chunk of the same role.
        role = payload.get("role")
        pending = getattr(ctx, "acp_pending_message", None)
        if pending is not None and isinstance(role, str) and pending["role"] == role:
            _accumulate_message(ctx, content)
            ctx.acp_last_kind = kind
            return []
        out = flush(ctx)  # a chunk of another role starts a new message
        ctx.acp_last_kind = kind
        try:
            _start_message(ctx, line_no, payload, content, event)
        except ValueError:  # unregistered kind, payload too large, or otherwise refused by the contract
            _skip(ctx)
        return out

    out = flush(ctx)  # any other event ends the pending message run
    if kind == "reasoning.observed" and getattr(ctx, "acp_last_kind", None) == kind:
        # D111: the agent streams thoughts chunk by chunk (18,766 events in one 5-minute real turn); consecutive
        # reasoning chunks are one observation. Counted, content not stored (reasoning content is not kept anyway).
        ctx.acp_coalesced = int(getattr(ctx, "acp_coalesced", 0)) + 1
        return out
    ctx.acp_last_kind = kind
    observed = event.get("observed_at_utc")
    observed_at_utc = observed if isinstance(observed, str) and observed else None
    try:
        rebound = ctx.event(kind, line_no, dict(payload), sub=0,
                            content=_clip_content(content), observed_at_utc=observed_at_utc)
    except ValueError:  # unregistered kind, payload too large, or otherwise refused by the contract
        _skip(ctx)
        return out

    ctx.acp_rebound = int(getattr(ctx, "acp_rebound", 0)) + 1
    return out + [rebound]


def flush(ctx: contracts.RunContext) -> list[dict]:
    """End the pending message run and return its coalesced event (or ``[]`` when none is pending).

    The normalizer is per-line, so a run that reaches the end of an ingestion batch stays pending on ``ctx`` until
    this is called. The ingester owns that call: it must flush before it appends the batch (``ingest.py`` is outside
    this task's write scope; the required change is described in ``reports/R15A.md``).
    """
    pending = getattr(ctx, "acp_pending_message", None)
    if pending is None:
        return []
    ctx.acp_pending_message = None
    ctx.acp_rebound = int(getattr(ctx, "acp_rebound", 0)) + 1
    return [pending["event"]]


#: The ingester only receives the normalizer callable, not this module. Expose the batch-end hook on the callable so
#: a generic ``getattr(normalize, "flush", None)`` (one per provider) can drain a pending run before the batch is
#: appended. The ACP normalizer is registered un-wrapped in ``normalize.NORMALIZERS``, so the attribute stays
#: reachable there (the wiring change in ``ingest.py`` is out of this task's write scope; see reports/R15A.md).
normalize.flush = flush  # type: ignore[attr-defined]


def _start_message(ctx: contracts.RunContext, line_no: int, payload: dict, content: str, event: dict) -> None:
    """Build the envelope for a new message run and hold it on ``ctx`` until the run ends."""
    run_payload = dict(payload)
    run_payload["chars"] = len(content)  # the run total, not one chunk's declared size
    observed = event.get("observed_at_utc")
    observed_at_utc = observed if isinstance(observed, str) and observed else None
    rebound = ctx.event("message.final", line_no, run_payload, sub=0,
                        content=_clip_content(content), observed_at_utc=observed_at_utc)
    role = run_payload.get("role")
    ctx.acp_pending_message = {"event": rebound, "role": role if isinstance(role, str) else None,
                               "chars": len(content), "content": rebound["content"] or ""}


def _accumulate_message(ctx: contracts.RunContext, text: str) -> None:
    """Append one continuation chunk to the pending run, keeping the contract's content cap."""
    pending = ctx.acp_pending_message
    pending["chars"] += len(text)
    if len(pending["content"]) < contracts.MAX_CONTENT_CHARS:
        pending["content"] = (pending["content"] + text)[: contracts.MAX_CONTENT_CHARS]
    pending["event"]["content"] = pending["content"]
    pending["event"]["payload"]["chars"] = pending["chars"]
    ctx.acp_coalesced = int(getattr(ctx, "acp_coalesced", 0)) + 1


def _learn_session(event: dict, ctx: contracts.RunContext) -> None:
    """Carry the ACP session id into the ingester context; the payload/content never need it again."""
    provider = event.get("provider")
    session_id = provider.get("session_id") if isinstance(provider, dict) else None
    if isinstance(session_id, str) and session_id:
        ctx.session_id = session_id[:MAX_SESSION_ID_CHARS]


def _clip_content(text: str | None) -> str | None:
    return None if text is None else text[: contracts.MAX_CONTENT_CHARS]


def _skip(ctx: contracts.RunContext) -> None:
    ctx.acp_skipped = int(getattr(ctx, "acp_skipped", 0)) + 1
