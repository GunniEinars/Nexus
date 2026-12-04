import { describe, expect, it } from "vitest";
import type { RunView, Snapshot, TaskView } from "../api/types";
import { GEOMETRY, latestRun, roundedPath, teamTopology, type Topology } from "./teamLayout";

function task(id: string, state = "READY", dependsOn: string[] = [], over: Partial<TaskView> = {}): TaskView {
  return {
    id,
    state,
    attempts: 0,
    branch: null,
    base: null,
    worktree: null,
    depends_on: dependsOn,
    priority: 50,
    model: null,
    session_id: null,
    started: null,
    write_scope: null,
    ...over,
  };
}

function run(
  runId: string,
  taskId: string | null,
  attempt: number | null,
  startedUtc: string | null,
  over: Partial<RunView> = {},
): RunView {
  return {
    run_id: runId,
    task_id: taskId,
    attempt,
    role: "worker",
    provider: "test",
    model: "test/model",
    session_id: null,
    started_utc: startedUtc,
    ended_utc: null,
    exit_code: null,
    last_seq: 0,
    ...over,
  };
}

function snapshot(tasks: TaskView[], runs: RunView[] = []): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "2026-12-04T00:00:00Z",
    supervisor: {
      running: true,
      pid: 1,
      last_tick: "2026-12-04T00:00:00Z",
      paused: false,
      stop_requested: false,
      runtime: "test",
    },
    tasks,
    tasks_source: "test",
    runs,
    head_seq: 0,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: null,
      architect_model: null,
      max_workers: null,
      auto_architect: false,
      source: "test",
    },
  };
}

function overlaps(a: { x: number; y: number; width: number; height: number },
                  b: { x: number; y: number; width: number; height: number }): boolean {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

type Box = { x: number; y: number; width: number; height: number };

/** The boxes a node occupies on the canvas: avatar square (+ card for workers, + label for the top row). */
function boxes(topo: Topology): { id: string; box: Box }[] {
  const out: { id: string; box: Box }[] = [];
  for (const n of topo.nodes) {
    if (n.kind === "worker" && n.card) {
      out.push({ id: n.id, box: { x: n.card.x, y: n.y - n.r, width: n.card.width, height: n.card.y + n.card.height - (n.y - n.r) } });
    } else {
      out.push({ id: n.id, box: { x: n.x - 88, y: n.y - n.r, width: 176, height: 2 * n.r + GEOMETRY.labelH } });
    }
  }
  return out;
}

/** Endpoints of each drawn segment (control points of the rounded corners skipped). */
function pathPoints(d: string): [number, number][] {
  const pts: [number, number][] = [];
  const re = /([MLQ])([^MLQ]*)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(d))) {
    const nums = m[2].trim().split(/[\s,]+/).map(Number);
    if (m[1] === "Q") pts.push([nums[2], nums[3]]);
    else pts.push([nums[0], nums[1]]);
  }
  return pts;
}

const ids = (n: number) => Array.from({ length: n }, (_, i) => `T${i + 1}`);

