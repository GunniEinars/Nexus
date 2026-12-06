import { describe, expect, it } from "vitest";
import type { DccEvent } from "../api/types";
import {
  cancellations, classifyTestReceipts, corrections, failures, failuresWithReceipts, integration, mergesPerDay,
  runDurations, runOutcomes, testReceipts, throughput,
} from "./quality";

function event(seq: number, kind: string, over: Partial<DccEvent> = {}): DccEvent {
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: "2026-12-04T10:00:00Z",
    recorded_at_utc: "2026-12-04T10:00:00Z",
    project_id: "p1",
    mission_id: null,
    task_id: "T1",
    attempt: 1,
    run_id: null,
    source: "supervisor",
    actor_role: "supervisor",
    actor_id: null,
    provider: null,
    model: null,
    session_id: null,
    provenance: "supervisor_measured",
    visibility: "project_local",
    payload: {},
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

function transition(
  seq: number,
  fromState: unknown,
  toState: unknown,
  over: Partial<DccEvent> = {},
): DccEvent {
  return event(seq, "task.transition", {
    payload: { from_state: fromState, to_state: toState, by: "supervisor" },
    ...over,
  });
}

describe("mergesPerDay", () => {
  it("groups MERGED transitions by UTC day and does not invent gap days", () => {
    const events = [
      transition(1, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-04T23:30:00Z" }),
      transition(2, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-04T01:00:00Z" }),
      // 2026-12-05T01:30+02:00 is 2026-12-04T23:30Z, so the UTC day is 12-04.
      transition(3, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-05T01:30:00+02:00" }),
      transition(4, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-07T08:00:00Z" }),
      transition(5, "REVIEWING", "ACCEPTED"),
      event(6, "run.ended", { payload: { exit_code: 0 } }),
    ];
    const figure = mergesPerDay(events);
    expect(figure.rows).toEqual([
      { day: "2026-12-04", count: 3 },
      { day: "2026-12-07", count: 1 },
    ]);
    expect(figure.sourceKinds).toEqual(["task.transition"]);
    expect(figure.eventCount).toBe(4);
    expect(figure.seqs).toEqual([1, 2, 3, 4]);
    expect(figure.from).toBe("2026-12-04T01:00:00Z");
    expect(figure.to).toBe("2026-12-07T08:00:00Z");
  });

  it("treats a wrong-typed to_state as absent", () => {
    const events = [
      transition(1, "REVIEWING", "MERGED"),
      event(2, "task.transition", { payload: { from_state: "REVIEWING", to_state: 7 } }),
      event(3, "task.transition", { payload: { to_state: null } }),
    ];
    expect(mergesPerDay(events).rows).toEqual([{ day: "2026-12-04", count: 1 }]);
    expect(mergesPerDay(events).seqs).toEqual([1]);
  });

  it("skips an unparseable observed timestamp instead of inventing a day", () => {
    const figure = mergesPerDay([
      transition(1, "REVIEWING", "MERGED", { observed_at_utc: "not a time" }),
      transition(2, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-04T00:00:00Z" }),
    ]);
    expect(figure.rows).toEqual([{ day: "2026-12-04", count: 1 }]);
    expect(figure.seqs).toEqual([2]);
    expect(figure.from).toBe("2026-12-04T00:00:00Z");
  });
});

describe("corrections", () => {
  it("counts CONTINUE after review but not retries from a worker failure", () => {
    const events = [
      transition(1, "WORKER_DONE", "CONTINUE", { task_id: "T1" }),
      transition(2, "AWAITING_REVIEW", "CONTINUE", { task_id: "T1" }),
      transition(3, "REVIEWING", "CONTINUE", { task_id: "T2" }),
      transition(4, "ACCEPTED", "CONTINUE", { task_id: "T2" }),
      // Retries, not corrections.
      transition(5, "WORKER_FAILED", "CONTINUE", { task_id: "T2" }),
      transition(6, "WORKER_STOPPED", "CONTINUE", { task_id: "T2" }),
      transition(7, "READY", "CONTINUE", { task_id: "T2" }),
      transition(8, "CONTINUE", "RUNNING", { task_id: "T2" }),
    ];
    const figure = corrections(events);
    expect(figure.rows).toEqual([
      { taskId: "T1", count: 2 },
      { taskId: "T2", count: 2 },
    ]);
    expect(figure.sourceKinds).toEqual(["task.transition"]);
    expect(figure.eventCount).toBe(4);
    expect(figure.seqs).toEqual([1, 2, 3, 4]);
  });

  it("groups transition without a task id under unknown and ignores a wrong-typed from_state", () => {
    const figure = corrections([
      transition(1, "WORKER_DONE", "CONTINUE", { task_id: null }),
      transition(2, 12, "CONTINUE", { task_id: "T9" }),
      transition(3, "WORKER_DONE", "CONTINUE", { task_id: "" }),
    ]);
    expect(figure.rows).toEqual([{ taskId: "unknown", count: 2 }]);
    expect(figure.seqs).toEqual([1, 3]);
  });

  it("returns an empty figure for empty input", () => {
    expect(corrections([])).toEqual({
      rows: [],
      sourceKinds: [],
      eventCount: 0,
      seqs: [],
      from: null,
      to: null,
    });
  });
});

describe("runOutcomes", () => {
  it("uses ended_by evidence matched by task and attempt", () => {
    const events = [
      event(10, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 0 } }),
      event(11, "legacy.worker_failed", {
        task_id: "T1",
        attempt: 1,
        payload: { ended_by: "timeout", exit_code: 0 },
      }),
    ];
    const figure = runOutcomes(events);
    expect(figure.rows).toEqual([{ exitCode: "0", endedBy: "timeout", count: 1 }]);
    expect(figure.sourceKinds).toEqual(["legacy.worker_failed", "run.ended"]);
    expect(figure.eventCount).toBe(2);
    expect(figure.seqs).toEqual([10, 11]);
  });

  it("does not match evidence with a different attempt", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 1 } }),
      event(2, "legacy.worker_failed", {
        task_id: "T1",
        attempt: 2,
        payload: { ended_by: "stalled" },
      }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "1", endedBy: "not stated", count: 1 }]);
  });

  it("does not match evidence with a different task", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 1 } }),
      event(2, "legacy.worker_failed", {
        task_id: "T2",
        attempt: 1,
        payload: { ended_by: "stalled" },
      }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "1", endedBy: "not stated", count: 1 }]);
  });

  it("attributes a real null-attempt worker_failed to the preceding run", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 2, payload: { exit_code: 1 } }),
      event(2, "legacy.worker_failed", {
        task_id: "T1",
        attempt: null,
        payload: { ended_by: "stalled" },
      }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "1", endedBy: "stalled", count: 1 }]);
    expect(figure.sourceKinds).toEqual(["legacy.worker_failed", "run.ended"]);
    expect(figure.seqs).toEqual([1, 2]);
  });

  it("attributes a real null-attempt cancellation to the preceding run and keeps its how", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "F1", attempt: 1, payload: { exit_code: null } }),
      event(2, "legacy.task_cancelled", {
        task_id: "F1",
        attempt: null,
        payload: { how: "terminated by DCC" },
      }),
    ]);
    expect(figure.rows).toEqual([
      { exitCode: "unknown", endedBy: "cancelled (terminated by DCC)", count: 1 },
    ]);
  });

  it("never attributes a null-attempt legacy event to a later run", () => {
    const figure = runOutcomes([
      event(1, "legacy.worker_failed", {
        task_id: "T1",
        attempt: null,
        payload: { ended_by: "stalled" },
      }),
      event(2, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 1 } }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "1", endedBy: "not stated", count: 1 }]);
    expect(figure.sourceKinds).toEqual(["run.ended"]);
  });

  it("attributes a null-attempt failure to only the nearest preceding run of the task", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 0 } }),
      event(2, "run.ended", { task_id: "T1", attempt: 2, payload: { exit_code: 0 } }),
      event(3, "legacy.worker_failed", {
        task_id: "T1",
        attempt: null,
        payload: { ended_by: "stalled" },
      }),
    ]);
    expect(figure.rows).toEqual([
      { exitCode: "0", endedBy: "not stated", count: 1 },
      { exitCode: "0", endedBy: "stalled", count: 1 },
    ]);
  });

  it("uses a cancellation and its recorded how when no worker_failed ended_by exists", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: null } }),
      event(2, "legacy.task_cancelled", {
        task_id: "T1",
        attempt: 1,
        payload: { how: "terminated by DCC" },
      }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "unknown", endedBy: "cancelled (terminated by DCC)", count: 1 }]);
    expect(figure.sourceKinds).toEqual(["legacy.task_cancelled", "run.ended"]);
  });

  it("labels a cancellation without a usable how as cancelled", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 0 } }),
      event(2, "legacy.task_cancelled", { task_id: "T1", attempt: 1, payload: { how: "" } }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "0", endedBy: "cancelled", count: 1 }]);
  });

  it("prefers worker_failed ended_by over cancellation and uses the latest matching worker_failed", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 1 } }),
      event(2, "legacy.worker_failed", {
        task_id: "T1",
        attempt: 1,
        payload: { ended_by: "timeout" },
      }),
      event(3, "legacy.worker_failed", {
        task_id: "T1",
        attempt: 1,
        payload: { ended_by: "stalled" },
      }),
      event(4, "legacy.task_cancelled", { task_id: "T1", attempt: 1, payload: { how: "ended" } }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "1", endedBy: "stalled", count: 1 }]);
    expect(figure.seqs).toEqual([1, 3]);
  });

  it("reports not stated when nothing says how the run ended, including unmatched cancellation", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 0 } }),
      event(2, "legacy.task_cancelled", { task_id: "T1", attempt: 2, payload: { how: "ended" } }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "0", endedBy: "not stated", count: 1 }]);
  });

  it("reports unknown for a missing, null or wrong-typed exit code", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: {} }),
      event(2, "run.ended", { task_id: "T2", attempt: 1, payload: { exit_code: null } }),
      event(3, "run.ended", { task_id: "T3", attempt: 1, payload: { exit_code: "0" } }),
      event(4, "run.ended", { task_id: "T4", attempt: 1, payload: { exit_code: Number.NaN } }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "unknown", endedBy: "not stated", count: 4 }]);
  });

  it("groups equal outcomes and treats a wrong-typed ended_by as absent", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: "T1", attempt: 1, payload: { exit_code: 2 } }),
      event(2, "run.ended", { task_id: "T2", attempt: 1, payload: { exit_code: 2 } }),
      event(3, "legacy.worker_failed", {
        task_id: "T1",
        attempt: 1,
        payload: { ended_by: 9 },
      }),
      event(4, "legacy.task_cancelled", { task_id: "T1", attempt: 1, payload: { how: "x" } }),
    ]);
    expect(figure.rows).toEqual([
      { exitCode: "2", endedBy: "cancelled (x)", count: 1 },
      { exitCode: "2", endedBy: "not stated", count: 1 },
    ]);
  });

  it("never attributes a run without a task id", () => {
    const figure = runOutcomes([
      event(1, "run.ended", { task_id: null, attempt: 1, payload: { exit_code: 0 } }),
      event(2, "legacy.worker_failed", { task_id: null, attempt: 1, payload: { ended_by: "timeout" } }),
    ]);
    expect(figure.rows).toEqual([{ exitCode: "0", endedBy: "not stated", count: 1 }]);
  });
});

