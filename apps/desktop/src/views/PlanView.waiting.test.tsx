import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { Snapshot, TaskView } from "../api/types";
import { PlanView } from "./PlanView";

const PROJECT = "proj-alpha";

function task(id: string, state: string, dependsOn: string[] = [], over: Partial<TaskView> = {}): TaskView {
  return {
    id, state, attempts: 0, branch: null, base: "main", worktree: null, depends_on: dependsOn,
    priority: 50, model: null, session_id: null, started: null, write_scope: null, ...over,
  };
}

function snapshot(tasks: TaskView[], maxWorkers: number | null): Snapshot {
  return {
    api_version: 1, project_id: PROJECT, generated_at_utc: "2026-12-11T03:00:00Z",
    supervisor: { running: true, pid: 7, last_tick: null, paused: false, stop_requested: false, runtime: "py 3.12" },
    tasks, tasks_source: "tasks.json (authoritative)", runs: [], head_seq: 0, drift: [], lease: null,
    auth_hold: null,
    configured: {
      worker_model: null, architect_model: null, max_workers: maxWorkers, auto_architect: false, source: "test",
    },
  };
}

/** The plan view reads the snapshot the app's test bridge holds, exactly as the principal will pass it. */
function renderPlan(tasks: TaskView[], maxWorkers: number | null) {
  const bridge = new FakeBridge({ projects: [], snapshots: { [PROJECT]: snapshot(tasks, maxWorkers) }, events: {} });
  return render(<PlanView snapshot={bridge.data.snapshots[PROJECT]} events={[]} />);
}

afterEach(cleanup);

describe("PlanView waiting notes", () => {
  it("shows the waiting note under a READY task blocked by a dependency", () => {
    renderPlan([task("N72", "READY", ["N10"]), task("N10", "RUNNING")], 4);

    const ready = screen.getByLabelText("READY");
    expect(within(ready).getByText("Waits for N10 to be merged")).toBeTruthy();
    expect(within(ready).getByRole("status")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the waiting note under a CONTINUE task too", () => {
    renderPlan([task("N72", "CONTINUE", ["N10"]), task("N10", "RUNNING")], 4);

    expect(within(screen.getByLabelText("CONTINUE")).getByText("Waits for N10 to be merged")).toBeTruthy();
  });

  it("shows the worker-pool reason in plain words when the pool is full", () => {
    renderPlan([task("N72", "READY"), task("N10", "RUNNING")], 1);

    expect(within(screen.getByLabelText("READY")).getByText("Waits for a free worker (1 of 1 busy)")).toBeTruthy();
  });

  it("shows no waiting note under a RUNNING task", () => {
    renderPlan([task("N72", "RUNNING", ["N10"]), task("N10", "READY")], 4);

    expect(screen.queryByText(/^Waits for/)).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("stays quiet when the worker count is not reported", () => {
    renderPlan([task("N72", "READY")], null);

    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("still shows a dependency note when the configuration is missing", () => {
    const legacy = { ...snapshot([task("N72", "READY", ["N10"]), task("N10", "RUNNING")], 4) } as Snapshot;
    delete (legacy as { configured?: unknown }).configured;
    render(<PlanView snapshot={legacy} events={[]} />);

    expect(screen.getByText("Waits for N10 to be merged")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