describe("teamTopology", () => {
  it("places the principal, the advisor, the supervisor and one worker per instance, in order", () => {
    const topo = teamTopology(900, ["B", "A"]);
    expect(topo.nodes.filter((n) => n.kind === "principal")).toHaveLength(1);
    expect(topo.nodes.filter((n) => n.kind === "advisor")).toHaveLength(1);
    expect(topo.nodes.filter((n) => n.kind === "supervisor")).toHaveLength(1);
    expect(topo.nodes.filter((n) => n.kind === "worker").map((n) => n.taskId)).toEqual(["B", "A"]);
    expect(topo.nodes.every((n) => Number.isFinite(n.x) && Number.isFinite(n.y))).toBe(true);
  });

  it("is a compact header without workers and grows with the number of worker rows", () => {
    const none = teamTopology(900, []);
    expect(none.rows).toBe(0);
    expect(none.edges).toHaveLength(0);
    const one = teamTopology(900, ids(1));
    const many = teamTopology(900, ids(9));
    expect(none.height).toBeLessThan(one.height);
    expect(many.rows).toBeGreaterThan(1);
    expect(many.height).toBeGreaterThan(one.height);
    expect(teamTopology(1600, ids(9)).cols).toBeGreaterThan(teamTopology(700, ids(9)).cols);
  });

  it("draws exactly one principal → worker edge per worker, from the principal's port to the worker's avatar", () => {
    const topo = teamTopology(800, ids(7));
    const principal = topo.nodes.find((n) => n.kind === "principal")!;
    expect(topo.edges).toHaveLength(7);
    for (const edge of topo.edges) {
      const worker = topo.nodes.find((n) => n.id === edge.target)!;
      expect(edge.source).toBe("principal");
      const pts = pathPoints(edge.path);
      expect(pts[0][0]).toBeCloseTo(principal.x, 0);
      expect(pts[0][1]).toBeGreaterThan(principal.y + principal.r);
      expect(pts[pts.length - 1][0]).toBeCloseTo(worker.x, 0);
      expect(pts[pts.length - 1][1]).toBeLessThan(worker.y - worker.r + 0.01);
    }
    expect(topo.edges.some((e) => e.source === "advisor" || e.target === "advisor")).toBe(false);
  });

  it("never overlaps nodes, at narrow and wide canvases and any worker count", () => {
    for (const width of [600, 760, 1100, 1500]) {
      for (const n of [0, 1, 3, 5, 8, 13]) {
        const b = boxes(teamTopology(width, ids(n)));
        for (let i = 0; i < b.length; i += 1) {
          for (let j = i + 1; j < b.length; j += 1) {
            expect(overlaps(b[i].box, b[j].box), `${width}/${n}: ${b[i].id} overlaps ${b[j].id}`).toBe(false);
          }
        }
      }
    }
  });

  it("routes edges to later rows through column gaps, never across a worker card", () => {
    for (const width of [640, 900, 1300]) {
      const topo = teamTopology(width, ids(11));
      const cards = topo.nodes.filter((n) => n.card).map((n) => ({ id: n.id, box: { ...n.card!, y: n.y - n.r, height: n.card!.y + n.card!.height - (n.y - n.r) } }));
      for (const edge of topo.edges) {
        const pts = pathPoints(edge.path);
        for (let i = 1; i < pts.length; i += 1) {
          const [a, b] = [pts[i - 1], pts[i]];
          for (const c of cards) {
            if (c.id === edge.target) continue;
            // A thin box around the segment must not enter another worker's area.
            const seg = { x: Math.min(a[0], b[0]) - 0.5, y: Math.min(a[1], b[1]) - 0.5,
                          width: Math.abs(a[0] - b[0]) + 1, height: Math.abs(a[1] - b[1]) + 1 };
            expect(overlaps(seg, c.box), `${width}: ${edge.id} crosses ${c.id}`).toBe(false);
          }
        }
      }
    }
  });

  it("is deterministic for the same input", () => {
    expect(teamTopology(1024, ids(6))).toEqual(teamTopology(1024, ids(6)));
  });
});

describe("roundedPath", () => {
  it("drops repeated and collinear points and rounds corners", () => {
    expect(roundedPath([[0, 0], [0, 10], [0, 10], [0, 20]])).toBe("M0 0 L0 20");
    expect(roundedPath([[0, 0], [0, 40], [40, 40]], 10)).toBe("M0 0 L0 30 Q0 40 10 40 L40 40");
    expect(roundedPath([])).toBe("");
  });
});

describe("latestRun", () => {
  it("picks the highest attempt, ties by the latest started_utc", () => {
    const runs = [
      run("r1", "T1", 1, "2026-01-01T00:00:00Z"),
      run("r2", "T1", 2, "2025-01-01T00:00:00Z"),
      run("r3", "T1", 1, "2026-02-01T00:00:00Z"),
      run("r4", "T2", 9, "2026-03-01T00:00:00Z"),
    ];
    const snap = snapshot([task("T1"), task("T2")], runs);
    expect(latestRun(snap, "T1")?.run_id).toBe("r2");
    expect(latestRun(snap, "T2")?.run_id).toBe("r4");
  });

  it("breaks an attempt tie with the latest started_utc", () => {
    const runs = [
      run("early", "T1", 2, "2026-01-01T00:00:00Z"),
      run("late", "T1", 2, "2026-02-01T00:00:00Z"),
    ];
    expect(latestRun(snapshot([task("T1")], runs), "T1")?.run_id).toBe("late");
  });

  it("returns null when the task has no run or does not exist", () => {
    const snap = snapshot([task("T1")], [run("r1", "T2", 1, "2026-01-01T00:00:00Z")]);
    expect(latestRun(snap, "T1")).toBeNull();
    expect(latestRun(snap, "MISSING")).toBeNull();
  });
});
