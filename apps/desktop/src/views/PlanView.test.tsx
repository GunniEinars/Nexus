import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { PlanView, criticalPath, cycleMembers, graphTasks, planGraph, whyNotRunning } from "./PlanView";

afterEach(cleanup);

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

function supervisor(over: Partial<Snapshot["supervisor"]> = {}): Snapshot["supervisor"] {
  return {
    running: true,
    pid: 42,
    last_tick: "t",
    paused: false,
    stop_requested: false,
    runtime: "rt",
    ...over,
  };
}

function snapshot(tasks: TaskView[], over: Partial<Snapshot> = {}): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "t",
    supervisor: supervisor(),
    tasks,
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: 0,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: null,
      architect_model: null,
      max_workers: 1,
      auto_architect: false,
      source: "test",
    },
    ...over,
  };
}

function event(seq: number, kind: string, taskId: string | null, payload: Record<string, unknown> = {}): DccEvent {
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: "t",
    recorded_at_utc: "t",
    project_id: "p1",
    mission_id: null,
    task_id: taskId,
    attempt: null,
    run_id: null,
    source: "supervisor",
    actor_role: "supervisor",
    actor_id: null,
    provider: null,
    model: null,
    session_id: null,
    provenance: "supervisor_measured",
    visibility: "project_local",
    payload,
    raw_ref: null,
    has_content: false,
  };
}

describe("criticalPath", () => {
  it("returns a linear chain from prerequisite to last dependant", () => {
    const tasks = [task("C", "READY", ["B"]), task("A"), task("B", "READY", ["A"])];
    expect(criticalPath(tasks)).toEqual(["A", "B", "C"]);
  });

  it("picks the longest diamond branch and breaks equal lengths lexicographically", () => {
    const tasks = [
      task("A"),
      task("B", "READY", ["A"]),
      task("C", "READY", ["A"]),
      task("D", "READY", ["B", "C"]),
    ];
    expect(criticalPath(tasks)).toEqual(["A", "B", "D"]);
  });

  it("ignores MERGED tasks, satisfied merged dependencies and missing dependencies", () => {
    const tasks = [
      task("A", "MERGED"),
      task("B", "READY", ["A", "X"]), // A is satisfied, X is missing: not edges
      task("C", "READY", ["B"]),
      task("D", "READY", ["A"]),
    ];
    expect(criticalPath(tasks)).toEqual(["B", "C"]);
  });

  it("terminates on a two-node cycle and a self-loop and excludes them", () => {
    const tasks = [
      task("A", "READY", ["B"]),
      task("B", "READY", ["A"]),
      task("S", "READY", ["S"]),
      task("C", "READY", ["B"]),
      task("D", "READY", ["C"]),
    ];
    expect(criticalPath(tasks)).toEqual(["C", "D"]);
    expect(cycleMembers(tasks)).toEqual(new Set(["A", "B", "S"]));
  });

  it("handles a 1000-task chain quickly", () => {
    const tasks: TaskView[] = [];
    for (let i = 0; i < 1000; i += 1) {
      tasks.push(task(`T${i}`, "READY", i === 0 ? [] : [`T${i - 1}`]));
    }
    const started = Date.now();
    const path = criticalPath(tasks);
    expect(path).toHaveLength(1000);
    expect(path[0]).toBe("T0");
    expect(path[999]).toBe("T999");
    expect(Date.now() - started).toBeLessThan(2000);
  });

  it("returns [] for empty input", () => {
    expect(criticalPath([])).toEqual([]);
  });

  it("drops a cancelled task from the path while keeping its outstanding neighbours", () => {
    const tasks = [task("A"), task("B", "CANCELLED", ["A"]), task("C", "READY", ["B"])];
    expect(criticalPath(tasks)).toEqual(["A"]);
    expect(criticalPath(tasks)).not.toContain("B");
  });

  it("drops a parked task from the path while keeping its outstanding neighbours", () => {
    const tasks = [task("A"), task("B", "PARKED", ["A"]), task("C", "READY", ["B"])];
    expect(criticalPath(tasks)).toEqual(["A"]);
    expect(criticalPath(tasks)).not.toContain("B");
  });

  it("returns [] when the only non-merged tasks are cancelled or parked", () => {
    expect(criticalPath([task("A", "CANCELLED"), task("B", "PARKED")])).toEqual([]);
  });
});

describe("cycleMembers", () => {
  it("returns cycle members but not an acyclic tail", () => {
    const tasks = [
      task("A", "READY", ["B"]),
      task("B", "READY", ["A"]),
      task("C", "READY", ["B"]),
      task("D", "READY", ["C"]),
      task("E", "READY", ["E"]),
    ];
    expect(cycleMembers(tasks)).toEqual(new Set(["A", "B", "E"]));
  });
});

