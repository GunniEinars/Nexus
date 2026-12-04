import type { JSX } from "react";
import type { DccEvent, Snapshot, TaskView } from "../api/types";

/** Shown for anything DCC does not know. Never replace with a guess. */
const UNKNOWN = "unknown";

const STATE_ORDER = [
  "RUNNING",
  "READY",
  "CONTINUE",
  "RETRY_WAIT",
  "WORKER_DONE",
  "AWAITING_REVIEW",
  "ACCEPTED",
  "DISPATCH_FAILED",
  "PARKED",
  "HOLD",
];

const NOT_STARTED = new Set(["READY", "CONTINUE", "RETRY_WAIT"]);

/** Outstanding work: MERGED is done, CANCELLED and PARKED are not outstanding. */
function activeTasks(tasks: TaskView[]): TaskView[] {
  return tasks.filter((t) => t.state !== "MERGED" && t.state !== "CANCELLED" && t.state !== "PARKED");
}

/**
 * Ids of tasks that lie on a dependency cycle among outstanding tasks. A self-dependency counts.
 * Iterative Kosaraju so a long chain cannot overflow the stack.
 */
export function cycleMembers(tasks: TaskView[]): Set<string> {
  const active = activeTasks(tasks);
  const byId = new Map(active.map((t) => [t.id, t]));
  const adj = new Map<string, string[]>();
  const radj = new Map<string, string[]>();
  for (const t of active) {
    if (!adj.has(t.id)) adj.set(t.id, []);
    if (!radj.has(t.id)) radj.set(t.id, []);
  }
  for (const t of active) {
    const seen = new Set<string>();
    const deps: string[] = [];
    for (const dep of t.depends_on) {
      if (seen.has(dep) || !byId.has(dep)) continue;
      seen.add(dep);
      deps.push(dep);
      const back = radj.get(dep) ?? [];
      if (!back.includes(t.id)) back.push(t.id);
      radj.set(dep, back);
    }
    adj.set(t.id, deps);
  }

  const visited = new Set<string>();
  const order: string[] = [];
  for (const start of adj.keys()) {
    if (visited.has(start)) continue;
    visited.add(start);
    const stack: Array<[string, number]> = [[start, 0]];
    while (stack.length) {
      const frame = stack[stack.length - 1];
      const [node, index] = frame;
      const next = adj.get(node) ?? [];
      if (index < next.length) {
        frame[1] = index + 1;
        const child = next[index];
        if (!visited.has(child)) {
          visited.add(child);
          stack.push([child, 0]);
        }
      } else {
        order.push(node);
        stack.pop();
      }
    }
  }

  const component = new Map<string, number>();
  const members = new Set<string>();
  let componentId = 0;
  for (let i = order.length - 1; i >= 0; i -= 1) {
    const start = order[i];
    if (component.has(start)) continue;
    const nodes: string[] = [];
    const stack = [start];
    component.set(start, componentId);
    while (stack.length) {
      const node = stack.pop() as string;
      nodes.push(node);
      for (const parent of radj.get(node) ?? []) {
        if (!component.has(parent)) {
          component.set(parent, componentId);
          stack.push(parent);
        }
      }
    }
    const only = nodes.length === 1 ? nodes[0] : null;
    const selfLoop = only !== null && (adj.get(only) ?? []).includes(only);
    if (nodes.length > 1 || selfLoop) {
      for (const node of nodes) members.add(node);
    }
    componentId += 1;
  }
  return members;
}

function compareSequence(a: string[], b: string[]): number {
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] < b[i]) return -1;
    if (a[i] > b[i]) return 1;
  }
  return 0;
}

/** Longer sequence wins; equal lengths are broken by the lexicographically smallest ids. */
function betterSequence(a: string[], b: string[]): string[] {
  if (a.length !== b.length) return a.length > b.length ? a : b;
  return compareSequence(a, b) <= 0 ? a : b;
}

/**
 * Longest dependency chain over outstanding tasks (not MERGED, CANCELLED or PARKED), ordered from the
 * prerequisite to its last dependant. Dependencies on merged, cancelled, parked or missing tasks are ignored.
 * Cycle members are removed first, which leaves a DAG; longest paths are computed with a topological pass
 * (no exponential search).
 */
export function criticalPath(tasks: TaskView[]): string[] {
  const active = activeTasks(tasks);
  if (active.length === 0) return [];
  const cycles = cycleMembers(tasks);
  const remaining = active.filter((t) => !cycles.has(t.id));
  if (remaining.length === 0) return [];

  const remainIds = new Set(remaining.map((t) => t.id));
  // Edge prerequisite -> dependant: a path is a chain that must finish in that order.
  const successors = new Map<string, string[]>();
  const indegree = new Map<string, number>();
  for (const t of remaining) {
    successors.set(t.id, []);
    indegree.set(t.id, 0);
  }
  for (const t of remaining) {
    const seen = new Set<string>();
    for (const dep of t.depends_on) {
      if (dep === t.id || seen.has(dep) || !remainIds.has(dep)) continue;
      seen.add(dep);
      (successors.get(dep) as string[]).push(t.id);
      indegree.set(t.id, (indegree.get(t.id) as number) + 1);
    }
  }

  const queue: string[] = [];
  for (const [id, degree] of indegree) if (degree === 0) queue.push(id);
  const topo: string[] = [];
  for (let head = 0; head < queue.length; head += 1) {
    const node = queue[head];
    topo.push(node);
    for (const child of successors.get(node) ?? []) {
      const next = (indegree.get(child) as number) - 1;
      indegree.set(child, next);
      if (next === 0) queue.push(child);
    }
  }
  // cycleMembers removed every cycle, so topo covers the remaining graph; guard anyway.
  const usable = new Set(topo);

  const best = new Map<string, string[]>();
  for (let i = topo.length - 1; i >= 0; i -= 1) {
    const node = topo[i];
    let path = [node];
    for (const child of successors.get(node) ?? []) {
      if (!usable.has(child)) continue;
      path = betterSequence(path, [node, ...(best.get(child) as string[])]);
    }
    best.set(node, path);
  }

  let result: string[] = [];
  for (const t of remaining) {
    const path = best.get(t.id);
    if (path) result = betterSequence(result, path);
  }
  return result;
}