describe("failures", () => {
  it("counts only the five failure kinds, in canonical order, with provenance", () => {
    const events = [
      event(1, "legacy.worker_failed"),
      event(2, "legacy.worker_stopped"),
      event(3, "legacy.dispatch_failed"),
      event(4, "error.provider"),
      event(5, "error.supervisor"),
      event(6, "legacy.worker_failed"),
      event(7, "run.ended"),
      event(8, "task.transition"),
    ];
    const figure = failures(events);
    expect(figure.rows).toEqual([
      { kind: "legacy.worker_failed", count: 2 },
      { kind: "legacy.worker_stopped", count: 1 },
      { kind: "legacy.dispatch_failed", count: 1 },
      { kind: "error.provider", count: 1 },
      { kind: "error.supervisor", count: 1 },
    ]);
    expect(figure.sourceKinds).toEqual([
      "error.provider",
      "error.supervisor",
      "legacy.dispatch_failed",
      "legacy.worker_failed",
      "legacy.worker_stopped",
    ]);
    expect(figure.eventCount).toBe(6);
    expect(figure.seqs).toEqual([1, 2, 3, 4, 5, 6]);
  });

  it("omits kinds with no events and returns an empty figure for empty input", () => {
    expect(failures([event(1, "run.ended")]).rows).toEqual([]);
    expect(failures([])).toEqual({
      rows: [],
      sourceKinds: [],
      eventCount: 0,
      seqs: [],
      from: null,
      to: null,
    });
  });
});

