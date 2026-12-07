"""Normalize one ACP run-log line written by ``acp_runner.run_acp_worker`` into DCC event v1 envelopes (D95 §5).

``run_acp_worker`` writes every event the ACP client yields to the run log as one JSON line
``{"nexus_acp": <event>}``. That event is already a contract envelope, but it was built in the ACP client's own
throwaway run context (``acp-<pid>``, no task id or attempt). This module re-binds it to the ingester's
:class:`contracts.RunContext` (task id, attempt, run id, model, log name) so ACP output is stored exactly like the
other providers, and ignores every other line in the log.

The interface is the same pure function as the other normalizers: ``normalize(obj, line_no, ctx) -> list[dict]``.
It never reads files, starts processes, reads credentials or touches the network. The only side effects are
``ctx.session_id`` (learned from the event's ``provider.session_id`` so later envelopes keep it) and the counters
``ctx.acp_rebound`` / ``ctx.acp_skipped``.

Local decisions:

* Re-binding keeps the ACP event's ``kind``, ``payload``, ``content`` and its client ``observed_at_utc``; it replaces
  the envelope identity with the context it is given and lets :meth:`contracts.RunContext.event` rebuild the
  idempotency key, so re-ingesting the same run log never duplicates events.
* Content stays in ``content``. The payload is copied unchanged and is never augmented with event text; a content
  string longer than the contract limit is clipped to :data:`contracts.MAX_CONTENT_CHARS`.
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
    """Re-bind one ``{"nexus_acp": event}`` line to ``ctx``; return zero or one event. Never raises."""
    if not isinstance(obj, dict) or "nexus_acp" not in obj:
        return []  # a line from another stream, not an ACP event

    event = obj.get("nexus_acp")
    if not isinstance(event, dict):
        _skip(ctx)
        return []

    kind = event.get("kind")
    payload = event.get("payload", {})
    content = event.get("content")
    if not isinstance(kind, str) or not kind or not isinstance(payload, dict) \
            or (content is not None and not isinstance(content, str)):
        _skip(ctx)
        return []

    _learn_session(event, ctx)
    if kind == "reasoning.observed" and getattr(ctx, "acp_last_kind", None) == kind:
        # D111: the agent streams thoughts chunk by chunk (18,766 events in one 5-minute real turn); consecutive
        # reasoning chunks are one observation. Counted, content not stored (reasoning content is not kept anyway).
        ctx.acp_coalesced = int(getattr(ctx, "acp_coalesced", 0)) + 1
        return []
    ctx.acp_last_kind = kind
    observed = event.get("observed_at_utc")
    observed_at_utc = observed if isinstance(observed, str) and observed else None
    try:
        rebound = ctx.event(kind, line_no, dict(payload), sub=0,
                            content=_clip_content(content), observed_at_utc=observed_at_utc)
    except ValueError:  # unregistered kind, payload too large, or otherwise refused by the contract
        _skip(ctx)
        return []

    ctx.acp_rebound = int(getattr(ctx, "acp_rebound", 0)) + 1
    return [rebound]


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
