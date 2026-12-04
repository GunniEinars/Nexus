// Quality figures computed only from retained events (R5 Q3).
//
// Every figure carries its provenance: which event kinds contributed, how many distinct events,
// the contributing sequence numbers and the observed time range. Nothing is estimated, zero-filled
// or coerced: a payload value of the wrong type is treated as absent, and missing data is "unknown".
import type { DccEvent } from "../api/types";

export interface Figure<T> {
  rows: T[];
  sourceKinds: string[];
  eventCount: number;
  seqs: number[];
  from: string | null;
  to: string | null;
}

/** States a WORKER_DONE/AWAITING_REVIEW/REVIEWING/ACCEPTED -> CONTINUE transition is a correction after review. */
const CORRECTION_FROM = new Set(["WORKER_DONE", "AWAITING_REVIEW", "REVIEWING", "ACCEPTED"]);

/** Kinds counted by the failure figure, in display order. */
export const FAILURE_KINDS = [
  "legacy.worker_failed",
  "legacy.worker_stopped",
  "legacy.dispatch_failed",
  "error.provider",
  "error.supervisor",
] as const;

function isString(v: unknown): v is string {
  return typeof v === "string";
}

/** Only a real string names a task/ended_by kind; empty strings are absent. */
function stringValue(v: unknown): string | null {
  return isString(v) && v.length > 0 ? v : null;
}

/** Only a finite number is an exit code; a numeric string is not coerced. */
function finiteNumber(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

/** Epoch milliseconds of a valid observed timestamp; invalid timestamps do not contribute a range. */
function epochMs(v: unknown): number | null {
  if (!isString(v)) return null;
  const t = Date.parse(v);
  return Number.isFinite(t) ? t : null;
}

/**
 * Attribution key for a run/legacy event: the same task and attempt identify the same run.
 * A missing task id cannot be attributed, so it never matches.
 */
function attributionKey(e: DccEvent): string | null {
  const taskId = stringValue(e.task_id);
  if (taskId === null) return null;
  const attempt = e.attempt as unknown;
  if (attempt !== null && attempt !== undefined && typeof attempt !== "number") return null;
  return `${taskId}\u0000${attempt === null || attempt === undefined ? "none" : String(attempt)}`;
}

/** Build a figure while deduplicating contributing events by seq and deriving the time range. */
function makeFigure<T>(contributing: DccEvent[], rows: T[]): Figure<T> {
  const bySeq = new Map<number, DccEvent>();
  for (const e of contributing) bySeq.set(e.seq, e);
  const events = [...bySeq.values()].sort((a, b) => a.seq - b.seq);
  let from: string | null = null;
  let to: string | null = null;
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const e of events) {
    const t = epochMs(e.observed_at_utc);
    if (t === null) continue;
    if (t < min) {
      min = t;
      from = e.observed_at_utc;
    }
    if (t > max) {
      max = t;
      to = e.observed_at_utc;
    }
  }
  const sourceKinds = [...new Set(events.map((e) => e.kind))].sort();
  return {
    rows,
    sourceKinds,
    eventCount: events.length,
    seqs: events.map((e) => e.seq),
    from,
    to,
  };
}

/** Merges per UTC calendar day: `task.transition` with `to_state === "MERGED"`. */
export function mergesPerDay(events: DccEvent[]): Figure<{ day: string; count: number }> {
  const counts = new Map<string, number>();
  const contributing: DccEvent[] = [];
  for (const e of events) {
    if (e.kind !== "task.transition" || e.payload.to_state !== "MERGED") continue;
    const t = epochMs(e.observed_at_utc);
    if (t === null) continue;
    const day = new Date(t).toISOString().slice(0, 10);
    counts.set(day, (counts.get(day) ?? 0) + 1);
    contributing.push(e);
  }
  const rows = [...counts.entries()]
    .map(([day, count]) => ({ day, count }))
    .sort((a, b) => a.day.localeCompare(b.day));
  return makeFigure(contributing, rows);
}

