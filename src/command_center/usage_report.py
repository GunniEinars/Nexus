"""Per-task, per-role, per-model and per-window usage and cost report from the content-free event store.

This module reads only the numbers the store already holds: ``usage.observed`` events (payload keys
``input_tokens``, ``output_tokens``, ``reasoning_tokens``, ``cache_read_tokens``, ``cache_write_tokens``, ``cost``,
``cost_basis``) with their ``actor_role``, ``provider``, ``model``, ``task_id`` and ``observed_at_utc`` columns. It
never reads message content, transcripts, ``event_content``, logs or any other file. The SQLite database is opened
through a read-only URI (``mode=ro``) so a caller can never change the store through this module.

Every figure is labelled:

* tokens are always ``"measured"`` (the providers report token counts; DCC does not invent them);
* DeepSeek through Kilo (``cost_basis == "provider_reported"``) costs are
  ``"estimated (Kilo price table)"``;
* Claude (principal) costs are ``"estimated by Claude Code (subscription; not billed per token)"``;
* a group with no cost number has ``cost: null`` and ``"not measured"``.

A group that mixes costed sources reports ``"estimated (mixed sources)"``. A cost number whose basis is not one of the
known bases (never produced by the normalizers today) is labelled ``"estimated (basis not reported)"``.

Missing database, missing/empty store and malformed payloads never raise: they yield zeros plus a ``notes`` list.
Standard library only.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

TOKEN_KEYS = ("input_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens", "cache_write_tokens")
TOKENS_LABEL = "measured"
COST_LABEL_KILO = "estimated (Kilo price table)"
COST_LABEL_CLAUDE = "estimated by Claude Code (subscription; not billed per token)"
COST_LABEL_UNMEASURED = "not measured"
COST_LABEL_MIXED = "estimated (mixed sources)"
COST_LABEL_UNKNOWN_BASIS = "estimated (basis not reported)"


def _is_number(value: object) -> bool:
    """A real JSON number (``bool`` is an ``int`` subclass in Python but is not a token count or a cost)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _normalize_utc(value: str | None) -> str | None:
    """Bring a caller's ISO-8601 UTC bound to the store's ``...Z`` millisecond form so string comparison is exact.

    Values that cannot be parsed are returned unchanged (the caller then gets whatever comparison the store makes).
    """
    if not isinstance(value, str):
        return value
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError, OverflowError):
        return value
    if moment.tzinfo is None:
        return value
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _readonly_uri(path: Path) -> str:
    return "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"


def _connect_readonly(path: Path) -> sqlite3.Connection:
    """Open ``path`` read-only. Exposed for tests: a write through this connection must fail."""
    return sqlite3.connect(_readonly_uri(path), uri=True)


def _is_claude(role: str | None, provider: str | None, model: str | None) -> bool:
    if role == "principal" or provider == "claude":
        return True
    return bool(model) and "claude" in model.lower()


def _cost_label(role: str | None, provider: str | None, model: str | None, basis: object) -> str:
    if _is_claude(role, provider, model):
        return COST_LABEL_CLAUDE
    if basis == "provider_reported":
        return COST_LABEL_KILO
    return COST_LABEL_UNKNOWN_BASIS


class _Accumulator:
    """Sums one group. ``labels`` records the label of every costed event so a mixed group is named honestly."""

    __slots__ = ("steps", "tokens", "cost", "labels")

    def __init__(self) -> None:
        self.steps = 0
        self.tokens = {key: 0 for key in TOKEN_KEYS}
        self.cost: int | float | None = None
        self.labels: set[str] = set()

    def add(self, payload: dict, role: str | None, provider: str | None, model: str | None) -> None:
        self.steps += 1
        for key in TOKEN_KEYS:
            value = payload.get(key)
            if _is_number(value):
                self.tokens[key] += value
        cost = payload.get("cost")
        if _is_number(cost):
            self.cost = cost if self.cost is None else self.cost + cost
            self.labels.add(_cost_label(role, provider, model, payload.get("cost_basis")))

    def result(self) -> dict:
        if self.cost is None:
            cost, label = None, COST_LABEL_UNMEASURED
        else:
            cost = self.cost
            label = next(iter(self.labels)) if len(self.labels) == 1 else COST_LABEL_MIXED
        out = {"steps": self.steps}
        out.update(self.tokens)
        out["tokens_label"] = TOKENS_LABEL
        out["cost"] = cost
        out["cost_label"] = label
        return out


