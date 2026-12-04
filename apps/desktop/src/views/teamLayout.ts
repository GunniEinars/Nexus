// Pure layout of the live team topology (SIGNAL_2.md §6 Team). The task dependency graph lives in Plan; this module
// only places agent instances: principal at the top centre, the advisor (off) to its left, the supervisor/dispatcher
// to its right, and worker instances on a grid below. Edges run principal → worker as rounded orthogonal "circuit"
// paths: down a shared trunk, along a bus, and (for later rows) down a column gap so no edge crosses a card.
import type { RunView, Snapshot } from "../api/types";

export interface PlacedNode {
  id: string;
  kind: "principal" | "advisor" | "supervisor" | "worker";
  /** Worker nodes only: the task the instance works on. */
  taskId?: string;
  /** Avatar centre. */
  x: number;
  y: number;
  /** Avatar radius. */
  r: number;
  /** Worker nodes only: the detail card under the avatar (top-left + size). */
  card?: { x: number; y: number; width: number; height: number };
  row?: number;
}

export interface PlacedEdge {
  id: string;
  source: string;
  target: string;
  /** SVG path in canvas pixels, from the principal's port to the worker's avatar. */
  path: string;
}

export interface Topology {
  width: number;
  height: number;
  cols: number;
  rows: number;
  nodes: PlacedNode[];
  edges: PlacedEdge[];
}

export const GEOMETRY = {
  pad: 24,
  top: 22,
  principalR: 36,
  sideR: 26,
  /** Space under the principal avatar for its name/state label. */
  labelH: 50,
  workerR: 28,
  cardW: 196,
  cardH: 148,
  cardGap: 10,
  colGap: 28,
  rowGutter: 40,
} as const;

const G = GEOMETRY;

export function workerNodeId(taskId: string): string {
  return `worker:${taskId}`;
}

function round(v: number): number {
  return Math.round(Number.isFinite(v) ? v * 10 : 0) / 10;
}

type Pt = [number, number];

/** Rounded orthogonal path through the points; repeated and collinear points are dropped. */
export function roundedPath(points: Pt[], radius = 12): string {
  const pts: Pt[] = [];
  for (const p of points) {
    const last = pts[pts.length - 1];
    if (last && Math.abs(last[0] - p[0]) < 0.5 && Math.abs(last[1] - p[1]) < 0.5) continue;
    pts.push(p);
  }
  const simple: Pt[] = [];
  for (let i = 0; i < pts.length; i += 1) {
    const a = simple[simple.length - 1], b = pts[i], c = pts[i + 1];
    if (a && c) {
      const cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
      if (Math.abs(cross) < 0.01) continue;
    }
    simple.push(b);
  }
  if (simple.length === 0) return "";
  let d = `M${round(simple[0][0])} ${round(simple[0][1])}`;
  for (let i = 1; i < simple.length; i += 1) {
    const b = simple[i], c = simple[i + 1];
    if (!c) { d += ` L${round(b[0])} ${round(b[1])}`; break; }
    const a = simple[i - 1];
    const lenIn = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const lenOut = Math.hypot(c[0] - b[0], c[1] - b[1]);
    const r = Math.min(radius, lenIn / 2, lenOut / 2);
    const p1: Pt = [b[0] - ((b[0] - a[0]) / (lenIn || 1)) * r, b[1] - ((b[1] - a[1]) / (lenIn || 1)) * r];
    const p2: Pt = [b[0] + ((c[0] - b[0]) / (lenOut || 1)) * r, b[1] + ((c[1] - b[1]) / (lenOut || 1)) * r];
    d += ` L${round(p1[0])} ${round(p1[1])} Q${round(b[0])} ${round(b[1])} ${round(p2[0])} ${round(p2[1])}`;
  }
  return d;
}

/**
 * Place the team for a canvas of `width` pixels. Deterministic; `workerTaskIds` keeps its order (the caller sorts:
 * running first). Height adapts to the number of worker rows; with no workers the canvas is a compact header.
 */
export function teamTopology(width: number, workerTaskIds: string[]): Topology {
  const w = Math.max(360, Number.isFinite(width) ? width : 720);
  const cx = w / 2;
  const principalY = G.top + G.principalR;
  const portY = G.top + 2 * G.principalR + G.labelH;
  const side = Math.min(320, Math.max(150, w * 0.3));

  const nodes: PlacedNode[] = [
    { id: "principal", kind: "principal", x: round(cx), y: principalY, r: G.principalR },
    { id: "advisor", kind: "advisor", x: round(cx - side), y: principalY, r: G.sideR },
    { id: "supervisor", kind: "supervisor", x: round(cx + side), y: principalY, r: G.sideR },
  ];
  const edges: PlacedEdge[] = [];
  const n = workerTaskIds.length;
  if (n === 0) return { width: w, height: portY + 8, cols: 0, rows: 0, nodes, edges };

  const slot = G.cardW + G.colGap;
  const cols = Math.max(1, Math.min(n, Math.floor((w - 2 * G.pad + G.colGap) / slot)));
  const rows = Math.ceil(n / cols);
  const rowH = 2 * G.workerR + G.cardGap + G.cardH + G.rowGutter;
  const row0Top = portY + G.rowGutter + 8;
  const gridW = cols * slot - G.colGap;
  const gridLeft = (w - gridW) / 2;
  // Column gaps of the full grid (rows before the last are always full), plus the two outer gutters.
  const gaps: number[] = [gridLeft - G.colGap / 2];
  for (let c = 1; c < cols; c += 1) gaps.push(gridLeft + c * slot - G.colGap / 2);
  gaps.push(gridLeft + gridW + G.colGap / 2);
  const bus0 = portY + (row0Top - portY) / 2;

  workerTaskIds.forEach((taskId, i) => {
    const row = Math.floor(i / cols);
    const col = i % cols;
    const inRow = Math.min(cols, n - row * cols);
    const rowLeft = (w - (inRow * slot - G.colGap)) / 2;
    const x = rowLeft + col * slot + G.cardW / 2;
    const top = row0Top + row * rowH;
    const id = workerNodeId(taskId);
    nodes.push({
      id, kind: "worker", taskId, row, x: round(x), y: round(top + G.workerR), r: G.workerR,
      card: { x: round(x - G.cardW / 2), y: round(top + 2 * G.workerR + G.cardGap), width: G.cardW, height: G.cardH },
    });
    let points: Pt[];
    if (row === 0) {
      points = [[cx, portY], [cx, bus0], [x, bus0], [x, top - 3]];
    } else {
      // Nearest full-grid gap to the node, preferring the side towards the centre on a tie.
      let gap = gaps[0];
      for (const g of gaps) {
        const better = Math.abs(g - x) < Math.abs(gap - x) - 0.5
          || (Math.abs(Math.abs(g - x) - Math.abs(gap - x)) <= 0.5 && Math.abs(g - cx) < Math.abs(gap - cx));
        if (better) gap = g;
      }
      const bus = top - G.rowGutter / 2;
      points = [[cx, portY], [cx, bus0], [gap, bus0], [gap, bus], [x, bus], [x, top - 3]];
    }
    edges.push({ id: `edge:${taskId}`, source: "principal", target: id, path: roundedPath(points) });
  });

  const height = row0Top + rows * rowH - G.rowGutter + G.pad;
  return { width: w, height: round(height), cols, rows, nodes, edges };
}

function compareIds(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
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
