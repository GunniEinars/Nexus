import { describe, expect, it } from "vitest";
import type { RunView, Snapshot, TaskView } from "../api/types";
import { latestRun, teamGraph } from "./teamLayout";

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

describe("teamGraph", () => {
  it("contains exactly one principal, one advisor and one node per task", () => {
    const { nodes } = teamGraph(snapshot([task("B", "RUNNING"), task("A")]));
    expect(nodes.filter((n) => n.kind === "principal")).toHaveLength(1);
    expect(nodes.filter((n) => n.kind === "advisor")).toHaveLength(1);
    expect(nodes.filter((n) => n.kind === "task").map((n) => n.taskId)).toEqual(["A", "B"]);

    const principal = nodes.find((n) => n.kind === "principal");
    const advisor = nodes.find((n) => n.kind === "advisor");
    const first = nodes.find((n) => n.taskId === "A");
    expect(principal?.label).toBe("Principal");
    expect(advisor?.label).toBe("Advisor");
    expect(first?.state).toBe("READY");
    expect(first?.label).toBe("A");
    expect(nodes.every((n) => Number.isFinite(n.x) && Number.isFinite(n.y))).toBe(true);
    expect(nodes.every((n) => n.width > 0 && n.height > 0)).toBe(true);
  });

  it("draws delegation from the principal and dependency from prerequisite to dependant", () => {
    const { nodes, edges } = teamGraph(snapshot([task("A"), task("B", "READY", ["A"])]));
    const principal = nodes.find((n) => n.kind === "principal")!;
    const advisor = nodes.find((n) => n.kind === "advisor")!;
    const a = nodes.find((n) => n.taskId === "A")!;
    const b = nodes.find((n) => n.taskId === "B")!;

    const delegation = edges.filter((e) => e.kind === "delegation");
    expect(delegation).toHaveLength(2);
    expect(delegation.map((e) => [e.source, e.target]).sort()).toEqual(
      [[principal.id, a.id], [principal.id, b.id]].sort(),
    );

    const dependency = edges.filter((e) => e.kind === "dependency");
    expect(dependency).toHaveLength(1);
    expect(dependency[0].source).toBe(a.id);
    expect(dependency[0].target).toBe(b.id);
    expect(edges.some((e) => e.source === advisor.id || e.target === advisor.id)).toBe(false);
  });

  it("draws no edge for a missing dependency", () => {
    const { nodes, edges } = teamGraph(snapshot([task("A", "READY", ["MISSING"])]));
    const a = nodes.find((n) => n.taskId === "A")!;
    const dependency = edges.filter((e) => e.kind === "dependency");
    expect(dependency).toHaveLength(0);
    expect(edges.some((e) => e.target === a.id && e.kind === "dependency")).toBe(false);
  });

  it("produces non-overlapping rectangles", () => {
    const tasks = [
      task("A"),
      task("B", "READY", ["A"]),
      task("C", "READY", ["A"]),
      task("D", "READY", ["B", "C"]),
    ];
    const { nodes } = teamGraph(snapshot(tasks));
    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        expect(overlaps(nodes[i], nodes[j]), `${nodes[i].id} overlaps ${nodes[j].id}`).toBe(false);
      }
    }
  });

  it("is deterministic for the same input", () => {
    const tasks = [task("C", "READY", ["B"]), task("A"), task("B", "READY", ["A"])];
    expect(teamGraph(snapshot(tasks))).toEqual(teamGraph(snapshot(tasks)));
  });

  it("terminates on a dependency cycle and still draws both dependency directions", () => {
    const tasks = [task("A", "READY", ["B"]), task("B", "READY", ["A"])];
    const started = Date.now();
    const { nodes, edges } = teamGraph(snapshot(tasks));
    expect(Date.now() - started).toBeLessThan(2000);
    const dependency = edges.filter((e) => e.kind === "dependency");
    expect(dependency).toHaveLength(2);
    const a = nodes.find((n) => n.taskId === "A")!;
    const b = nodes.find((n) => n.taskId === "B")!;
    expect(dependency.map((e) => [e.source, e.target]).sort()).toEqual(
      [[a.id, b.id], [b.id, a.id]].sort(),
    );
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