describe("whyNotRunning", () => {
  it("reports an unmet dependency with its state", () => {
    const ready = task("A", "READY", ["R"]);
    const snap = snapshot([ready, task("R", "RUNNING")]);
    expect(whyNotRunning(ready, snap, [])).toEqual(["depends on R (RUNNING)"]);
  });

  it("reports a missing dependency and skips a merged one", () => {
    const ready = task("A", "READY", ["X", "M"]);
    const snap = snapshot([ready, task("M", "MERGED")]);
    expect(whyNotRunning(ready, snap, [])).toEqual(["depends on X (missing)"]);
  });

  it("uses the latest legacy.scope_wait event", () => {
    const ready = task("A", "READY");
    const snap = snapshot([ready]);
    const events = [
      event(1, "legacy.scope_wait", "A", { blocked_by: "T1" }),
      event(3, "legacy.scope_wait", "A", { blocked_by: "T2,T3" }),
      event(2, "legacy.scope_wait", "A", { blocked_by: "OTHER" }),
    ];
    expect(whyNotRunning(ready, snap, events)).toEqual(["waiting for write scope held by T2,T3"]);
  });

  it("suppresses a scope wait when a later dispatch or transition exists", () => {
    const ready = task("A", "READY");
    const snap = snapshot([ready]);
    expect(whyNotRunning(ready, snap, [
      event(5, "legacy.scope_wait", "A", { blocked_by: "T1" }),
      event(6, "task.dispatched", "A"),
    ])).toEqual([]);
    expect(whyNotRunning(ready, snap, [
      event(5, "legacy.scope_wait", "A", { blocked_by: "T1" }),
      event(7, "task.transition", "A", { from: "READY", to: "RUNNING" }),
    ])).toEqual([]);
    expect(whyNotRunning(ready, snap, [
      event(5, "legacy.scope_wait", "A", { blocked_by: "T1" }),
      event(4, "task.transition", "A", { from: "NEW", to: "READY" }),
    ])).toEqual(["waiting for write scope held by T1"]);
  });

  it("reports a pause and a stopped supervisor only for not-started tasks", () => {
    const ready = task("A", "READY");
    expect(whyNotRunning(ready, snapshot([ready], { supervisor: supervisor({ paused: true }) }), []))
      .toEqual(["dispatch paused"]);
    expect(whyNotRunning(ready, snapshot([ready], { supervisor: supervisor({ running: false }) }), []))
      .toEqual(["supervisor not running"]);
    const parked = task("P", "PARKED");
    expect(whyNotRunning(parked, snapshot([parked], { supervisor: supervisor({ paused: true, running: false }) }), []))
      .toEqual(["state PARKED"]);
  });

  it("reports the auth hold for non-merged tasks", () => {
    const ready = task("A", "READY");
    expect(whyNotRunning(ready, snapshot([ready], { auth_hold: "route mismatch" }), []))
      .toEqual(["auth hold (principal activations halted)"]);
  });

  it("returns [] for RUNNING and the review reason for WORKER_DONE", () => {
    const running = task("A", "RUNNING", ["X"]);
    expect(whyNotRunning(running, snapshot([running]), [])).toEqual([]);
    const done = task("W", "WORKER_DONE");
    expect(whyNotRunning(done, snapshot([done]), [])).toEqual(["awaiting principal review"]);
  });

  it("reports a dependency cycle", () => {
    const a = task("A", "READY", ["B"]);
    const b = task("B", "READY", ["A"]);
    expect(whyNotRunning(a, snapshot([a, b]), [])).toEqual(["depends on B (READY)", "dependency cycle"]);
  });
});

