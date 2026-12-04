import { describe, expect, it } from "vitest";
import type { DccEvent, RunView, Snapshot, TaskView } from "../api/types";
import { buildTeam, elapsed, relationOf } from "./model";

function task(id: string, state = "READY", over: Partial<TaskView> = {}): TaskView {
  return { id, state, attempts: 0, branch: null, base: null, worktree: null, depends_on: [], priority: 50, model: null,
           session_id: null, started: null, write_scope: null, ...over };
}

function run(runId: string, taskId: string | null, over: Partial<RunView> = {}): RunView {
  return { run_id: runId, task_id: taskId, attempt: 1, role: "worker", provider: "test", model: null, session_id: null,
           started_utc: "2026-12-01T00:00:00Z", ended_utc: null, exit_code: null, last_seq: 0, ...over };
}

function snap(tasks: TaskView[], runs: RunView[] = [], workerModel: string | null = null): Snapshot {
  return {
    api_version: 1, project_id: "p1", generated_at_utc: "t",
    supervisor: { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "x" },
    tasks, tasks_source: "test", runs, head_seq: 0, drift: [], lease: null, auth_hold: null,
    configured: { worker_model: workerModel, architect_model: null, max_workers: 3, auto_architect: false, source: "test" },
  };
}

function ev(seq: number, kind: string, taskId: string | null, payload: Record<string, unknown> = {}, actor = "supervisor"): DccEvent {
  return { seq, event_id: `e${seq}`, kind, observed_at_utc: `2026-12-02T00:00:${String(seq).padStart(2, "0")}Z`, recorded_at_utc: "t",
           project_id: "p1", mission_id: null, task_id: taskId, attempt: 1, run_id: null, source: "s", actor_role: actor, actor_id: null,
           provider: null, model: null, session_id: null, provenance: "supervisor_measured", visibility: "project_local", payload,
           raw_ref: null, has_content: false };
}

const tr = (seq: number, taskId: string, from: string, to: string) => ev(seq, "task.transition", taskId, { from_state: from, to_state: to });

describe("relationOf", () => {
  it("maps dispatch and the principal↔worker transitions, and nothing else", () => {
    expect(relationOf(ev(1, "task.dispatched", "A"))).toBe("delegation");
    expect(relationOf(tr(2, "A", "RUNNING", "WORKER_DONE"))).toBe("handback");
    expect(relationOf(tr(3, "A", "WORKER_DONE", "REVIEWING"))).toBe("review");
    expect(relationOf(tr(4, "A", "REVIEWING", "CONTINUE"))).toBe("correction");
    expect(relationOf(tr(5, "A", "RETRY_WAIT", "CONTINUE"))).toBeNull(); // a retry is not a review correction
    expect(relationOf(tr(6, "A", "ACCEPTED", "MERGED"))).toBe("integration");
    expect(relationOf(tr(7, "A", "READY", "RUNNING"))).toBeNull();
    expect(relationOf(ev(8, "tool.started", "A"))).toBeNull();
  });
});

describe("buildTeam", () => {
  it("makes a worker instance of every task a worker has touched; untouched tasks are queued", () => {
    const team = buildTeam(snap([task("Q"), task("R", "RUNNING"), task("F", "WORKER_FAILED", { attempts: 1 }), task("M", "MERGED")],
                                [run("m1", "M")]), []);
    expect(team.workers.map((w) => w.taskId).sort()).toEqual(["F", "M", "R"]);
    expect(team.queued.map((t) => t.id)).toEqual(["Q"]);
  });

  it("orders running workers first, then finished ones by recency", () => {
    const team = buildTeam(snap([task("OLD", "MERGED"), task("NEW", "MERGED"), task("RUN", "RUNNING")], [
      run("o", "OLD", { ended_utc: "2026-11-01T00:00:00Z", started_utc: "2026-11-01T00:00:00Z" }),
      run("n", "NEW", { ended_utc: "2026-12-01T00:00:00Z", started_utc: "2026-12-01T00:00:00Z" }),
    ]), []);
    expect(team.workers.map((w) => w.taskId)).toEqual(["RUN", "NEW", "OLD"]);
    expect(team.workers[0].endedIso).toBeNull();
  });

  it("takes relations and the latest activity from events, per task", () => {
    const events = [ev(1, "task.dispatched", "A"), tr(2, "A", "RUNNING", "WORKER_DONE"), ev(3, "tool.started", "A"),
                    tr(4, "A", "WORKER_DONE", "REVIEWING"), tr(5, "A", "REVIEWING", "CONTINUE"), ev(6, "task.dispatched", "A"),
                    ev(7, "message.final", null, {}, "principal")];
    const team = buildTeam(snap([task("A", "RUNNING", { attempts: 2 })]), [...events].reverse());
    const a = team.workers[0];
    expect(a.lastRelation?.kind).toBe("delegation");
    expect(a.lastRelation?.event.seq).toBe(6);
    expect(a.lastEvent?.seq).toBe(6);
    expect(a.relationCounts).toEqual({ delegation: 2, handback: 1, review: 1, correction: 1, integration: 0 });
    expect(team.principalLast?.seq).toBe(7);
    expect(team.relationTotals.delegation).toBe(2);
  });

  it("labels the model as observed or configured, and unknown when neither exists", () => {
    const team = buildTeam(snap([task("A", "RUNNING", { model: "obs/a" }), task("B", "RUNNING"), task("C", "RUNNING")],
                                [run("b1", "B", { model: "obs/b" })], "cfg/w"), []);
    const by = new Map(team.workers.map((w) => [w.taskId, w.model]));
    expect(by.get("A")).toEqual({ value: "obs/a", source: "observed" });
    expect(by.get("B")).toEqual({ value: "obs/b", source: "observed" });
    expect(by.get("C")).toEqual({ value: "cfg/w", source: "configured" });
    const none = buildTeam(snap([task("D", "RUNNING")]), []);
    expect(none.workers[0].model).toEqual({ value: null, source: null });
  });

  it("counts completed worker runs and integrated tasks from the snapshot", () => {
    const team = buildTeam(snap([task("A", "MERGED"), task("B", "RUNNING")], [
      run("a1", "A", { ended_utc: "2026-12-01T01:00:00Z" }), run("b1", "B"), run("p1", null, { role: "principal", ended_utc: "x" }),
    ]), []);
    expect(team.stats).toEqual({ workerRunsRecorded: 2, workerRunsCompleted: 1, tasksIntegrated: 1 });
    expect(team.principalRun?.run_id).toBe("p1");
  });
});

describe("elapsed", () => {
  it("formats elapsed time and keeps an unknown start unknown", () => {
    const now = Date.parse("2026-12-04T01:02:03Z");
    expect(elapsed("2026-12-04T01:01:00Z", now)).toBe("1m 3s");
    expect(elapsed("2026-12-03T23:00:00Z", now)).toBe("2h 2m");
    expect(elapsed(null, now)).toBeNull();
    expect(elapsed("nonsense", now)).toBeNull();
  });
});
