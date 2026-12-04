// Live team model (SIGNAL_2.md §6 Team): agent INSTANCES derived only from the snapshot and the retained events.
// The principal, the advisor (off unless the owner authorizes it, D14), the supervisor/dispatcher, and one worker
// instance per task that has had a worker (a recorded run, a dispatch attempt, or RUNNING now). Relations between
// the principal and a worker come from events only. Pure; no invented activity.
import type { DccEvent, RunView, Snapshot, TaskView } from "../api/types";
import { latestRun } from "../views/teamLayout";

export type RelationKind = "delegation" | "handback" | "review" | "correction" | "integration";

export interface RelationMeta {
  label: string;
  /** Plural noun for counts ("2 delegations"). */
  noun: [string, string];
  tone: "blue" | "cyan" | "violet" | "amber" | "emerald";
  /** down = principal → worker; up = worker → principal. Drives the direction of a live pulse. */
  direction: "down" | "up";
}

export const RELATIONS: RelationKind[] = ["delegation", "handback", "review", "correction", "integration"];

export const RELATION_META: Record<RelationKind, RelationMeta> = {
  delegation: { label: "Delegated", noun: ["delegation", "delegations"], tone: "blue", direction: "down" },
  handback: { label: "Handed back", noun: ["handback", "handbacks"], tone: "cyan", direction: "up" },
  review: { label: "In review", noun: ["review", "reviews"], tone: "violet", direction: "down" },
  correction: { label: "Correction requested", noun: ["correction", "corrections"], tone: "amber", direction: "down" },
  integration: { label: "Integrated", noun: ["integration", "integrations"], tone: "emerald", direction: "up" },
};

const str = (v: unknown) => (typeof v === "string" ? v : "");

/** The principal↔worker relation an event records, or null. Mirrors describeEvent's reading of transitions. */
export function relationOf(e: DccEvent): RelationKind | null {
  if (e.kind === "task.dispatched") return "delegation";
  if (e.kind !== "task.transition") return null;
  const pl = (e.payload ?? {}) as Record<string, unknown>;
  const to = str(pl.to_state), from = str(pl.from_state);
  if (to === "WORKER_DONE") return "handback";
  if (to === "REVIEWING") return "review";
  if (to === "CONTINUE" && from !== "RETRY_WAIT") return "correction";
  if (to === "MERGED") return "integration";
  return null;
}

export interface ModelValue {
  value: string | null;
  /** observed = recorded on the task or its run; configured = configuration, not an observation. */
  source: "observed" | "configured" | null;
}

export function modelFor(task: TaskView, run: RunView | null, snapshot: Snapshot): ModelValue {
  if (task.model && task.model.trim() !== "") return { value: task.model, source: "observed" };
  if (run?.model && run.model.trim() !== "") return { value: run.model, source: "observed" };
  const configured = snapshot.configured?.worker_model;
  if (configured && configured.trim() !== "") return { value: configured, source: "configured" };
  return { value: null, source: null };
}

export interface WorkerInstance {
  taskId: string;
  task: TaskView;
  run: RunView | null;
  runCount: number;
  running: boolean;
  model: ModelValue;
  startedIso: string | null;
  endedIso: string | null;
  lastEvent: DccEvent | null;
  lastRelation: { kind: RelationKind; event: DccEvent } | null;
  relationCounts: Record<RelationKind, number>;
}

export interface TeamModel {
  workers: WorkerInstance[];
  /** Tasks no worker has taken yet (they belong to Plan; Team only counts them). */
  queued: TaskView[];
  principalLast: DccEvent | null;
  principalRun: RunView | null;
  supervisorLast: DccEvent | null;
  relationTotals: Record<RelationKind, number>;
  stats: { workerRunsCompleted: number; workerRunsRecorded: number; tasksIntegrated: number };
}

function emptyCounts(): Record<RelationKind, number> {
  return { delegation: 0, handback: 0, review: 0, correction: 0, integration: 0 };
}

function time(iso: string | null | undefined): number {
  if (!iso) return Number.NEGATIVE_INFINITY;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? Number.NEGATIVE_INFINITY : t;
}