def _role_key(role: str | None) -> str:
    return role or "unknown"


def _model_key(provider: str | None, model: str | None) -> str:
    return f"{provider or 'unknown'}/{model or 'unknown'}"


def _task_key(task_id: str | None) -> str:
    return task_id or "unassigned"


def _empty_result() -> dict:
    return {"totals": _Accumulator().result(), "by_role": {}, "by_model": {}, "by_task": {}, "notes": []}


def summarize(db_path: Path, *, since_utc: str | None = None, until_utc: str | None = None,
              task_ids: list[str] | None = None) -> dict:
    """Sum ``usage.observed`` events, optionally restricted by an inclusive UTC window and/or task ids.

    ``since_utc``/``until_utc`` are ISO-8601 UTC strings compared against the stored ``observed_at_utc`` column
    (lexicographic comparison is correct for the store's normalised ``...Z`` timestamps). ``task_ids=None`` means
    all tasks; an empty list means no tasks (zeros).
    """
    path = Path(db_path)
    since_utc = _normalize_utc(since_utc)
    until_utc = _normalize_utc(until_utc)
    result = _empty_result()
    notes: list[str] = result["notes"]

    if not path.exists():
        notes.append(f"database not found: {path}")
        return result

    try:
        conn = _connect_readonly(path)
    except (sqlite3.Error, OSError) as exc:
        notes.append(f"cannot open database read-only: {path} ({exc})")
        return result

    try:
        has_events = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone()
        if has_events is None:
            notes.append(f"store has no events table: {path}")
            return result

        sql = ("SELECT event_id, task_id, actor_role, provider, model, payload_json "
               "FROM events WHERE kind='usage.observed'")
        args: list[object] = []
        if since_utc is not None:
            sql += " AND observed_at_utc >= ?"
            args.append(since_utc)
        if until_utc is not None:
            sql += " AND observed_at_utc <= ?"
            args.append(until_utc)
        if task_ids is not None:
            if not task_ids:
                return result
            sql += f" AND task_id IN ({','.join('?' * len(task_ids))})"
            args.extend(task_ids)
        sql += " ORDER BY seq"

        try:
            rows = conn.execute(sql, args).fetchall()
        except sqlite3.Error as exc:
            notes.append(f"cannot read usage events: {exc}")
            return result
    finally:
        conn.close()

    totals = _Accumulator()
    by_role: dict[str, _Accumulator] = {}
    by_model: dict[str, _Accumulator] = {}
    by_task: dict[str, _Accumulator] = {}

    for event_id, task_id, role, provider, model, payload_json in rows:
        try:
            payload = json.loads(payload_json)
        except (TypeError, ValueError):
            notes.append(f"skipped malformed usage.observed payload at event {event_id}")
            continue
        if not isinstance(payload, dict):
            notes.append(f"skipped malformed usage.observed payload at event {event_id}")
            continue

        bad = [key for key in (*TOKEN_KEYS, "cost")
               if key in payload and not _is_number(payload[key])]
        if bad:
            notes.append(f"ignored non-numeric {sorted(bad)} at event {event_id}")

        totals.add(payload, role, provider, model)
        by_role.setdefault(_role_key(role), _Accumulator()).add(payload, role, provider, model)
        by_model.setdefault(_model_key(provider, model), _Accumulator()).add(payload, role, provider, model)
        by_task.setdefault(_task_key(task_id), _Accumulator()).add(payload, role, provider, model)

    result["totals"] = totals.result()
    result["by_role"] = {key: acc.result() for key, acc in sorted(by_role.items())}
    result["by_model"] = {key: acc.result() for key, acc in sorted(by_model.items())}
    result["by_task"] = {key: acc.result() for key, acc in sorted(by_task.items())}
    return result


def for_goal(db_path: Path, task_ids: list[str]) -> dict:
    """``summarize`` restricted to the tasks that belong to a goal or mission (the caller supplies their ids)."""
    return summarize(db_path, task_ids=task_ids)
