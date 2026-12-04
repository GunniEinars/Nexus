// Pure team-graph layout (R5 T2). Dagre owns positions; this module owns only the semantic graph:
// one principal, one advisor (shown off/not authorized, no edges) and one node per snapshot task.
// Missing dependency targets are simply absent: the caller renders "depends on X (missing)" on the node.
import dagre from "@dagrejs/dagre";
import type { RunView, Snapshot } from "../api/types";

export interface TeamNode {
  id: string;
  kind: "principal" | "advisor" | "task";
  taskId?: string;
  state?: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface TeamEdge {
  id: string;
  source: string;
  target: string;
  kind: "delegation" | "dependency";
}

/** Fixed node boxes so dagre can guarantee non-overlap and the view can size its cards identically. */
const SIZE = {
  principal: { width: 184, height: 64 },
  advisor: { width: 200, height: 64 },
  task: { width: 248, height: 118 },
} as const;

const PRINCIPAL_ID = "principal";
const ADVISOR_ID = "advisor";

/** A task node id cannot collide with the principal/advisor ids. */
function taskNodeId(taskId: string): string {
  return `task:${taskId}`;
}

function compareIds(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

function round(value: number): number {
  return Math.round(Number.isFinite(value) ? value : 0);
}

/**
 * Layout the real team from the snapshot. Deterministic for the same input: tasks are sorted by id and
 * dagre is fed nodes/edges in a fixed order. Dagre makes cycles acyclic internally, so cycles terminate.
 * Returns positions as top-left coordinates (React Flow's default node origin).
 */
export function teamGraph(snapshot: Snapshot): { nodes: TeamNode[]; edges: TeamEdge[] } {
  const tasks = [...snapshot.tasks].sort((a, b) => compareIds(a.id, b.id));
  const taskIds = new Set(tasks.map((task) => task.id));

  const nodes: TeamNode[] = [
    { id: PRINCIPAL_ID, kind: "principal", label: "Principal", x: 0, y: 0, ...SIZE.principal },
    { id: ADVISOR_ID, kind: "advisor", label: "Advisor", x: 0, y: 0, ...SIZE.advisor },
    ...tasks.map((task) => ({
      id: taskNodeId(task.id),
      kind: "task" as const,
      taskId: task.id,
      state: task.state,
      label: task.id,
      x: 0,
      y: 0,
      ...SIZE.task,
    })),
  ];

  const edges: TeamEdge[] = [];
  for (const task of tasks) {
    edges.push({ id: `delegation:${task.id}`, source: PRINCIPAL_ID, target: taskNodeId(task.id), kind: "delegation" });
  }
  for (const task of tasks) {
    const seen = new Set<string>();
    for (const dep of task.depends_on) {
      // Missing dependencies have no node, so they cannot have an edge. Duplicate entries are one relation.
      if (!taskIds.has(dep) || seen.has(dep)) continue;
      seen.add(dep);
      edges.push({
        id: `dependency:${dep}:${task.id}`,
        source: taskNodeId(dep),
        target: taskNodeId(task.id),
        kind: "dependency",
      });
    }
  }

  const graph = new dagre.graphlib.Graph();
  graph.setGraph({ rankdir: "TB", nodesep: 36, ranksep: 64, marginx: 0, marginy: 0 });
  graph.setDefaultEdgeLabel(() => ({}));
  for (const node of nodes) graph.setNode(node.id, { width: node.width, height: node.height });
  for (const edge of edges) graph.setEdge(edge.source, edge.target);
  dagre.layout(graph);

  const placed = nodes.map((node) => {
    const point = graph.node(node.id) as { x?: number; y?: number } | undefined;
    const cx = typeof point?.x === "number" ? point.x : 0;
    const cy = typeof point?.y === "number" ? point.y : 0;
    return { ...node, x: round(cx - node.width / 2), y: round(cy - node.height / 2) };
  });

  return { nodes: placed, edges };
}

function attemptOf(run: RunView): number {
  return typeof run.attempt === "number" && Number.isFinite(run.attempt) ? run.attempt : Number.NEGATIVE_INFINITY;
}

function startedOf(run: RunView): number {
  if (!run.started_utc) return Number.NEGATIVE_INFINITY;
  const parsed = Date.parse(run.started_utc);
  return Number.isNaN(parsed) ? Number.NEGATIVE_INFINITY : parsed;
}

/** Positive when `a` is the newer/better run: highest attempt first, then latest started_utc. */
function compareRuns(a: RunView, b: RunView): number {
  const attempt = attemptOf(a) - attemptOf(b);
  if (attempt !== 0) return attempt;
  const started = startedOf(a) - startedOf(b);
  if (started !== 0) return started;
  return compareIds(a.run_id, b.run_id);
}

/** The run shown for a task: highest attempt, ties by latest started_utc; null when no run is recorded. */
export function latestRun(snapshot: Snapshot, taskId: string): RunView | null {
  let best: RunView | null = null;
  for (const run of snapshot.runs) {
    if (run.task_id !== taskId) continue;
    if (best === null || compareRuns(run, best) > 0) best = run;
  }
  return best;
}
