"""Provider log ingestion into the event store (DCC-01; design §2.4, DECISIONS D20, D22).

The ingester owns all I/O around the pure normalizers: a byte-offset cursor per log (stored in the same
transaction as the events it produced), complete lines only (a trailing partial line waits for the next pass),
``provider.malformed`` for undecodable lines, and containment of normalizer faults. Re-running a pass never
duplicates events (idempotency keys ``<run_id>:<line>:<sub>``).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import contracts

MAX_PASS_BYTES = 4 * 1024 * 1024
MAX_LINE_BYTES = 8 * 1024 * 1024  # a "line" longer than this without a newline is skipped as malformed

Normalizer = Callable[[dict, int, contracts.RunContext], list]


def ingest_log(store, log_path: Path, ctx: contracts.RunContext, normalize: Normalizer,
               max_bytes: int = MAX_PASS_BYTES) -> dict:
    """One ingestion pass over ``log_path`` from its stored cursor. Returns counts."""
    log_path = Path(log_path)
    name = ctx.log_name
    cur = store.cursor(name) or {"byte_offset": 0, "line_no": 0}
    offset, line_no = int(cur["byte_offset"]), int(cur["line_no"])
    if ctx.session_id is None:  # restore the session id learned in an earlier pass
        ctx.session_id = store.last_session(ctx.run_id)
    if ctx.model is None:  # and the model the provider reported (D29); stays unknown until observed
        ctx.model = store.observed_model(ctx.run_id)
    try:
        size = log_path.stat().st_size
    except FileNotFoundError:
        return {"lines": 0, "events": 0, "malformed": 0, "faults": 0, "pending_bytes": 0}
    if size < offset:  # truncated/replaced log: never re-read from an unknown position silently
        ev = ctx.event("error.supervisor", line_no + 1, {"category": "log_truncated", "size": size,
                                                         "cursor": offset}, provenance="supervisor_measured")
        store.append([ev])
        return {"lines": 0, "events": 1, "malformed": 0, "faults": 1, "pending_bytes": 0}
    with open(log_path, "rb") as f:
        f.seek(offset)
        chunk = f.read(max_bytes)
    events, stats = [], {"lines": 0, "events": 0, "malformed": 0, "faults": 0}
    pos = 0
    while True:
        nl = chunk.find(b"\n", pos)
        if nl < 0:
            if len(chunk) - pos > MAX_LINE_BYTES:  # runaway line: skip it, record it
                line_no += 1
                events.append(ctx.event("provider.malformed", line_no, {"offset": offset + pos,
                                        "length": len(chunk) - pos, "reason": "line_too_long"},
                                        provenance="supervisor_measured"))
                stats["malformed"] += 1
                pos = len(chunk)
            break
        raw = chunk[pos:nl].rstrip(b"\r")
        line_offset = offset + pos
        pos = nl + 1
        line_no += 1
        stats["lines"] += 1
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            events.append(ctx.event("provider.malformed", line_no, {"offset": line_offset, "length": len(raw)},
                                    provenance="supervisor_measured"))
            stats["malformed"] += 1
            continue
        try:
            produced = normalize(obj, line_no, ctx) or []
            bad = [e for e in produced if contracts.validate(e)]
            if bad:
                raise ValueError(f"normalizer produced {len(bad)} invalid event(s)")
            events.extend(produced)
        except Exception as exc:  # noqa: BLE001 - a normalizer fault must not stop ingestion
            events.append(ctx.event("error.supervisor", line_no, {"category": "normalizer_fault",
                                    "exception": type(exc).__name__}, sub=99, provenance="supervisor_measured"))
            stats["faults"] += 1
    events.extend(_flush(normalize, ctx, line_no, stats))
    r = store.append(events, cursor={"log": name, "run_id": ctx.run_id, "byte_offset": offset + pos,
                                     "line_no": line_no})
    stats["events"] = r["inserted"]
    stats["pending_bytes"] = size - (offset + pos)
    return stats


def _flush(normalize: Normalizer, ctx: contracts.RunContext, line_no: int, stats: dict) -> list[dict]:
    """R15A/D115: a normalizer that coalesces consecutive lines (ACP message chunks) holds its current run on ``ctx``;
    drain it at the end of every pass so the trailing run of a batch is never lost. A run cut by a batch boundary is
    stored as two events (no loss, no duplicate: each keeps the idempotency key of its own first line)."""
    flush = getattr(normalize, "flush", None)
    if not callable(flush):
        return []
    try:
        out = list(flush(ctx) or [])
        if [e for e in out if contracts.validate(e)]:
            raise ValueError("flush produced invalid event(s)")
        return out
    except Exception as exc:  # noqa: BLE001 - a normalizer fault must not stop ingestion
        stats["faults"] += 1
        return [ctx.event("error.supervisor", line_no, {"category": "normalizer_fault",
                          "exception": type(exc).__name__}, sub=98, provenance="supervisor_measured")]


def reprocess_log(store, log_path: Path, ctx: contracts.RunContext, normalize: Normalizer, version: int) -> dict:
    """D39: re-derive a whole log with the current normalizer. New events get version-tagged idempotency keys (so a
    second reprocess at the same version is a no-op); originals stay and are linked as superseded. Never touches the
    raw log or the ingest cursor."""
    stats = {"lines": 0, "lines_changed": 0, "replaced": 0, "added": 0}
    ctx.session_id = ctx.session_id or store.last_session(ctx.run_id)
    by_line: dict[int, list[dict]] = {}

    def keep(evs: list[dict], at: int) -> None:
        # A coalescing normalizer returns a run's event after its last line: file it under its own first line.
        for e in evs:
            by_line.setdefault(int((e.get("raw_ref") or {}).get("line") or at), []).append(e)

    with open(log_path, "rb") as f:
        for line_no, raw in enumerate(f, 1):
            if not raw.endswith(b"\n"):
                break  # an incomplete last line is not history yet
            stats["lines"] += 1
            try:
                obj = json.loads(raw.decode("utf-8", errors="replace"))
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            try:
                keep(normalize(obj, line_no, ctx) or [], line_no)
            except Exception:  # noqa: BLE001 - a normalizer fault leaves the original events in place
                continue
    flush = getattr(normalize, "flush", None)
    if callable(flush):
        try:
            keep(list(flush(ctx) or []), stats["lines"])
        except Exception:  # noqa: BLE001 - as above
            pass
    for line_no in sorted(by_line):
        evs = by_line[line_no]
        for e in evs:
            e["idempotency_key"] = f"{e['idempotency_key']}:nv{version}"
            e["raw_ref"] = {**(e.get("raw_ref") or {}), "nv": version}
        r = store.reprocess_line(ctx.run_id, ctx.log_name, line_no, evs, version,
                                 f"re-derived by {ctx.provider} normalizer v{version}")
        if r["added"]:
            stats["lines_changed"] += 1
        stats["replaced"] += r["replaced"]
        stats["added"] += r["added"]
    return stats