function isWorkerRun(run: RunView): boolean {
  return run.role === "worker" || (run.role == null && run.task_id != null);
}

/** A task is a worker instance once a worker has been involved with it. */
export function hasWorker(task: TaskView, runCount: number): boolean {
  return task.state === "RUNNING" || task.attempts > 0 || runCount > 0;
}

export function buildTeam(snapshot: Snapshot, events: DccEvent[]): TeamModel {
  const ordered = [...events].sort((a, b) => a.seq - b.seq);
  const lastByTask = new Map<string, DccEvent>();
  const relByTask = new Map<string, { kind: RelationKind; event: DccEvent }>();
  const countsByTask = new Map<string, Record<RelationKind, number>>();
  const totals = emptyCounts();
  let principalLast: DccEvent | null = null;
  let supervisorLast: DccEvent | null = null;
  for (const e of ordered) {
    if (e.actor_role === "principal") principalLast = e;
    if (e.actor_role === "supervisor" && !e.task_id) supervisorLast = e;
    if (!e.task_id) continue;
    lastByTask.set(e.task_id, e);
    const rel = relationOf(e);
    if (!rel) continue;
    relByTask.set(e.task_id, { kind: rel, event: e });
    const c = countsByTask.get(e.task_id) ?? emptyCounts();
    c[rel] += 1;
    countsByTask.set(e.task_id, c);
    totals[rel] += 1;
  }

  const runsByTask = new Map<string, number>();
  for (const run of snapshot.runs) if (run.task_id) runsByTask.set(run.task_id, (runsByTask.get(run.task_id) ?? 0) + 1);

  const workers: WorkerInstance[] = [];
  const queued: TaskView[] = [];
  for (const task of snapshot.tasks) {
    const runCount = runsByTask.get(task.id) ?? 0;
    if (!hasWorker(task, runCount)) { queued.push(task); continue; }
    const run = latestRun(snapshot, task.id);
    workers.push({
      taskId: task.id,
      task,
      run,
      runCount,
      running: task.state === "RUNNING",
      model: modelFor(task, run, snapshot),
      startedIso: run?.started_utc ?? task.started ?? null,
      endedIso: task.state === "RUNNING" ? null : run?.ended_utc ?? null,
      lastEvent: lastByTask.get(task.id) ?? null,
      lastRelation: relByTask.get(task.id) ?? null,
      relationCounts: countsByTask.get(task.id) ?? emptyCounts(),
    });
  }
  const recency = (w: WorkerInstance) => Math.max(time(w.endedIso), time(w.startedIso), time(w.lastEvent?.observed_at_utc));
  workers.sort((a, b) => {
    if (a.running !== b.running) return a.running ? -1 : 1;
    if (a.running) return a.taskId < b.taskId ? -1 : a.taskId > b.taskId ? 1 : 0;
    const d = recency(b) - recency(a);
    if (d !== 0 && Number.isFinite(d)) return d;
    return a.taskId < b.taskId ? -1 : a.taskId > b.taskId ? 1 : 0;
  });

  let principalRun: RunView | null = null;
  for (const run of snapshot.runs) {
    if (run.role !== "principal") continue;
    if (!principalRun || time(run.started_utc) > time(principalRun.started_utc)) principalRun = run;
  }

  const workerRuns = snapshot.runs.filter(isWorkerRun);
  return {
    workers,
    queued,
    principalLast,
    principalRun,
    supervisorLast,
    relationTotals: totals,
    stats: {
      workerRunsRecorded: workerRuns.length,
      workerRunsCompleted: workerRuns.filter((r) => r.ended_utc != null).length,
      tasksIntegrated: snapshot.tasks.filter((t) => t.state === "MERGED").length,
    },
  };
}

/** Elapsed wall time as "4m 12s"; null when the start is unknown. */
export function elapsed(iso: string | null | undefined, now: number): string | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

export function plural(n: number, noun: [string, string]): string {
  return `${n} ${n === 1 ? noun[0] : noun[1]}`;
}
