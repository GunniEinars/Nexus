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

interface RunAttribution {
  failed: DccEvent | null;
  cancelled: DccEvent | null;
}

/**
 * The single run.ended a legacy event attributes to.
 *
 * Real legacy events carry no attempt (`_legacy_event` stores the emitted event with attempt null), while
 * `run.ended` always has a numeric attempt. A legacy event with a numeric attempt matches the run with the
 * same task and attempt; a legacy event without one attributes to the nearest preceding run.ended of the
 * same task (highest seq lower than the legacy event) and never to a later run.
 */
function attributedRun(legacy: DccEvent, runs: DccEvent[]): DccEvent | null {
  const taskId = stringValue(legacy.task_id);
  if (taskId === null) return null;
  const sameTask = runs.filter((run) => stringValue(run.task_id) === taskId);
  if (sameTask.length === 0) return null;

  const attempt = legacy.attempt as unknown;
  if (typeof attempt === "number" && Number.isFinite(attempt)) {
    const sameAttempt = sameTask.filter((run) => run.attempt === attempt);
    if (sameAttempt.length === 0) return null;
    const preceding = sameAttempt.filter((run) => run.seq < legacy.seq);
    // Normally the run.ended precedes the legacy event; keep the exact-attempt match if it only follows it.
    return preceding.length > 0 ? preceding[preceding.length - 1] : sameAttempt[0];
  }

  const preceding = sameTask.filter((run) => run.seq < legacy.seq);
  return preceding.length > 0 ? preceding[preceding.length - 1] : null;
}

/** The recorded reason a cancellation names, when `how` is a non-empty string. */
function cancelledLabel(event: DccEvent): string {
  const how = stringValue(event.payload.how);
  return how === null ? "cancelled" : `cancelled (${how})`;
}

/**
 * Run outcomes grouped by (exit code, how the run was ended).
 *
 * `endedBy` comes from the legacy.worker_failed event attributed to the run (latest usable seq wins), else
 * from a legacy.task_cancelled event for the run (with its recorded `how`), else "not stated".
 * Each legacy event attributes to at most one run. DCC never assumes a run ended by itself.
 */
export function runOutcomes(events: DccEvent[]): Figure<{ exitCode: string; endedBy: string; count: number }> {
  const runs = events
    .filter((e) => e.kind === "run.ended")
    .slice()
    .sort((a, b) => a.seq - b.seq);
  const legacy = events
    .filter((e) => e.kind === "legacy.worker_failed" || e.kind === "legacy.task_cancelled")
    .slice()
    .sort((a, b) => a.seq - b.seq);

  const attribution = new Map<number, RunAttribution>();
  for (const event of legacy) {
    const run = attributedRun(event, runs);
    if (run === null) continue;
    const slot = attribution.get(run.seq) ?? { failed: null, cancelled: null };
    if (event.kind === "legacy.worker_failed") {
      // An unusable ended_by supplies nothing; a later usable one can still win.
      if (stringValue(event.payload.ended_by) !== null) {
        if (slot.failed === null || event.seq > slot.failed.seq) slot.failed = event;
      }
    } else if (slot.cancelled === null || event.seq > slot.cancelled.seq) {
      slot.cancelled = event;
    }
    attribution.set(run.seq, slot);
  }

  const counts = new Map<string, { exitCode: string; endedBy: string; count: number }>();
  const contributing: DccEvent[] = [];
  for (const e of runs) {
    const exit = finiteNumber(e.payload.exit_code);
    const exitCode = exit === null ? "unknown" : String(exit);
    const slot = attribution.get(e.seq);

    let endedBy = "not stated";
    let evidence: DccEvent | null = null;
    if (slot?.failed) {
      endedBy = stringValue(slot.failed.payload.ended_by) as string;
      evidence = slot.failed;
    } else if (slot?.cancelled) {
      endedBy = cancelledLabel(slot.cancelled);
      evidence = slot.cancelled;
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