describe("throughput", () => {
  it("covers the observed span of all retained events with contiguous buckets; empty buckets are observed zeros", () => {
    const t = throughput([
      event(1, "task.created", { observed_at_utc: "2026-12-04T10:05:00Z" }),
      transition(2, "ACCEPTED", "MERGED", { observed_at_utc: "2026-12-04T10:20:00Z" }),
      transition(3, "ACCEPTED", "MERGED", { observed_at_utc: "2026-12-04T13:40:00Z" }),
      event(4, "task.created", { observed_at_utc: "2026-12-04T15:10:00Z" }),
    ]);
    expect(t.bucketMs).toBe(15 * 60_000);
    expect(t.buckets[0].start).toBe(Date.parse("2026-12-04T10:00:00Z"));
    expect(t.buckets[t.buckets.length - 1].end).toBe(Date.parse("2026-12-04T15:15:00Z"));
    expect(t.buckets.reduce((a, b) => a + b.count, 0)).toBe(2);
    expect(t.figure.eventCount).toBe(2);
  });

  it("widens buckets to stay within the bucket budget", () => {
    const t = throughput([
      transition(1, "ACCEPTED", "MERGED", { observed_at_utc: "2026-11-01T00:00:00Z" }),
      transition(2, "ACCEPTED", "MERGED", { observed_at_utc: "2026-12-04T00:00:00Z" }),
    ]);
    expect(t.bucketMs).toBe(86_400_000);
    expect(t.buckets.length).toBeLessThanOrEqual(48);
  });

  it("returns no buckets when nothing was integrated", () => {
    expect(throughput([event(1, "task.created")]).buckets).toEqual([]);
    expect(throughput([]).buckets).toEqual([]);
  });
});

