import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { PlanView, boardStateLabel } from "./PlanView";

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

const events: DccEvent[] = [];

describe("PlanView dependency graph (D7)", () => {
  it("draws one visible arrowed path per dependency and defines the arrow markers", () => {
    const tasks = [task("A"), task("B", "READY", ["A"]), task("C", "READY", ["B"]), task("D", "READY", ["A"])];
    const { container } = render(<PlanView snapshot={snapshot(tasks)} events={events} />);

    const edges = Array.from(container.querySelectorAll("path.plan-edge"));
    expect(edges.map((e) => `${e.getAttribute("data-from")}>${e.getAttribute("data-to")}`).sort())
      .toEqual(["A>B", "A>D", "B>C"]);

    for (const edge of edges) {
      expect(edge.getAttribute("d")).toMatch(/^M/);
      expect(edge.getAttribute("marker-end")).toMatch(/^url\(#plan-arrow/);
    }
    expect(container.querySelector("marker#plan-arrow")).toBeTruthy();
    expect(container.querySelector("marker#plan-arrow-critical")).toBeTruthy();

    const critical = edges.find((e) => e.getAttribute("data-from") === "A" && e.getAttribute("data-to") === "B");
    expect(critical?.getAttribute("marker-end")).toBe("url(#plan-arrow-critical)");
    expect(edges.find((e) => e.getAttribute("data-from") === "A" && e.getAttribute("data-to") === "D")
      ?.getAttribute("marker-end")).toBe("url(#plan-arrow)");
  });

  it("lays nodes out by dependency depth, left to right (A → B → C)", () => {
    const tasks = [task("A"), task("B", "READY", ["A"]), task("C", "READY", ["B"]), task("D", "READY", ["A"])];
    const { container } = render(<PlanView snapshot={snapshot(tasks)} events={events} />);

    const attr = (id: string, name: string) => {
      const node = container.querySelector(`[data-task-id="${id}"]`);
      expect(node).toBeTruthy();
      return Number(node?.getAttribute(name));
    };

    expect(attr("B", "data-rank")).toBeGreaterThan(attr("A", "data-rank"));
    expect(attr("C", "data-rank")).toBeGreaterThan(attr("B", "data-rank"));
    expect(attr("D", "data-rank")).toBeGreaterThan(attr("A", "data-rank"));
    expect(attr("B", "data-x")).toBeGreaterThan(attr("A", "data-x"));
    expect(attr("C", "data-x")).toBeGreaterThan(attr("B", "data-x"));
  });

  it("uses the board label for every graph node, including WORKER_DONE → Worker done", () => {
    const states = [
      "RUNNING", "READY", "CONTINUE", "RETRY_WAIT", "WORKER_DONE", "AWAITING_REVIEW",
      "ACCEPTED", "DISPATCH_FAILED", "PARKED", "HOLD", "MERGED", "CANCELLED",
    ];
    const tasks = states.map((state, i) => task(`S${i}`, state));
    const { container } = render(<PlanView snapshot={snapshot(tasks)} events={events} />);
    fireEvent.click(screen.getByRole("button", { name: "All tasks" }));

    for (const [i, state] of states.entries()) {
      const columnLabel = screen.getByLabelText(state).querySelector("h2")?.textContent;
      const node = container.querySelector(`[data-task-id="S${i}"]`);
      expect(columnLabel).toBe(boardStateLabel(state));
      expect(node?.getAttribute("data-state-label")).toBe(columnLabel);
    }

    const done = container.querySelector('[data-task-id="S4"]');
    expect(done?.getAttribute("data-state-label")).toBe("Worker done");
    expect(done?.textContent).not.toContain("Submitted");
  });

  it("draws a compact grid with a note when the shown tasks have no dependencies", () => {
    const tasks = [task("A"), task("B")];
    const { container } = render(<PlanView snapshot={snapshot(tasks)} events={events} />);

    expect(container.querySelector(".plan-grid")).toBeTruthy();
    expect(container.querySelectorAll(".plan-grid [data-task-id]")).toHaveLength(2);
    expect(screen.getByText("No dependencies between these tasks")).toBeTruthy();
    expect(container.querySelector(".plan-edges")).toBeNull();
    expect(container.querySelector(".plan-edge")).toBeNull();
  });
});
