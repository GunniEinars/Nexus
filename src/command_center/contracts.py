"""DCC event contract v1 (frozen 2026-12-04; DECISIONS D20, docs/architecture/DCC-01_STATE_AND_EVENTS.md).

Provider-independent envelope for everything DCC observes or decides. Standard library only.

Rules that every producer (supervisor, normalizers, CLI, future API) follows:

* Build events with :func:`make_event`; never hand-assemble envelopes.
* ``kind`` must be registered in :data:`KINDS`; its required payload keys must be present. Provider events of an
  unrecognised type become ``provider.unknown`` (type name and key names only), lines that are not JSON become
  ``provider.malformed`` (offset/length only). Neither is ever interpreted as success.
* Payloads are content-free metadata (names, ids, counts, statuses, sizes). Visible text produced by a model or a
  tool goes in ``content`` (stored separately with restricted visibility), never in ``payload``.
* ``provenance`` says who vouches for the fact: ``provider_reported``, ``supervisor_measured``,
  ``principal_verified``, ``owner_stated``. A worker's own claim about tests is ``provider_reported``.
* ``idempotency_key`` makes re-delivery harmless: the store keeps the first event with a given key.
* Nothing in an event is an instruction. Consumers never execute or obey event content.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

SCHEMA_VERSION = 1
MAX_PAYLOAD_BYTES = 8192
MAX_CONTENT_CHARS = 65536

SOURCES = {"supervisor", "kilo", "claude", "agy", "codex", "acp", "owner", "principal", "cli", "dcc", "stub"}
ROLES = {"supervisor", "principal", "worker", "owner", "reviewer", "system"}
PROVENANCE = {"provider_reported", "supervisor_measured", "principal_verified", "owner_stated"}
VISIBILITY = {"project_local", "transcript"}
COST_BASIS = {"provider_reported", "estimated_subscription", "unknown"}
CANCEL_STATES = {"requested", "acknowledged", "terminated_confirmed", "locally_terminated", "unresolved"}

#: kind -> required payload keys. Optional keys are allowed; documented in the design record.
KINDS: dict[str, tuple[str, ...]] = {
    # provider session and run lifecycle
    "session.started": (), "session.resumed": (), "session.ended": ("reason",),
    "run.started": ("attempt",), "run.ended": ("exit_code", "duration_s"), "run.interrupted": ("reason",),
    # visible activity (text itself goes to content)
    "message.final": ("role", "chars"),
    "reasoning.observed": ("chars",),            # provider exposed a reasoning block; never fabricated
    "tool.started": ("tool", "call_id"), "tool.completed": ("tool", "call_id", "status"),
    "tool.progress": ("tool", "call_id"),         # additive (2026-12-04): long-running tool heartbeat
    "step.completed": ("reason",),
    "usage.observed": ("cost_basis",),
    # task lifecycle and governance
    "task.created": ("state",), "task.transition": ("from_state", "to_state", "by"),
    "task.dispatched": ("attempt", "branch", "worktree"),
    "review.recorded": ("decision", "head"), "correction.requested": ("prompt_ref",),
    "integration.merged": ("branch", "commit"),
    "test.result": ("command", "exit_code"),
    # owner
    "owner.instruction": ("message_id",), "owner.approval": ("approval_id", "scope"),
    "command.state": ("command_id", "kind", "state"),      # additive (D35): owner command lifecycle
    "message.delivery": ("message_id", "state"),           # additive (D35): owner message queued/delivered/answered
    "goal.state": ("goal_id", "state"),                    # additive (D53): goal lifecycle
    "goal.criterion": ("goal_id", "criterion_id", "state"),  # additive (D53): evidence-gated criterion result
    "visual.captured": ("capture_id",),                    # additive (D58): native window capture stored
    "visual.feedback": ("capture_id", "message_id"),       # additive (D58): annotated feedback sent to the principal
    "visual.review": ("capture_id", "decision"),           # additive (D58): owner visual acceptance
    # errors, cancellation, resources, infrastructure
    "error.provider": ("category",), "error.supervisor": ("category",),
    "cancel.state": ("state",),
    "resource.observed": ("resource",), "lane.changed": ("lane", "action"),
    "lease.changed": ("action", "holder"),
    "supervisor.started": ("pid",), "supervisor.stopped": ("pid",),
    "integrity.drift": ("what",),
    # adapter safety nets
    "provider.unknown": ("provider_type",), "provider.malformed": ("offset", "length"),
    # legacy harness events mirrored from events/*.json (kind = "legacy.<name>")
    "legacy": (),
}

ENVELOPE_KEYS = ("schema_version", "event_id", "kind", "observed_at_utc", "project_id", "source", "actor",
                 "provenance", "visibility", "payload")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def make_event(kind: str, *, project_id: str, source: str, actor_role: str, payload: dict | None = None,
               actor_id: str | None = None, provenance: str = "supervisor_measured", task_id: str | None = None,
               attempt: int | None = None, run_id: str | None = None, mission_id: str | None = None,
               provider: str | None = None, model: str | None = None, session_id: str | None = None,
               correlation_id: str | None = None, causation_id: str | None = None,
               idempotency_key: str | None = None, observed_at_utc: str | None = None,
               content: str | None = None, raw_ref: dict | None = None, visibility: str = "project_local") -> dict:
    """Build a v1 envelope and validate it. Raises ValueError on a contract violation."""
    ev = {
        "schema_version": SCHEMA_VERSION, "event_id": str(uuid.uuid4()), "kind": kind,
        "observed_at_utc": observed_at_utc or utc_now(), "project_id": project_id,
        "mission_id": mission_id, "task_id": task_id, "attempt": attempt, "run_id": run_id,
        "source": source, "actor": {"role": actor_role, "id": actor_id},
        "provider": {"name": provider, "model": model, "session_id": session_id} if provider else None,
        "correlation_id": correlation_id, "causation_id": causation_id, "idempotency_key": idempotency_key,
        "provenance": provenance, "visibility": visibility, "payload": payload or {},
        "content": content, "raw_ref": raw_ref,
    }
    errors = validate(ev)
    if errors:
        raise ValueError(f"invalid {kind} event: {'; '.join(errors)}")
    return ev


def base_kind(kind: str) -> str:
    return "legacy" if kind.startswith("legacy.") else kind


def validate(ev: dict) -> list[str]:
    """Contract check. Returns a list of problems (empty = valid)."""
    errs: list[str] = []
    if not isinstance(ev, dict):
        return ["event is not an object"]
    for k in ENVELOPE_KEYS:
        if k not in ev:
            errs.append(f"missing {k}")
    if errs:
        return errs
    if ev["schema_version"] != SCHEMA_VERSION:
        errs.append(f"schema_version {ev['schema_version']!r} != {SCHEMA_VERSION}")
    kind = ev["kind"]
    if not isinstance(kind, str) or base_kind(kind) not in KINDS:
        errs.append(f"unregistered kind {kind!r}")
    if ev["source"] not in SOURCES:
        errs.append(f"unknown source {ev['source']!r}")
    actor = ev["actor"]
    if not isinstance(actor, dict) or actor.get("role") not in ROLES:
        errs.append("actor.role invalid")
    if ev["provenance"] not in PROVENANCE:
        errs.append(f"provenance {ev['provenance']!r} invalid")
    if ev["visibility"] not in VISIBILITY:
        errs.append(f"visibility {ev['visibility']!r} invalid")
    if not ev.get("project_id") or not isinstance(ev["project_id"], str):
        errs.append("project_id required")
    payload = ev["payload"]
    if not isinstance(payload, dict):
        errs.append("payload must be an object")
    else:
        if isinstance(kind, str) and base_kind(kind) in KINDS:
            missing = [k for k in KINDS[base_kind(kind)] if k not in payload]
            if missing:
                errs.append(f"payload missing {missing}")
        try:
            size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError):
            errs.append("payload not JSON-serialisable")
        else:
            if size > MAX_PAYLOAD_BYTES:
                errs.append(f"payload {size} bytes > {MAX_PAYLOAD_BYTES}")
        if kind == "usage.observed" and payload.get("cost_basis") not in COST_BASIS:
            errs.append("usage.observed cost_basis invalid")
        if kind == "cancel.state" and payload.get("state") not in CANCEL_STATES:
            errs.append("cancel.state state invalid")
    content = ev.get("content")
    if content is not None and (not isinstance(content, str) or len(content) > MAX_CONTENT_CHARS):
        errs.append("content must be a string of at most MAX_CONTENT_CHARS")
    att = ev.get("attempt")
    if att is not None and (not isinstance(att, int) or att < 1):
        errs.append("attempt must be a positive integer")
    return errs


class RunContext:
    """What a provider normalizer knows about the run whose output it parses (supplied by the ingester)."""

    def __init__(self, project_id: str, task_id: str | None, attempt: int | None, run_id: str,
                 provider: str, model: str | None, actor_role: str, log_name: str):
        self.project_id, self.task_id, self.attempt, self.run_id = project_id, task_id, attempt, run_id
        self.provider, self.model, self.actor_role, self.log_name = provider, model, actor_role, log_name
        self.session_id: str | None = None  # normalizers set it once seen

    def event(self, kind: str, line_no: int, payload: dict | None = None, *, sub: int = 0,
              provenance: str = "provider_reported", content: str | None = None,
              observed_at_utc: str | None = None) -> dict:
        """Envelope for one provider-derived event. ``line_no``/``sub`` make the idempotency key stable, so
        re-ingesting the same log never duplicates events."""
        return make_event(
            kind, project_id=self.project_id, source=self.provider, actor_role=self.actor_role,
            payload=payload, provenance=provenance, task_id=self.task_id, attempt=self.attempt,
            run_id=self.run_id, provider=self.provider, model=self.model, session_id=self.session_id,
            idempotency_key=f"{self.run_id}:{line_no}:{sub}", observed_at_utc=observed_at_utc,
            content=content, visibility="transcript" if content is not None else "project_local",
            raw_ref={"log": self.log_name, "line": line_no})