describe("testReceipts", () => {
  it("keeps worker claims and principal verification apart and classifies without coercion", () => {
    const f = testReceipts([
      event(1, "test.result", { provenance: "provider_reported", payload: { command: "pytest", exit_code: 0, passed: 4 } }),
      event(2, "test.result", { provenance: "principal_verified", payload: { command: "pytest", exit_code: 1, failed: 1 } }),
      event(3, "test.result", { payload: { command: 7, exit_code: "0", passed: "4" } }),
      event(3, "test.result", { payload: {} }),
      event(4, "task.created"),
    ]);
    expect(f.rows.map((r) => [r.seq, r.result, r.verified])).toEqual([[3, "unknown", false], [2, "failed", true], [1, "passed", false]]);
    expect(f.rows[0].command).toBe("command not recorded");
    expect(f.rows[0].passed).toBeNull();
    expect(f.eventCount).toBe(3);
  });
});

describe("classifyTestReceipts", () => {
  const receipts = [
    event(1, "test.result", { payload: { command: "pytest", exit_code: 0, passed: 6 } }),
    event(2, "test.result", { payload: { command: "vitest", exit_code: 1, passed: 2, failed: 3 } }),
    event(3, "test.result", { payload: { command: "tsc", passed: 4 } }),
    event(4, "task.created"),
  ];

  it("counts passed, failed and unknown receipts once each; unknown is never passing (D3)", () => {
    expect(classifyTestReceipts(receipts)).toEqual({ passed: 1, failed: 1, unknown: 1, total: 3 });
  });

  it("returns zero counts for no receipts", () => {
    expect(classifyTestReceipts([event(1, "task.created")])).toEqual({ passed: 0, failed: 0, unknown: 0, total: 0 });
    expect(classifyTestReceipts([])).toEqual({ passed: 0, failed: 0, unknown: 0, total: 0 });
  });

  it("counts a receipt whose only evidence is a non-zero exit code as failed, and one with no exit code as unknown", () => {
    expect(classifyTestReceipts([
      event(1, "test.result", { payload: { exit_code: 2 } }),
      event(2, "test.result", { payload: { passed: 9 } }),
    ])).toEqual({ passed: 0, failed: 1, unknown: 1, total: 2 });
  });
});

