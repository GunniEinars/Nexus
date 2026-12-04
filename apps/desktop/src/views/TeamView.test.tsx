import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RunView, Snapshot, TaskView } from "../api/types";
import { TeamView } from "./TeamView";

// jsdom does not implement the layout APIs xyflow needs. Stub them only in this test file.
class ResizeObserverStub {
  constructor(_callback: ResizeObserverCallback) {}
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}

class DOMMatrixReadOnlyStub {
  m22 = 1;
  constructor(_transform?: string) {}
}

Object.defineProperty(globalThis, "ResizeObserver", {
  value: ResizeObserverStub as unknown as typeof ResizeObserver,
  writable: true,
});
Object.defineProperty(window, "DOMMatrixReadOnly", {
  value: DOMMatrixReadOnlyStub as unknown as typeof DOMMatrixReadOnly,
  writable: true,
});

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

function run(runId: string, taskId: string, attempt: number, startedUtc: string): RunView {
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
  };
}

function snapshot(tasks: TaskView[], runs: RunView[] = [], workerModel: string | null = "configured/worker"): Snapshot {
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
      worker_model: workerModel,
      architect_model: null,
      max_workers: null,
      auto_architect: false,
      source: "test",
    },
  };
}

const tasks = [
  task("T1", "RUNNING", [], { attempts: 2, model: "deepseek/deepseek-flash" }),
  task("T2", "READY", ["T1", "MISSING"]),
  task("T3", "WORKER_FAILED", [], { attempts: 1 }),
];
const runs = [
  run("r1", "T1", 1, "2026-01-01T00:00:00Z"),
  run("r2", "T1", 2, "2026-01-02T00:00:00Z"),
];

function renderView(onOpenRun = vi.fn(), snap = snapshot(tasks, runs)) {
  const result = render(
    <TeamView snapshot={snap} liveSeqs={new Set()} events={[]} onOpenRun={onOpenRun} />,
  );
  return { ...result, onOpenRun };
}

describe("TeamView", () => {
  it("renders the principal, the off advisor and every task with its state label", () => {
    renderView();

    expect(screen.getAllByText("Principal").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Advisor").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/off — not authorized \(D14\)/).length).toBeGreaterThan(0);

    const list = screen.getByLabelText("Team members");
    expect(within(list).getByText("T1")).toBeTruthy();
    expect(within(list).getByText("T2")).toBeTruthy();
    expect(within(list).getByText("T3")).toBeTruthy();
    expect(within(list).getByText("Active")).toBeTruthy();
    expect(within(list).getByText("Waiting")).toBeTruthy();
    expect(within(list).getByText("Failed")).toBeTruthy();
    expect(within(list).getByText("attempts 2")).toBeTruthy();
    expect(within(list).getByText("deepseek/deepseek-flash")).toBeTruthy();
    expect(within(list).getByRole("button", { name: /T2,/ }).textContent).toContain("configured/worker (configured)");
    expect(within(list).getByText("depends on MISSING (missing)")).toBeTruthy();
    expect(within(list).getByText("r2")).toBeTruthy();
  });

  it("opens the latest run when a task member button is clicked", () => {
    const { onOpenRun } = renderView();
    const list = screen.getByLabelText("Team members");

    fireEvent.click(within(list).getByRole("button", { name: /T1,/ }));

    expect(onOpenRun).toHaveBeenCalledTimes(1);
    expect(onOpenRun).toHaveBeenCalledWith("r2");
  });

  it("shows 'no run recorded' and does not open a run when none exists", () => {
    const { onOpenRun } = renderView();
    const list = screen.getByLabelText("Team members");
    const button = within(list).getByRole("button", { name: /T2,/ });

    expect(within(button).getByText("no run recorded")).toBeTruthy();
    fireEvent.click(button);

    expect(onOpenRun).not.toHaveBeenCalled();
  });

  it("renders an empty project with the principal and advisor still present", () => {
    renderView(vi.fn(), snapshot([], []));

    expect(screen.getByText("No tasks yet")).toBeTruthy();
    expect(screen.getAllByText("Principal").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/off — not authorized \(D14\)/).length).toBeGreaterThan(0);
    expect(screen.queryByLabelText("Team members")).toBeNull();
  });

  it("shows unknown for a missing model and renders untrusted text literally", () => {
    const snap = snapshot([task("T4", "RUNNING", [], { model: "<b>x</b>" }), task("T5")], [], null);
    const { container } = renderView(vi.fn(), snap);
    const list = screen.getByLabelText("Team members");
    const unknown = within(list).getByRole("button", { name: /T5,/ });

    expect(within(unknown).getByText("unknown")).toBeTruthy();
    expect(screen.getAllByText("<b>x</b>").length).toBeGreaterThan(0);
    expect(container.querySelector("b")).toBeNull();
  });
});


describe("graphSnapshot (native visual review fix)", () => {
  it("hides finished tasks and prunes their dependency edges unless requested", async () => {
    const { graphSnapshot } = await import("./TeamView");
    const base = { tasks: [
      { id: "A", state: "MERGED", depends_on: [] }, { id: "B", state: "RUNNING", depends_on: ["A"] },
      { id: "C", state: "CANCELLED", depends_on: [] }, { id: "D", state: "READY", depends_on: ["B", "C"] },
    ] } as unknown as Parameters<typeof graphSnapshot>[0];
    const focused = graphSnapshot(base, false);
    expect(focused.tasks.map((t) => [t.id, t.depends_on])).toEqual([["B", []], ["D", ["B"]]]);
    expect(graphSnapshot(base, true)).toBe(base);
  });
});
