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

// ---------- Signal 2 engineering intelligence (SIGNAL_2.md §6 Quality) ----------

/** Candidate bucket widths for the throughput chart, smallest first. */
const BUCKET_MS = [15 * 60_000, 3_600_000, 3 * 3_600_000, 6 * 3_600_000, 12 * 3_600_000, 86_400_000, 7 * 86_400_000];

export interface ThroughputBucket {
  start: number;
  end: number;
  count: number;
}

export interface Throughput {
  /** Contiguous buckets covering the observed span of the retained events (a zero is an observed zero). */
  buckets: ThroughputBucket[];
  bucketMs: number;
  figure: Figure<{ day: string; count: number }>;
}

/**
 * Integrations (`task.transition` → MERGED) over time. The domain is the observed span of *all* retained events,
 * because the retained buffer is contiguous: inside it, an empty bucket means no integration was recorded; outside
 * it nothing is known and nothing is drawn. Bucket width is the smallest candidate giving at most `maxBuckets`.
 */
export function throughput(events: DccEvent[], maxBuckets = 48): Throughput {
  const figure = mergesPerDay(events);
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const e of events) {
    const t = epochMs(e.observed_at_utc);
    if (t === null) continue;
    if (t < min) min = t;
    if (t > max) max = t;
  }
  if (figure.eventCount === 0 || !Number.isFinite(min)) return { buckets: [], bucketMs: BUCKET_MS[1], figure };
  const span = Math.max(1, max - min);
  const bucketMs = BUCKET_MS.find((ms) => Math.ceil(span / ms) + 1 <= maxBuckets) ?? BUCKET_MS[BUCKET_MS.length - 1];
  const first = Math.floor(min / bucketMs) * bucketMs;
  const n = Math.floor((max - first) / bucketMs) + 1;
  const buckets: ThroughputBucket[] = Array.from({ length: n }, (_, i) => ({
    start: first + i * bucketMs,
    end: first + (i + 1) * bucketMs,
    count: 0,
  }));
  for (const e of events) {
    if (e.kind !== "task.transition" || e.payload.to_state !== "MERGED") continue;
    const t = epochMs(e.observed_at_utc);
    if (t === null) continue;
    buckets[Math.min(n - 1, Math.floor((t - first) / bucketMs))].count += 1;
  }
  return { buckets, bucketMs, figure };
}

export type ReceiptResult = "passed" | "failed" | "unknown";

export interface TestReceipt {
  seq: number;
  at: string;
  taskId: string;
  command: string;
  passed: number | null;
  failed: number | null;
  skipped: number | null;
  errors: number | null;
  exitCode: number | null;
  result: ReceiptResult;
  verified: boolean;
}

function count(v: unknown): number | null {
  return typeof v === "number" && Number.isInteger(v) && v >= 0 ? v : null;
}

/**
 * Test receipts from `test.result` events, newest first. `verified` is true only for provenance
 * `principal_verified`; everything else is the worker's claim. A result is "failed" when a failure/error count is
 * positive or the exit code is non-zero, "passed" only for exit code 0 without failures, otherwise "unknown".
 */
export function testReceipts(events: DccEvent[]): Figure<TestReceipt> {
  const contributing = events.filter((e) => e.kind === "test.result");
  const bySeq = new Map<number, DccEvent>();
  for (const e of contributing) bySeq.set(e.seq, e);
  const rows: TestReceipt[] = [...bySeq.values()]
    .sort((a, b) => b.seq - a.seq)
    .map((e) => {
      const failed = count(e.payload.failed);
      const errors = count(e.payload.errors);
      const exitCode = finiteNumber(e.payload.exit_code);
      const bad = (failed ?? 0) > 0 || (errors ?? 0) > 0 || (exitCode !== null && exitCode !== 0);
      return {
        seq: e.seq,
        at: e.observed_at_utc,
        taskId: stringValue(e.task_id) ?? "unknown",
        command: stringValue(e.payload.command) ?? "command not recorded",
        passed: count(e.payload.passed),
        failed,
        skipped: count(e.payload.skipped),
        errors,
        exitCode,
        result: bad ? "failed" : exitCode === 0 ? "passed" : "unknown",
        verified: e.provenance === "principal_verified",
      };
    });
  return makeFigure(contributing, rows);
}

