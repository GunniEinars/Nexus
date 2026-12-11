// N33: the waiting note. The task records are seeded through FakeBridge's snapshot (the app's test bridge) and
// passed to the presentational component exactly as the plan view will pass them. No owner action exists here.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { Snapshot, TaskView } from "../../api/types";
import { WaitingNote } from "./WaitingNote";

const PROJECT = "proj-alpha";

function task(id: string, state: string, over: Partial<TaskView> = {}): TaskView {
  return {
    id, state, attempts: 0, branch: null, base: "main", worktree: null, depends_on: [],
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

function renderNote(taskId: string, tasks: TaskView[], maxWorkers: number | null) {
  const bridge = new FakeBridge({ projects: [], snapshots: { [PROJECT]: snapshot(tasks, maxWorkers) }, events: {} });
  const seeded = bridge.data.snapshots[PROJECT].tasks;
  const chosen = seeded.find((entry) => entry.id === taskId);
  if (!chosen) throw new Error(`missing seeded task ${taskId}`);
  return render(
    <WaitingNote task={chosen} tasks={seeded} maxWorkers={bridge.data.snapshots[PROJECT].configured.max_workers} />,
  );
}

afterEach(cleanup);

describe("WaitingNote", () => {
  it("shows the plain sentence for a task waiting on an unmerged dependency", () => {
    renderNote("N33", [task("N33", "READY", { depends_on: ["N10"] }), task("N10", "ACCEPTED")], 4);

    expect(screen.getByText("Waits for N10 to be merged")).toBeTruthy();
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the shared folder of an overlapping write scope", () => {
    renderNote(
      "N33",
      [task("N33", "READY", { write_scope: ["tests/**"] }), task("N40", "RUNNING", { write_scope: ["tests/test_x.py"] })],
      4,
    );

    expect(screen.getByText("Waits for N40: both change tests")).toBeTruthy();
  });

  it("renders nothing when the task is not waiting", () => {
    const { container } = renderNote("N33", [task("N33", "READY"), task("N10", "MERGED")], 4);

    expect(container.textContent).toBe("");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("renders nothing and no error when the worker count is not reported", () => {
    const { container } = renderNote("N33", [task("N33", "READY"), task("N40", "RUNNING")], null);

    expect(container.textContent).toBe("");
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