describe("PlanView", () => {
  it("renders state groups in the required order with reasons and the critical path", () => {
    const tasks = [
      task("R", "RUNNING"),
      task("A", "READY", ["R", "X"]),
      task("W", "WORKER_DONE"),
      task("P", "PARKED"),
      task("Z", "ZED"),
      task("AL", "ALPHA"),
      task("M", "MERGED"),
    ];
    const { container } = render(<PlanView snapshot={snapshot(tasks)} events={[]} />);

    const labels = Array.from(container.querySelectorAll("section"))
      .map((section) => section.getAttribute("aria-label"));
    expect(labels).toEqual([
      "Critical path",
      "RUNNING",
      "READY",
      "WORKER_DONE",
      "PARKED",
      "ALPHA",
      "ZED",
      "MERGED",
    ]);

    expect(screen.getByText("R → A")).toBeTruthy();
    const reasons = screen.getByLabelText("Reasons for A");
    expect(within(reasons).getByText("depends on R (RUNNING)")).toBeTruthy();
    expect(within(reasons).getByText("depends on X (missing)")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the auth hold alert only when set", () => {
    const ready = task("A", "READY");
    const { rerender } = render(<PlanView snapshot={snapshot([ready])} events={[]} />);
    expect(screen.queryByRole("alert")).toBeNull();

    rerender(<PlanView snapshot={snapshot([ready], { auth_hold: "route mismatch <x>" })} events={[]} />);
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("route mismatch <x>");
  });

  it("renders HTML-like task text literally", () => {
    const ready = task("T1", "READY", [], { branch: "<b>bold</b>" });
    const { container } = render(<PlanView snapshot={snapshot([ready])} events={[]} />);
    expect(screen.getByText("<b>bold</b>")).toBeTruthy();
    expect(container.querySelector("b")).toBeNull();
  });

  it("still lists cancelled and parked tasks in their state groups", () => {
    const cancelled = task("C1", "CANCELLED");
    const parked = task("P1", "PARKED");
    render(<PlanView snapshot={snapshot([cancelled, parked])} events={[]} />);

    const cancelledSection = screen.getByLabelText("CANCELLED");
    const parkedSection = screen.getByLabelText("PARKED");
    expect(within(cancelledSection).getByText("C1")).toBeTruthy();
    expect(within(parkedSection).getByText("P1")).toBeTruthy();
    expect(screen.getByText("none")).toBeTruthy(); // empty critical path
  });
});

describe("PlanView Signal 2 graph", () => {
  it("lays out prerequisite → dependant edges and marks the critical path", () => {
    const tasks = [task("A"), task("B", "READY", ["A"]), task("C", "READY", ["A"]), task("D", "READY", ["B"])];
    const g = planGraph(tasks, criticalPath(tasks), new Set());
    expect(g.edges.map((e) => `${e.from}>${e.to}:${e.critical}`).sort()).toEqual(["A>B:true", "A>C:false", "B>D:true"]);
    expect(g.nodes.filter((n) => n.critical).map((n) => n.id).sort()).toEqual(["A", "B", "D"]);
    const a = g.nodes.find((n) => n.id === "A") as (typeof g.nodes)[number];
    const b = g.nodes.find((n) => n.id === "B") as (typeof g.nodes)[number];
    expect(b.x).toBeGreaterThan(a.x);
  });

  it("hides merged and cancelled tasks in the outstanding scope but keeps parked ones", () => {
    const tasks = [task("A", "MERGED"), task("B", "CANCELLED"), task("C", "PARKED"), task("D")];
    expect(graphTasks(tasks, "outstanding").map((t) => t.id)).toEqual(["C", "D"]);
    expect(graphTasks(tasks, "all")).toHaveLength(4);
  });

  it("opens a detail panel with the task facts when a graph node is selected", () => {
    const tasks = [
      task("A", "RUNNING"),
      task("B", "READY", ["A"], { branch: "feat/b", priority: 7, attempts: 2, write_scope: ["src/b/"], model: "m-1" }),
    ];
    render(<PlanView snapshot={snapshot(tasks)} events={[]} />);
    fireEvent.click(screen.getByRole("button", { name: /^Task B, Waiting, on the critical path/ }));
    const panel = screen.getByLabelText("Task B details");
    expect(within(panel).getByText("feat/b")).toBeTruthy();
    expect(within(panel).getByText("7")).toBeTruthy();
    expect(within(panel).getByText("2")).toBeTruthy();
    expect(within(panel).getByText("src/b/")).toBeTruthy();
    expect(within(panel).getByText("m-1")).toBeTruthy();
    expect(within(panel).getByText("depends on A (RUNNING)")).toBeTruthy();
    fireEvent.click(within(panel).getByRole("button", { name: /^A/ }));
    expect(screen.getByLabelText("Task A details")).toBeTruthy();
  });

  it("filters the graph by state from the legend without touching the board", () => {
    const tasks = [task("A", "RUNNING"), task("B", "READY")];
    render(<PlanView snapshot={snapshot(tasks)} events={[]} />);
    expect(screen.getByRole("button", { name: /^Task B,/ })).toBeTruthy();
    fireEvent.click(within(screen.getByRole("group", { name: "Filter by state" })).getByRole("button", { name: /Waiting/ }));
    expect(screen.queryByRole("button", { name: /^Task B,/ })).toBeNull();
    expect(within(screen.getByLabelText("READY")).getByText("B")).toBeTruthy();
  });
});