export interface TestReceiptCounts {
  passed: number;
  failed: number;
  unknown: number;
  total: number;
}

/**
 * The single classification of retained test receipts (D3). Mission Control and Quality both use it, so the same
 * receipts always produce the same numbers. A receipt with no decisive exit code stays "unknown" and is never
 * counted as passing.
 */
export function classifyTestReceipts(events: DccEvent[]): TestReceiptCounts {
  const counts: TestReceiptCounts = { passed: 0, failed: 0, unknown: 0, total: 0 };
  for (const receipt of testReceipts(events).rows) {
    counts[receipt.result] += 1;
    counts.total += 1;
  }
  return counts;
}

/**
 * Failures figure for the Quality view: the five recorded failure kinds plus failed test receipts (D4), so a
 * failed receipt can never sit beside "Failures 0". Provenance covers every contributing event.
 */
export function failuresWithReceipts(events: DccEvent[]): Figure<{ kind: string; count: number }> {
  const base = failures(events);
  const counts = classifyTestReceipts(events);
  if (counts.failed === 0) return base;
  const failedSeqs = new Set(
    testReceipts(events).rows.filter((r) => r.result === "failed").map((r) => r.seq),
  );
  const contributors = events.filter(
    (e) => (FAILURE_KINDS as readonly string[]).includes(e.kind)
      || (e.kind === "test.result" && failedSeqs.has(e.seq)),
  );
  return makeFigure(contributors, [...base.rows, { kind: "test.result", count: counts.failed }]);
}

/** Distinct tasks integrated in the retained events, and those without a correction after review. */
export function integration(events: DccEvent[]): { tasks: string[]; firstPass: string[]; corrected: string[] } {
  const merged = new Set<string>();
  const correctedSet = new Set<string>();
  for (const e of events) {
    if (e.kind !== "task.transition") continue;
    const taskId = stringValue(e.task_id);
    if (taskId === null) continue;
    if (e.payload.to_state === "MERGED") merged.add(taskId);
    const from = e.payload.from_state;
    if (e.payload.to_state === "CONTINUE" && isString(from) && CORRECTION_FROM.has(from)) correctedSet.add(taskId);
  }
  const tasks = [...merged].sort();
  return {
    tasks,
    firstPass: tasks.filter((t) => !correctedSet.has(t)),
    corrected: [...correctedSet].sort(),
  };
}

/** `task.transition` → CANCELLED events. */
export function cancellations(events: DccEvent[]): number {
  return events.filter((e) => e.kind === "task.transition" && e.payload.to_state === "CANCELLED").length;
}

export interface DurationRun {
  runId: string;
  seconds: number;
}

/** Duration bands for the run-duration distribution (upper bound in seconds, exclusive). */
export const DURATION_BANDS: { label: string; upTo: number }[] = [
  { label: "< 1 min", upTo: 60 },
  { label: "1–5 min", upTo: 300 },
  { label: "5–15 min", upTo: 900 },
  { label: "15–30 min", upTo: 1800 },
  { label: "30–60 min", upTo: 3600 },
  { label: "1–2 h", upTo: 7200 },
  { label: "> 2 h", upTo: Number.POSITIVE_INFINITY },
];

/** Runs from the snapshot with a valid recorded start and end (end ≥ start); running/unknown runs are excluded. */
export function runDurations(runs: { run_id: string; started_utc: string | null; ended_utc: string | null }[]):
  { runs: DurationRun[]; bands: { label: string; count: number }[]; excluded: number } {
  const out: DurationRun[] = [];
  for (const r of runs) {
    const a = epochMs(r.started_utc);
    const b = epochMs(r.ended_utc);
    if (a === null || b === null || b < a) continue;
    out.push({ runId: r.run_id, seconds: Math.round((b - a) / 1000) });
  }
  const bands = DURATION_BANDS.map((band) => ({ label: band.label, count: 0 }));
  for (const r of out) bands[DURATION_BANDS.findIndex((band) => r.seconds < band.upTo)].count += 1;
  return { runs: out, bands, excluded: runs.length - out.length };
}