describe("failuresWithReceipts", () => {
  it("adds failed test receipts to the failure figure with their provenance (D4)", () => {
    const figure = failuresWithReceipts([
      event(1, "error.provider"),
      event(2, "test.result", { payload: { command: "pytest", exit_code: 1, failed: 2 } }),
      event(3, "test.result", { payload: { command: "pytest", exit_code: 0, passed: 4 } }),
      event(4, "test.result", { payload: { command: "tsc", passed: 1 } }),
    ]);
    expect(figure.rows).toEqual([
      { kind: "error.provider", count: 1 },
      { kind: "test.result", count: 1 },
    ]);
    expect(figure.eventCount).toBe(2);
    expect(figure.seqs).toEqual([1, 2]);
    expect(figure.sourceKinds).toEqual(["error.provider", "test.result"]);
  });

  it("leaves the failures figure unchanged when no receipt failed (legitimate path)", () => {
    const events = [
      event(1, "legacy.worker_failed"),
      event(2, "test.result", { payload: { command: "pytest", exit_code: 0, passed: 4 } }),
      event(3, "test.result", { payload: { command: "tsc", passed: 1 } }),
    ];
    const figure = failuresWithReceipts(events);
    expect(figure.rows).toEqual([{ kind: "legacy.worker_failed", count: 1 }]);
    expect(figure.eventCount).toBe(1);
    expect(figure.sourceKinds).toEqual(["legacy.worker_failed"]);
  });
});

describe("integration and cancellations", () => {
  it("counts distinct integrated tasks and those integrated without a correction after review", () => {
    const evs = [
      transition(1, "ACCEPTED", "MERGED", { task_id: "A" }),
      transition(2, "WORKER_DONE", "CONTINUE", { task_id: "B" }),
      transition(3, "ACCEPTED", "MERGED", { task_id: "B" }),
      transition(4, "RETRY_WAIT", "CONTINUE", { task_id: "C" }),
      transition(5, "ACCEPTED", "MERGED", { task_id: "C" }),
      transition(6, "ACCEPTED", "MERGED", { task_id: "A" }),
      transition(7, "READY", "CANCELLED", { task_id: "D" }),
    ];
    expect(integration(evs)).toEqual({ tasks: ["A", "B", "C"], firstPass: ["A", "C"], corrected: ["B"] });
    expect(cancellations(evs)).toBe(1);
  });
});

describe("runDurations", () => {
  const run = (id: string, s: string | null, e: string | null) => ({ run_id: id, started_utc: s, ended_utc: e });
  it("uses only runs with a valid start and end and bands them", () => {
    const d = runDurations([
      run("a", "2026-12-04T10:00:00Z", "2026-12-04T10:00:30Z"),
      run("b", "2026-12-04T10:00:00Z", "2026-12-04T10:20:00Z"),
      run("c", "2026-12-04T10:00:00Z", null),
      run("d", "garbage", "2026-12-04T10:00:00Z"),
      run("e", "2026-12-04T10:00:00Z", "2026-12-04T09:00:00Z"),
    ]);
    expect(d.runs).toEqual([{ runId: "a", seconds: 30 }, { runId: "b", seconds: 1200 }]);
    expect(d.excluded).toBe(3);
    expect(d.bands.find((b) => b.label === "< 1 min")?.count).toBe(1);
    expect(d.bands.find((b) => b.label === "15–30 min")?.count).toBe(1);
  });
});
