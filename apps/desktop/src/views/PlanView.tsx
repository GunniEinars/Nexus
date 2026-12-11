import { useMemo, useState } from "react";
import type { JSX, ReactNode } from "react";
import dagre from "@dagrejs/dagre";
import { GitBranch, Route, X } from "lucide-react";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { Empty, Mono, StateGlyph, StatusBadge, Timestamp, Unknown } from "../design/primitives";
import { STATE_ORDER as UI_STATE_ORDER, stateVisual, type StateVisual, type UiState } from "../design/states";
import { PLAN_HELD_LABEL, isPlanHeld, planHolds, type PlanHoldState } from "../plans/holds";
import { WaitingNote } from "../plan/waiting/WaitingNote";
import "./PlanView.css";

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

/**
 * The one human label for a harness state, shared by the board columns, the graph nodes and the legend.
 * It follows the Signal 2 work-state vocabulary (design/states.ts) but names WORKER_DONE for what it is
 * ("Worker done") instead of "Submitted", and never turns an unmapped harness state into a guessed UI state.
 */
const BOARD_STATE_LABELS: Record<string, string> = {
  WORKER_DONE: "Worker done",
  AWAITING_REVIEW: "Awaiting review",
};

export function boardStateLabel(state: string | null | undefined): string {
  if (!state) return stateVisual(state).label;
  const explicit = BOARD_STATE_LABELS[state];
  if (explicit) return explicit;
  const v = stateVisual(state);
  return v.ui === "unknown" ? state : v.label;
}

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

/** Plan message id when the derivation says this task is held for a plan approval, else null. Never guesses. */
function planHeldId(holds: PlanHoldState, taskId: string): string | null {
  if (!isPlanHeld(holds, taskId)) return null;
  const messageId = holds.heldFor[taskId];
  return messageId ? messageId : null;
}

/** Plan message id when a loaded release event returned this non-HOLD task to work, else null. */
function planReleasedId(holds: PlanHoldState, task: TaskView): string | null {
  if (task.state === "HOLD") return null;
  if (!Object.prototype.hasOwnProperty.call(holds.releasedBy, task.id)) return null;
  const messageId = holds.releasedBy[task.id];
  return messageId ? messageId : null;
}

/** Human-readable reasons why a task is not running (empty for RUNNING and MERGED). */
export function whyNotRunning(task: TaskView, snapshot: Snapshot, events: DccEvent[], holds?: PlanHoldState): string[] {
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
    // D66: a plan hold is a wait for the owner's approval, not an ordinary blocked/failed reason (D26 keeps HOLD).
    const heldPlan = task.state === "HOLD" ? planHeldId(holds ?? planHolds(events, snapshot.tasks), task.id) : null;
    reasons.push(heldPlan ? `waiting for the owner to approve plan ${heldPlan}` : `state ${task.state}`);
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


// ---------------------------------------------------------------------------------------------------------------
// Dependency graph layout (pure). Dagre owns positions; edges run prerequisite → dependant, left to right.

export const PLAN_NODE_W = 188;
export const PLAN_NODE_H = 62;
/** Above this many visible tasks the graph is not drawn; the board below still lists every task. */
export const PLAN_GRAPH_MAX = 300;

export type PlanScope = "outstanding" | "all";

export interface PlanGraphPoint { x: number; y: number }
export interface PlanGraphNode {
  id: string; task: TaskView; x: number; y: number; rank: number; critical: boolean; cycle: boolean;
}
export interface PlanGraphEdge { from: string; to: string; critical: boolean; points: PlanGraphPoint[] }
export interface PlanGraph { nodes: PlanGraphNode[]; edges: PlanGraphEdge[]; width: number; height: number }

/** Tasks shown in the graph: "outstanding" hides MERGED and CANCELLED (PARKED stays visible: it needs a decision). */
export function graphTasks(tasks: TaskView[], scope: PlanScope): TaskView[] {
  return scope === "all" ? tasks : tasks.filter((t) => t.state !== "MERGED" && t.state !== "CANCELLED");
}

export function planGraph(tasks: TaskView[], path: string[], cycles: Set<string>): PlanGraph {
  const ids = new Set(tasks.map((t) => t.id));
  const onPath = new Set<string>();
  for (let i = 0; i + 1 < path.length; i += 1) onPath.add(`${path[i]}>${path[i + 1]}`);
  const pathNodes = new Set(path);
  const edges: Array<{ from: string; to: string; critical: boolean }> = [];
  const seenEdge = new Set<string>();
  for (const t of tasks) {
    for (const dep of t.depends_on) {
      const key = `${dep}>${t.id}`;
      if (!ids.has(dep) || seenEdge.has(key)) continue;
      seenEdge.add(key);
      edges.push({ from: dep, to: t.id, critical: onPath.has(key) });
    }
  }
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "LR", nodesep: 18, ranksep: 56, marginx: 16, marginy: 16 });
  g.setDefaultEdgeLabel(() => ({}));
  for (const t of tasks) g.setNode(t.id, { width: PLAN_NODE_W, height: PLAN_NODE_H });
  for (const e of edges) if (e.from !== e.to) g.setEdge(e.from, e.to);
  dagre.layout(g);
  const nodes = tasks.map((t) => {
    const p = g.node(t.id) as { x?: number; y?: number; rank?: number } | undefined;
    return {
      id: t.id, task: t,
      x: (p?.x ?? PLAN_NODE_W / 2) - PLAN_NODE_W / 2,
      y: (p?.y ?? PLAN_NODE_H / 2) - PLAN_NODE_H / 2,
      rank: typeof p?.rank === "number" ? p.rank : 0,
      critical: pathNodes.has(t.id),
      cycle: cycles.has(t.id),
    };
  });
  const laidOut: PlanGraphEdge[] = [];
  for (const e of edges) {
    if (e.from === e.to) continue;
    const label = g.edge(e.from, e.to) as { points?: PlanGraphPoint[] } | undefined;
    laidOut.push({ ...e, points: (label?.points ?? []).map((p) => ({ x: p.x, y: p.y })) });
  }
  const width = Math.max(0, ...nodes.map((n) => n.x + PLAN_NODE_W)) + 16;
  const height = Math.max(0, ...nodes.map((n) => n.y + PLAN_NODE_H)) + 16;
  return { nodes, edges: laidOut, width, height };
}