/** Corrections after review: WORKER_DONE/AWAITING_REVIEW/REVIEWING/ACCEPTED -> CONTINUE. */
export function corrections(events: DccEvent[]): Figure<{ taskId: string; count: number }> {
  const counts = new Map<string, number>();
  const contributing: DccEvent[] = [];
  for (const e of events) {
    if (e.kind !== "task.transition" || e.payload.to_state !== "CONTINUE") continue;
    const fromState = e.payload.from_state;
    if (!isString(fromState) || !CORRECTION_FROM.has(fromState)) continue;
    const taskId = stringValue(e.task_id) ?? "unknown";
    counts.set(taskId, (counts.get(taskId) ?? 0) + 1);
    contributing.push(e);
  }
  const rows = [...counts.entries()]
    .map(([taskId, count]) => ({ taskId, count }))
    .sort((a, b) => a.taskId.localeCompare(b.taskId));
  return makeFigure(contributing, rows);
}

/**
 * Run outcomes grouped by (exit code, how the run was ended).
 *
 * `endedBy` comes from the legacy.worker_failed event for the same task and attempt (latest seq wins),
 * else from a legacy.task_cancelled event for the same task and attempt, else "not stated".
 * DCC never assumes a run ended by itself.
 */
export function runOutcomes(events: DccEvent[]): Figure<{ exitCode: string; endedBy: string; count: number }> {
  const failed = new Map<string, DccEvent>();
  const cancelled = new Map<string, DccEvent>();
  for (const e of events) {
    if (e.kind !== "legacy.worker_failed" && e.kind !== "legacy.task_cancelled") continue;
    const key = attributionKey(e);
    if (key === null) continue;
    const target = e.kind === "legacy.worker_failed" ? failed : cancelled;
    const previous = target.get(key);
    if (!previous || e.seq > previous.seq) target.set(key, e);
  }

  const counts = new Map<string, { exitCode: string; endedBy: string; count: number }>();
  const contributing: DccEvent[] = [];
  for (const e of events) {
    if (e.kind !== "run.ended") continue;
    const exit = finiteNumber(e.payload.exit_code);
    const exitCode = exit === null ? "unknown" : String(exit);
    const key = attributionKey(e);

    let endedBy = "not stated";
    let evidence: DccEvent | null = null;
    const failedEvent = key === null ? undefined : failed.get(key);
    if (failedEvent) {
      const value = stringValue(failedEvent.payload.ended_by);
      if (value !== null) {
        endedBy = value;
        evidence = failedEvent;
      }
    }
    if (evidence === null) {
      const cancelledEvent = key === null ? undefined : cancelled.get(key);
      if (cancelledEvent) {
        endedBy = "cancelled";
        evidence = cancelledEvent;
      }
    }

    const groupKey = `${exitCode}\u0000${endedBy}`;
    const row = counts.get(groupKey);
    if (row) row.count += 1;
    else counts.set(groupKey, { exitCode, endedBy, count: 1 });

    contributing.push(e);
    if (evidence) contributing.push(evidence);
  }

  const rows = [...counts.values()].sort(
    (a, b) =>
      b.count - a.count ||
      a.exitCode.localeCompare(b.exitCode) ||
      a.endedBy.localeCompare(b.endedBy),
  );
  return makeFigure(contributing, rows);
}

/** Counts per failure kind over the recorded legacy/error event kinds. */
export function failures(events: DccEvent[]): Figure<{ kind: string; count: number }> {
  const kinds = new Set<string>(FAILURE_KINDS);
  const counts = new Map<string, number>();
  const contributing: DccEvent[] = [];
  for (const e of events) {
    if (!kinds.has(e.kind)) continue;
    counts.set(e.kind, (counts.get(e.kind) ?? 0) + 1);
    contributing.push(e);
  }
  const rows = FAILURE_KINDS.filter((kind) => counts.has(kind)).map((kind) => ({
    kind,
    count: counts.get(kind) as number,
  }));
  return makeFigure(contributing, rows);
}
