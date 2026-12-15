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
* DeepSeek through Kilo costs observed off-peak (see ``deepseek_offpeak``) are halved and labelled
  ``"estimated (Kilo price table, DeepSeek off-peak half price applied)"``;
* Claude (principal) costs are ``"estimated by Claude Code (subscription; not billed per token)"``;
* a group with no cost number has ``cost: null`` and ``"not measured"``.

A group that mixes costed sources reports ``"estimated (mixed sources)"``. A cost number whose basis is not one of the
known bases (never produced by the normalizers today) is labelled ``"estimated (basis not reported)"``.

Every group also reports ``offpeak_steps``: how many DeepSeek Kilo-price-table steps in it had the half price applied.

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
COST_LABEL_KILO_OFFPEAK = "estimated (Kilo price table, DeepSeek off-peak half price applied)"
COST_LABEL_CLAUDE = "estimated by Claude Code (subscription; not billed per token)"
COST_LABEL_UNMEASURED = "not measured"
COST_LABEL_MIXED = "estimated (mixed sources)"
COST_LABEL_UNKNOWN_BASIS = "estimated (basis not reported)"
DEEPSEEK_PRICING_NOTE = (
    "DeepSeek off-peak windows come from DeepSeek's published pricing page (peak 01:00-04:00 and 06:00-10:00 UTC, "
    "Monday-Friday); Chinese public holidays are not known to NEXUS unless listed."
)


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


def deepseek_offpeak(observed_utc: str, holidays: frozenset[str] = frozenset()) -> bool:
    """True when ``observed_utc`` (ISO-8601 UTC) falls in DeepSeek's off-peak window.

    Peak is 01:00-04:00 and 06:00-10:00 UTC, Monday-Friday, excluding Chinese public holidays; every other time is
    off-peak. ``holidays`` holds "YYYY-MM-DD" UTC dates treated as off-peak all day. Malformed input returns False
    so the full price is charged (never under-report a cost).
    """
    if not isinstance(observed_utc, str):
        return False
    text = observed_utc[:-1] + "+00:00" if observed_utc.endswith("Z") else observed_utc
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError, OverflowError):
        return False
    if moment.tzinfo is None:
        return False
    moment = moment.astimezone(timezone.utc)
    if moment.date().isoformat() in holidays:
        return True
    if moment.weekday() >= 5:
        return True
    return not (1 <= moment.hour < 4 or 6 <= moment.hour < 10)


def _is_deepseek(provider: str | None, model: str | None) -> bool:
    if provider and provider.lower() == "deepseek":
        return True
    return bool(model) and model.lower().startswith("deepseek/")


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

    __slots__ = ("steps", "offpeak_steps", "tokens", "cost", "labels")

    def __init__(self) -> None:
        self.steps = 0
        self.offpeak_steps = 0
        self.tokens = {key: 0 for key in TOKEN_KEYS}
        self.cost: int | float | None = None
        self.labels: set[str] = set()

    def add(self, payload: dict, role: str | None, provider: str | None, model: str | None,
            observed_at_utc: str | None = None) -> None:
        self.steps += 1
        for key in TOKEN_KEYS:
            value = payload.get(key)
            if _is_number(value):
                self.tokens[key] += value
        cost = payload.get("cost")
        if _is_number(cost):
            basis = payload.get("cost_basis")
            offpeak = (
                not _is_claude(role, provider, model)
                and basis == "provider_reported"
                and _is_deepseek(provider, model)
                and deepseek_offpeak(observed_at_utc or "")
            )
            if offpeak:
                cost = cost * 0.5
                self.offpeak_steps += 1
            self.cost = cost if self.cost is None else self.cost + cost
            if offpeak:
                self.labels.add(COST_LABEL_KILO_OFFPEAK)
            else:
                self.labels.add(_cost_label(role, provider, model, basis))

    def result(self) -> dict:
        if self.cost is None:
            cost, label = None, COST_LABEL_UNMEASURED
        else:
            cost = self.cost
            label = next(iter(self.labels)) if len(self.labels) == 1 else COST_LABEL_MIXED
        out = {"steps": self.steps, "offpeak_steps": self.offpeak_steps}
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


def _claude_cost_deltas(conn: sqlite3.Connection, rows: list) -> dict:
    """Claude Code's `total_cost_usd` is the running total of the whole session, and the principal resumes one
    session across activations, so summing it multiplies the figure (found live 2026-12-10: 169.35, 169.60, ...
    171.34 summed to 2,864). Per Claude event (by seq): its increase over the previous cost of the same session,
    across the whole store (so a window that starts mid-session is still right). A drop means a new running total
    (the session restarted): the value itself counts."""
    sessions = {r[7] for r in rows if r[7] and _is_claude(r[2], r[3], r[4])}
    if not sessions:
        return {}
    marks = ",".join("?" * len(sessions))
    out, last = {}, {}
    for seq, sid, payload_json in conn.execute(
            f"SELECT seq, session_id, payload_json FROM events WHERE kind='usage.observed' AND session_id IN ({marks}) "
            "ORDER BY seq", list(sessions)):
        try:
            cost = json.loads(payload_json).get("cost")
        except (TypeError, ValueError, AttributeError):
            continue
        if not _is_number(cost):
            continue
        prev = last.get(sid)
        out[seq] = cost if prev is None or cost < prev else round(cost - prev, 10)
        last[sid] = cost
    return out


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

        sql = ("SELECT event_id, task_id, actor_role, provider, model, payload_json, seq, session_id, observed_at_utc "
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
            claude_deltas = _claude_cost_deltas(conn, rows)
        except sqlite3.Error as exc:
            notes.append(f"cannot read usage events: {exc}")
            return result
    finally:
        conn.close()

    totals = _Accumulator()
    by_role: dict[str, _Accumulator] = {}
    by_model: dict[str, _Accumulator] = {}
    by_task: dict[str, _Accumulator] = {}

    for event_id, task_id, role, provider, model, payload_json, seq, _session, observed_at_utc in rows:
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

        if seq in claude_deltas:  # Claude Code reports the session's running total, not this step's cost
            payload = {**payload, "cost": claude_deltas[seq]}
        totals.add(payload, role, provider, model, observed_at_utc)
        by_role.setdefault(_role_key(role), _Accumulator()).add(payload, role, provider, model, observed_at_utc)
        by_model.setdefault(_model_key(provider, model), _Accumulator()).add(
            payload, role, provider, model, observed_at_utc)
        by_task.setdefault(_task_key(task_id), _Accumulator()).add(payload, role, provider, model, observed_at_utc)

    result["totals"] = totals.result()
    result["by_role"] = {key: acc.result() for key, acc in sorted(by_role.items())}
    result["by_model"] = {key: acc.result() for key, acc in sorted(by_model.items())}
    result["by_task"] = {key: acc.result() for key, acc in sorted(by_task.items())}
    return result


def for_goal(db_path: Path, task_ids: list[str]) -> dict:
    """``summarize`` restricted to the tasks that belong to a goal or mission (the caller supplies their ids)."""
    return summarize(db_path, task_ids=task_ids)