// ---------------------------------------------------------------------------------------------------------------
// View

function shortId(v: string | null | undefined): string | null {
  if (!v) return null;
  return v.length > 12 ? `${v.slice(0, 8)}…` : v;
}

/**
 * A visible edge from the prerequisite's right border to the dependant's left border. Dagre's routing
 * waypoints are kept when they lie between the two nodes (long edges route around the ranks in between);
 * the endpoints are pinned to the node borders so the arrowhead lands on the target.
 */
function edgePath(a: PlanGraphNode, b: PlanGraphNode, points: PlanGraphPoint[]): string {
  const start = { x: a.x + PLAN_NODE_W, y: a.y + PLAN_NODE_H / 2 };
  const end = { x: b.x - 2, y: b.y + PLAN_NODE_H / 2 };
  const waypoints = points.filter((p) => p.x > start.x + 0.5 && p.x < end.x - 0.5);
  const pts = [start, ...waypoints, end];
  return pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="plan-fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function TaskDetail({ task, snapshot, events, byId, critical, holds, onSelect, onClose }: {
  task: TaskView; snapshot: Snapshot; events: DccEvent[]; byId: Map<string, TaskView>; critical: boolean;
  holds: PlanHoldState; onSelect: (id: string) => void; onClose: () => void;
}) {
  const reasons = whyNotRunning(task, snapshot, events, holds);
  const heldPlanId = planHeldId(holds, task.id);
  const releasedPlanId = planReleasedId(holds, task);
  const dependants = snapshot.tasks.filter((t) => t.depends_on.includes(task.id));
  return (
    <aside className="plan-detail" aria-label={`Task ${task.id} details`}>
      <header className="plan-detail-head">
        <div className="plan-detail-title">
          <span className="plan-detail-id">{task.id}</span>
          {critical && <span className="state-chip tone-violet">critical path</span>}
        </div>
        <button type="button" className="btn ghost plan-detail-close" onClick={onClose} aria-label="Close task details">
          <X size={14} aria-hidden />
        </button>
      </header>
      <div className="plan-detail-state">
        {heldPlanId ? (
          <>
            <span className="state-chip pv-plan-held" title={`Held for plan approval · plan ${heldPlanId}`}>
              <span className="plan-held-dot" aria-hidden /> {PLAN_HELD_LABEL}
            </span>
            <Mono>{task.state}</Mono>
          </>
        ) : (
          <>
            <StatusBadge state={task.state} />
            <Mono>{task.state}</Mono>
          </>
        )}
      </div>
      {heldPlanId && (
        <div className="plan-detail-planhold pv-plan-held">
          <div className="plan-detail-label">Plan approval</div>
          <div className="plan-held-line"><span className="plan-held-dot" aria-hidden /> {PLAN_HELD_LABEL}</div>
          <div className="plan-held-plan">plan <Mono>{heldPlanId}</Mono></div>
        </div>
      )}
      {releasedPlanId && (
        <div className="plan-detail-released" aria-label={`released by plan ${releasedPlanId} approval`}>
          released by plan <Mono>{releasedPlanId}</Mono> approval
        </div>
      )}
      {reasons.length > 0 && (
        <div className="plan-detail-why">
          <div className="plan-detail-label">Why it is not running</div>
          <ul>{reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
        </div>
      )}
      <dl className="plan-facts">
        <Fact label="Branch">{task.branch ? <Mono>{task.branch}</Mono> : <Unknown what="branch" />}</Fact>
        <Fact label="Priority"><span className="num">{task.priority}</span></Fact>
        <Fact label="Attempts"><span className="num">{task.attempts}</span></Fact>
        <Fact label="Model">{task.model ? <Mono>{task.model}</Mono> : <Unknown what="model" />}</Fact>
        <Fact label="Session">{task.session_id ? <Mono title={task.session_id}>{shortId(task.session_id)}</Mono> : <Unknown what="session" />}</Fact>
        <Fact label="Started"><Timestamp iso={task.started} /></Fact>
      </dl>
      <div className="plan-detail-block">
        <div className="plan-detail-label">Depends on</div>
        {task.depends_on.length === 0 ? <span className="muted small">no dependencies</span> : (
          <ul className="plan-dep-list">
            {task.depends_on.map((dep) => (
              <li key={dep}>
                {byId.has(dep)
                  ? <button type="button" className="plan-dep" onClick={() => onSelect(dep)}><Mono>{dep}</Mono><StatusBadge state={byId.get(dep)?.state} /></button>
                  : <span className="plan-dep is-missing"><Mono>{dep}</Mono><span className="unknown">missing</span></span>}
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="plan-detail-block">
        <div className="plan-detail-label">Required by</div>
        {dependants.length === 0 ? <span className="muted small">no dependants</span> : (
          <ul className="plan-dep-list">
            {dependants.map((d) => (
              <li key={d.id}><button type="button" className="plan-dep" onClick={() => onSelect(d.id)}><Mono>{d.id}</Mono><StatusBadge state={d.state} /></button></li>
            ))}
          </ul>
        )}
      </div>
      <div className="plan-detail-block">
        <div className="plan-detail-label">Write scope</div>
        {task.write_scope === null ? <Unknown what="write scope" /> : task.write_scope.length === 0
          ? <span className="muted small">empty</span>
          : <ul className="plan-scope">{task.write_scope.map((s, i) => <li key={`${s}-${i}`}><Mono>{s}</Mono></li>)}</ul>}
      </div>
    </aside>
  );
}

/** Read-only plan: dependency graph, critical path, tasks grouped by state with reasons and scope waits. */
export function PlanView(props: { snapshot: Snapshot; events: DccEvent[] }): JSX.Element {
  const { snapshot, events } = props;
  const [scope, setScope] = useState<PlanScope>("outstanding");
  const [pathOnly, setPathOnly] = useState(false);
  const [hidden, setHidden] = useState<Set<UiState>>(new Set());
  const [hideHeld, setHideHeld] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const holds = useMemo(() => planHolds(events, snapshot.tasks), [events, snapshot.tasks]);
  const byId = useMemo(() => new Map(snapshot.tasks.map((t) => [t.id, t])), [snapshot.tasks]);
  const groups = new Map<string, TaskView[]>();
  for (const task of snapshot.tasks) {
    const list = groups.get(task.state) ?? [];
    list.push(task);
    groups.set(task.state, list);
  }
  const path = useMemo(() => criticalPath(snapshot.tasks), [snapshot.tasks]);
  const cycles = useMemo(() => cycleMembers(snapshot.tasks), [snapshot.tasks]);
  const pathSet = useMemo(() => new Set(path), [path]);

  const scoped = useMemo(() => graphTasks(snapshot.tasks, scope), [snapshot.tasks, scope]);
  const legend = useMemo(() => {
    const counts = new Map<UiState, { v: StateVisual; count: number; sample: string }>();
    for (const t of scoped) {
      if (isPlanHeld(holds, t.id)) continue; // its own "Held for plan" legend item below (D66)
      const v = stateVisual(t.state);
      const c = counts.get(v.ui);
      if (c) c.count += 1; else counts.set(v.ui, { v, count: 1, sample: t.state });
    }
    return UI_STATE_ORDER.filter((ui) => counts.has(ui))
      .map((ui) => ({ ui, ...(counts.get(ui) as { v: StateVisual; count: number; sample: string }) }));
  }, [scoped, holds]);
  const heldCount = useMemo(
    () => scoped.reduce((n, t) => n + (isPlanHeld(holds, t.id) ? 1 : 0), 0),
    [scoped, holds],
  );
  const visible = useMemo(() => scoped.filter((t) => {
    if (pathOnly && !pathSet.has(t.id)) return false;
    // A plan hold has its own legend item, so the ordinary "Blocked" filter does not govern it.
    if (isPlanHeld(holds, t.id)) return !hideHeld;
    return !hidden.has(stateVisual(t.state).ui);
  }), [scoped, hidden, hideHeld, holds, pathOnly, pathSet]);
  const tooMany = visible.length > PLAN_GRAPH_MAX;
  const graph = useMemo(() => (tooMany ? null : planGraph(visible, path, cycles)), [visible, path, cycles, tooMany]);
  const nodeById = useMemo(() => new Map((graph?.nodes ?? []).map((n) => [n.id, n])), [graph]);

  const selected = selectedId ? byId.get(selectedId) ?? null : null;
  const related = useMemo(() => {
    if (!selected) return null;
    const s = new Set<string>([selected.id, ...selected.depends_on]);
    for (const t of snapshot.tasks) if (t.depends_on.includes(selected.id)) s.add(t.id);
    return s;
  }, [selected, snapshot.tasks]);

  const outstanding = snapshot.tasks.filter((t) => t.state !== "MERGED" && t.state !== "CANCELLED").length;
  const active = snapshot.tasks.filter((t) => t.state === "RUNNING").length;
  const integrated = snapshot.tasks.filter((t) => t.state === "MERGED").length;
  const toggleState = (ui: UiState) => setHidden((prev) => {
    const next = new Set(prev);
    if (next.has(ui)) next.delete(ui); else next.add(ui);
    return next;
  });
  const select = (id: string) => setSelectedId((cur) => (cur === id ? null : id));

  const renderNode = (n: PlanGraphNode, grid: boolean) => {
    const v = stateVisual(n.task.state);
    const heldPlanId = planHeldId(holds, n.id);
    const stateLabel = heldPlanId ? PLAN_HELD_LABEL : boardStateLabel(n.task.state);
    const dim = related !== null && !related.has(n.id);
    return (
      <button key={n.id} type="button"
              data-task-id={n.id}
              data-state={n.task.state}
              data-state-label={stateLabel}
              data-rank={n.rank}
              data-x={Math.round(n.x)}
              data-y={Math.round(n.y)}
              className={`plan-node tone-${v.tone}${heldPlanId ? " pv-plan-held" : ""}${n.critical ? " is-critical" : ""}${n.cycle ? " is-cycle" : ""}${selectedId === n.id ? " is-selected" : ""}${dim ? " is-dim" : ""}`}
              style={grid ? undefined : { left: n.x, top: n.y, width: PLAN_NODE_W, height: PLAN_NODE_H }}
              aria-pressed={selectedId === n.id}
              aria-label={`Task ${n.id}, ${stateLabel}${n.critical ? ", on the critical path" : ""}${n.cycle ? ", on a dependency cycle" : ""}`}
              onClick={() => select(n.id)}>
        <span className="plan-node-top">
          <span className="plan-node-id">{n.id}</span>
          {n.critical && <span className="plan-node-crit" title="On the critical path"><Route size={11} aria-hidden /></span>}
        </span>
        <span className="plan-node-state"
              title={heldPlanId ? `Held for plan approval · plan ${heldPlanId}` : undefined}>
          {heldPlanId ? <span className="plan-held-dot" aria-hidden /> : <StateGlyph v={v} />} {stateLabel}
          {n.task.attempts > 1 && <span className="plan-node-att">· attempt {n.task.attempts}</span>}
          {n.cycle && <span className="plan-node-att warn">· cycle</span>}
        </span>
      </button>
    );
  };

  return (
    <div className="plan plan2">
      {snapshot.auth_hold !== null && (
        <p role="alert" className="error auth-hold">
          <strong>Auth hold:</strong> {snapshot.auth_hold}
        </p>
      )}

      <section aria-label="Critical path" className="plan-hero">
        <div className="plan-hero-main">
          <div className="plan-hero-kicker"><Route size={14} aria-hidden /> <h2>Critical path</h2>
            {path.length > 0 && <span className="count-chip tone-violet">{path.length}</span>}
          </div>
          <p className={`plan-path-line${path.length ? "" : " is-empty"}`}>{path.length ? path.join(" → ") : "none"}</p>
          <p className="plan-hero-sub">
            {path.length
              ? "Longest chain of outstanding dependencies, from the first prerequisite to its last dependant."
              : "No outstanding dependency chain."}
            {cycles.size > 0 && <span className="plan-cycle-note"> {cycles.size} tasks sit on a dependency cycle and are excluded.</span>}
          </p>
        </div>
        <dl className="plan-stats">
          <div className="plan-stat tone-slate"><dt>Outstanding</dt><dd>{outstanding}</dd></div>
          <div className="plan-stat tone-blue"><dt>Running</dt><dd>{active}</dd></div>
          <div className="plan-stat tone-emerald"><dt>Integrated</dt><dd>{integrated}</dd></div>
        </dl>
      </section>

      <div className="card plan-graph-card">
        <div className="card-head plan-graph-head">
          <div>
            <div className="card-title">Dependency graph</div>
            <div className="card-sub">Arrows run from a prerequisite to the task that depends on it. Select a task for details.</div>
          </div>
          <div className="plan-filters">
            <div className="plan-seg" role="group" aria-label="Graph scope">
              <button type="button" aria-pressed={scope === "outstanding"} onClick={() => setScope("outstanding")}>Outstanding</button>
              <button type="button" aria-pressed={scope === "all"} onClick={() => setScope("all")}>All tasks</button>
            </div>
            <button type="button" className={`plan-toggle${pathOnly ? " is-on" : ""}`} aria-pressed={pathOnly}
                    onClick={() => setPathOnly((v) => !v)}>
              <Route size={13} aria-hidden /> Critical path only
            </button>
          </div>
        </div>
        {legend.length > 0 && (
          <div className="plan-legend" role="group" aria-label="Filter by state">
            {legend.map(({ ui, v, count, sample }) => {
              const off = hidden.has(ui);
              const label = boardStateLabel(sample);
              return (
                <button key={ui} type="button" className={`plan-legend-item tone-${v.tone}${off ? " is-off" : ""}`} aria-pressed={!off}
                        title={off ? `Show ${label.toLowerCase()} tasks` : `Hide ${label.toLowerCase()} tasks`}
                        onClick={() => toggleState(ui)}>
                  <StateGlyph v={v} /> {label} <span className="num plan-legend-count">{count}</span>
                </button>
              );
            })}
            {heldCount > 0 && (
              <button type="button" className={`plan-legend-item pv-plan-held${hideHeld ? " is-off" : ""}`}
                      aria-pressed={!hideHeld}
                      title={hideHeld ? "Show held for plan approval tasks" : "Hide held for plan approval tasks"}
                      onClick={() => setHideHeld((v) => !v)}>
                <span className="plan-held-dot" aria-hidden /> Held for plan
                <span className="num plan-legend-count">{heldCount}</span>
              </button>
            )}
            <span className="plan-legend-item plan-legend-path" aria-hidden><span className="plan-legend-line" /> critical path</span>
          </div>
        )}
        <div className={`plan-graph-body${selected ? " has-detail" : ""}`}>
          <div className="plan-canvas-wrap">
            {visible.length === 0 ? (
              <Empty title={scope === "outstanding" ? "No outstanding tasks to draw" : "No tasks to draw"}
                     detail={hidden.size || pathOnly ? "Filters hide every task; clear them to see the graph." : "The board below lists every task."} />
            ) : tooMany || !graph ? (
              <Empty title={`${visible.length} tasks are too many to draw legibly`}
                     detail="Narrow the graph with the filters; the board below lists every task." />
            ) : graph.edges.length === 0 ? (
              <>
                <p className="plan-no-deps">No dependencies between these tasks</p>
                <div className="plan-grid" data-node-count={graph.nodes.length}>
                  {graph.nodes.map((n) => renderNode(n, true))}
                </div>
              </>
            ) : (
              <div className="plan-canvas" style={{ width: graph.width, height: graph.height }}>
                <svg className="plan-edges" width={graph.width} height={graph.height} aria-hidden>
                  <defs>
                    <marker id="plan-arrow" viewBox="0 0 10 10" refX="10" refY="5"
                            markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
                      <path className="plan-arrowhead" d="M0 0 L10 5 L0 10 Z" />
                    </marker>
                    <marker id="plan-arrow-critical" viewBox="0 0 10 10" refX="10" refY="5"
                            markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
                      <path className="plan-arrowhead is-critical" d="M0 0 L10 5 L0 10 Z" />
                    </marker>
                  </defs>
                  {graph.edges.map((e) => {
                    const a = nodeById.get(e.from), b = nodeById.get(e.to);
                    if (!a || !b) return null;
                    const dim = selected !== null && e.from !== selected.id && e.to !== selected.id;
                    return <path key={`${e.from}>${e.to}`} d={edgePath(a, b, e.points)}
                                 data-from={e.from} data-to={e.to}
                                 markerEnd={e.critical ? "url(#plan-arrow-critical)" : "url(#plan-arrow)"}
                                 className={`plan-edge${e.critical ? " is-critical" : ""}${dim ? " is-dim" : ""}`} />;
                  })}
                </svg>
                {graph.nodes.map((n) => renderNode(n, false))}
              </div>
            )}
          </div>
          {selected && (
            <TaskDetail task={selected} snapshot={snapshot} events={events} byId={byId} critical={pathSet.has(selected.id)}
                        holds={holds} onSelect={(id) => setSelectedId(id)} onClose={() => setSelectedId(null)} />
          )}
        </div>
      </div>

      <div className="plan-board-head">
        <h3 className="plan-board-title">Board</h3>
        <span className="muted small">Every task by harness state, with the reasons it is not running.</span>
      </div>
      <div className="plan-board">
        {orderedStates(snapshot.tasks).map((state) => {
          const v = stateVisual(state);
          const list = groups.get(state) ?? [];
          return (
            <section key={state} aria-label={state} className={`plan-col tone-${v.tone}`}>
              <header className="plan-col-head">
                <StatusBadge state={state} compact />
                <h2>{boardStateLabel(state)}</h2>
                <span className="count-chip">{list.length}</span>
              </header>
              <ul className="plan-col-list">
                {list.map((task) => {
                  const reasons = whyNotRunning(task, snapshot, events, holds);
                  const heldPlanId = planHeldId(holds, task.id);
                  const releasedPlanId = planReleasedId(holds, task);
                  return (
                    <li key={task.id} className={`plan-card${heldPlanId ? " pv-plan-held" : ""}${selectedId === task.id ? " is-selected" : ""}${pathSet.has(task.id) ? " is-critical" : ""}`}>
                      <button type="button" className="plan-card-select" aria-pressed={selectedId === task.id}
                              onClick={() => select(task.id)}>
                        <strong>{task.id}</strong>
                        {pathSet.has(task.id) && <span className="plan-card-crit" title="On the critical path"><Route size={12} aria-hidden /></span>}
                        <span className="plan-card-pri num" title="Priority">P{task.priority}</span>
                      </button>
                      <div className="plan-card-meta">
                        <span>attempts {task.attempts}</span>
                        <span className="plan-card-branch">
                          <GitBranch size={12} aria-hidden /> {task.branch ? <Mono>{task.branch}</Mono> : <span className="unknown">{UNKNOWN}</span>}
                        </span>
                      </div>
                      <div className="plan-card-deps">
                        {task.depends_on.length
                          ? <>depends on {task.depends_on.map((dep) => `${dep} (${stateOf(byId, dep)})`).join(", ")}</>
                          : <span className="muted">no dependencies</span>}
                      </div>
                      {heldPlanId && (
                        <div className="plan-card-planheld">
                          <span className="state-chip pv-plan-held" title={`Held for plan approval · plan ${heldPlanId}`}>
                            <span className="plan-held-dot" aria-hidden /> {PLAN_HELD_LABEL}
                          </span>
                          <span className="plan-held-plan">plan <Mono>{heldPlanId}</Mono></span>
                        </div>
                      )}
                      {releasedPlanId && (
                        <div className="plan-card-released" aria-label={`released by plan ${releasedPlanId} approval`}>
                          released by plan <Mono>{releasedPlanId}</Mono> approval
                        </div>
                      )}
                      {reasons.length > 0 && (
                        <ul aria-label={`Reasons for ${task.id}`} className="plan-reasons">
                          {reasons.map((reason, index) => (
                            <li key={index}>{reason}</li>
                          ))}
                        </ul>
                      )}
                      {(task.state === "READY" || task.state === "CONTINUE") && (
                        <WaitingNote task={task} tasks={snapshot.tasks} maxWorkers={snapshot.configured?.max_workers ?? null} />
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}
