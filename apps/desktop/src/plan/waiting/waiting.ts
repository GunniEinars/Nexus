// N33 (night finding 2026-12-11): why a task is waiting, in plain words. Pure and read-only: it reads only the
// snapshot's task records (state, depends_on, priority, write_scope) and the configured worker count, and never
// calls the bridge. The rules are applied in order: an unmerged dependency, a write-scope overlap with active
// work, then a full worker pool. A task that is already running or finished is not waiting, so it yields null.
import type { TaskView } from "../../api/types";

/** States in which a task is still waiting to be dispatched (PlanView's NOT_STARTED set). */
const WAITING_STATES = new Set(["READY", "CONTINUE", "RETRY_WAIT"]);

/** Other tasks whose write scope still blocks a waiting task: their work is in flight or not yet merged. */
const SCOPE_BLOCKING_STATES = new Set(["RUNNING", "WORKER_DONE", "REVIEWING", "ACCEPTED", "NEEDS_FIX"]);

/** Split a scope pattern into path segments. Either separator and "./" are accepted; empty segments are dropped. */
function segments(pattern: string): string[] {
  return pattern.replace(/\\/g, "/").split("/").filter((part) => part !== "" && part !== ".");
}

function isWildcard(part: string): boolean {
  return part.includes("*");
}

/** The literal segments before the first wildcard; every segment when the pattern has none. */
function literalPrefix(parts: string[]): string[] {
  const at = parts.findIndex(isWildcard);
  return at < 0 ? parts : parts.slice(0, at);
}

function isSegmentPrefix(prefix: string[], full: string[]): boolean {
  if (prefix.length > full.length) return false;
  return prefix.every((part, index) => part === full[index]);
}

/**
 * True when the two write-scope patterns could match at least one common path. Comparison is segment-wise and
 * conservative: `**` spans any depth and `*` stays inside one segment, but once a pattern reaches a wildcard its
 * literal prefix decides the answer (one literal prefix must start the other). Two literal paths overlap only when
 * they are equal. This deliberately over-reports a possible overlap rather than let a task wait silently.
 */
export function scopesOverlap(a: string, b: string): boolean {
  const left = segments(a);
  const right = segments(b);
  if (left.length === 0 || right.length === 0) return false;
  if (!left.some(isWildcard) && !right.some(isWildcard)) {
    return left.length === right.length && left.every((part, index) => part === right[index]);
  }
  const leftPrefix = literalPrefix(left);
  const rightPrefix = literalPrefix(right);
  return isSegmentPrefix(leftPrefix, rightPrefix) || isSegmentPrefix(rightPrefix, leftPrefix);
}

/**
 * The literal directory two overlapping patterns share ("src/a" for "src/a/**" and "src/a/b.py"). "." stands for the
 * repository root. Call it only after `scopesOverlap` said yes, so one literal prefix always starts the other.
 */
export function sharedScopePrefix(a: string, b: string): string {
  const left = literalPrefix(segments(a));
  const right = literalPrefix(segments(b));
  const common: string[] = [];
  for (let index = 0; index < Math.min(left.length, right.length); index += 1) {
    if (left[index] !== right[index]) break;
    common.push(left[index]);
  }
  return common.length > 0 ? common.join("/") : ".";
}

function scopeList(task: TaskView): string[] {
  const scope = task.write_scope;
  if (!Array.isArray(scope)) return [];
  return scope.filter((pattern): pattern is string => typeof pattern === "string" && pattern.trim() !== "");
}

/** The first dependency that is absent or not MERGED, in `depends_on` order; null when every dependency merged. */
function unmergedDependency(task: TaskView, byId: Map<string, TaskView>): string | null {
  for (const depId of task.depends_on ?? []) {
    const dep = byId.get(depId);
    if (!dep || dep.state !== "MERGED") return depId;
  }
  return null;
}

interface ScopeWait {
  /** The active task whose scope overlaps. */
  task: TaskView;
  /** The literal directory both writes touch. */
  prefix: string;
}

/** The first active task whose write scope overlaps this the task's scope, in snapshot order; null when none does. */
function scopeWait(task: TaskView, tasks: TaskView[]): ScopeWait | null {
  const mine = scopeList(task);
  if (mine.length === 0) return null;
  for (const other of tasks) {
    if (other.id === task.id) continue;
    if (!SCOPE_BLOCKING_STATES.has(other.state)) continue;
    const theirs = scopeList(other);
    if (theirs.length === 0) continue;
    for (const myPattern of mine) {
      for (const theirPattern of theirs) {
        if (scopesOverlap(myPattern, theirPattern)) {
          return { task: other, prefix: sharedScopePrefix(myPattern, theirPattern) };
        }
      }
    }
  }
  return null;
}

function priorityOf(task: TaskView): number {
  return typeof task.priority === "number" && Number.isFinite(task.priority)
    ? task.priority
    : Number.POSITIVE_INFINITY;
}

/** Lower priority number goes first; the id breaks ties so the answer never depends on list order. */
function byPriority(a: TaskView, b: TaskView): number {
  const delta = priorityOf(a) - priorityOf(b);
  if (delta !== 0) return delta;
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}

/** The passed task first, then every distinct task from the snapshot (the passed record is the freshest). */
function uniqueTasks(task: TaskView, allTasks: TaskView[]): TaskView[] {
  const byId = new Map<string, TaskView>();
  byId.set(task.id, task);
  for (const other of Array.isArray(allTasks) ? allTasks : []) {
    if (!other || typeof other !== "object" || typeof other.id !== "string") continue;
    if (!byId.has(other.id)) byId.set(other.id, other);
  }
  return [...byId.values()];
}

/**
 * One plain sentence saying why `task` is waiting, or null when it is not waiting. Rules, in order: an unmerged
 * dependency, a write-scope overlap with active work, then a full worker pool. When several ready tasks wait for a
 * slot, the one with the lowest priority number (the next to run) says "Next in line"; the others say how many
 * workers are busy.
 */
export function whyWaiting(task: TaskView, allTasks: TaskView[], maxWorkers: number | null): string | null {
  if (!task || typeof task !== "object") return null;
  if (!WAITING_STATES.has(task.state)) return null;
  const tasks = uniqueTasks(task, allTasks);
  const byId = new Map(tasks.map((entry) => [entry.id, entry]));

  const depId = unmergedDependency(task, byId);
  if (depId) return `Waits for ${depId} to be merged`;

  const overlap = scopeWait(task, tasks);
  if (overlap) return `Waits for ${overlap.task.id}: both change ${overlap.prefix}`;

  if (typeof maxWorkers !== "number" || !Number.isFinite(maxWorkers)) return null;
  const running = tasks.filter((entry) => entry.state === "RUNNING").length;
  if (running < maxWorkers) return null;

  const slotWaiters = tasks
    .filter((entry) => WAITING_STATES.has(entry.state))
    .filter((entry) => unmergedDependency(entry, byId) === null && scopeWait(entry, tasks) === null)
    .sort(byPriority);
  if (slotWaiters.length > 1 && slotWaiters[0].id === task.id) return "Next in line";
  return `Waits for a free worker (${running} of ${maxWorkers} busy)`;
}