function latestScopeWait(taskId: string, events: DccEvent[]): DccEvent | null {
  let wait: DccEvent | null = null;
  let barrier = Number.NEGATIVE_INFINITY;
  for (const event of events) {
    if (event.task_id !== taskId) continue;
    if (event.kind === "legacy.scope_wait" && (wait === null || event.seq > wait.seq)) wait = event;
    if (event.kind === "task.dispatched" || event.kind === "task.transition") {
      if (event.seq > barrier) barrier = event.seq;
    }
  }
  if (wait === null || barrier > wait.seq) return null;
  return wait;
}

function stateOf(byId: Map<string, TaskView>, id: string): string {
  return byId.get(id)?.state ?? "missing";
}

/** Human-readable reasons why a task is not running (empty for RUNNING and MERGED). */
export function whyNotRunning(task: TaskView, snapshot: Snapshot, events: DccEvent[]): string[] {
  if (task.state === "RUNNING" || task.state === "MERGED") return [];

  const tasks = snapshot.tasks.some((t) => t.id === task.id) ? snapshot.tasks : [...snapshot.tasks, task];
  const byId = new Map(tasks.map((t) => [t.id, t]));
  const cycles = cycleMembers(tasks);
  const reasons: string[] = [];

  if (task.state === "WORKER_DONE" || task.state === "AWAITING_REVIEW") {
    reasons.push("awaiting principal review");
  } else if (task.state === "ACCEPTED") {
    reasons.push("accepted, not merged");
  } else if (task.state === "PARKED" || task.state === "DISPATCH_FAILED" || task.state === "HOLD") {
    reasons.push(`state ${task.state}`);
  }

  for (const dep of task.depends_on) {
    const depTask = byId.get(dep);
    if (depTask && depTask.state === "MERGED") continue;
    reasons.push(`depends on ${dep} (${depTask ? depTask.state : "missing"})`);
  }

  if (cycles.has(task.id)) reasons.push("dependency cycle");

  const notStarted = NOT_STARTED.has(task.state);
  if (notStarted) {
    const wait = latestScopeWait(task.id, events);
    if (wait) {
      const blockedBy = wait.payload.blocked_by;
      reasons.push(`waiting for write scope held by ${typeof blockedBy === "string" && blockedBy ? blockedBy : UNKNOWN}`);
    }
  }

  if (notStarted) {
    if (snapshot.supervisor.paused) reasons.push("dispatch paused");
    if (!snapshot.supervisor.running) reasons.push("supervisor not running");
  }

  if (snapshot.auth_hold !== null) reasons.push("auth hold (principal activations halted)");

  return reasons;
}

function orderedStates(tasks: TaskView[]): string[] {
  const present = new Set(tasks.map((t) => t.state));
  const ordered = STATE_ORDER.filter((state) => present.has(state));
  const known = new Set(STATE_ORDER);
  const others = [...present].filter((state) => state !== "MERGED" && !known.has(state)).sort();
  const merged = present.has("MERGED") ? ["MERGED"] : [];
  return [...ordered, ...others, ...merged];
}

/** Read-only plan: tasks grouped by state, dependency reasons, scope waits and the critical path. */
export function PlanView(props: { snapshot: Snapshot; events: DccEvent[] }): JSX.Element {
  const { snapshot, events } = props;
  const byId = new Map(snapshot.tasks.map((t) => [t.id, t]));
  const groups = new Map<string, TaskView[]>();
  for (const task of snapshot.tasks) {
    const list = groups.get(task.state) ?? [];
    list.push(task);
    groups.set(task.state, list);
  }
  const path = criticalPath(snapshot.tasks);

  return (
    <div className="plan">
      {snapshot.auth_hold !== null && (
        <p role="alert" className="error auth-hold">
          <strong>Auth hold:</strong> {snapshot.auth_hold}
        </p>
      )}
      <section aria-label="Critical path">
        <h2>Critical path</h2>
        <p>{path.length ? path.join(" → ") : "none"}</p>
      </section>
      {orderedStates(snapshot.tasks).map((state) => (
        <section key={state} aria-label={state}>
          <h2>{state}</h2>
          <ul>
            {(groups.get(state) ?? []).map((task) => {
              const reasons = whyNotRunning(task, snapshot, events);
              return (
                <li key={task.id}>
                  <strong>{task.id}</strong>
                  <span> · attempts {task.attempts}</span>
                  <span>
                    {" "}
                    · branch <span>{task.branch ?? UNKNOWN}</span>
                  </span>
                  <span>
                    {" "}
                    · depends on{" "}
                    {task.depends_on.length
                      ? task.depends_on.map((dep) => `${dep} (${stateOf(byId, dep)})`).join(", ")
                      : "none"}
                  </span>
                  {reasons.length > 0 && (
                    <ul aria-label={`Reasons for ${task.id}`}>
                      {reasons.map((reason, index) => (
                        <li key={index}>{reason}</li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
