import { act, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App, fmt } from "./App";
import { FakeBridge } from "./api/bridge";
import type { DccEvent, Snapshot } from "./api/types";

const sup = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: "abc" };
const snap: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: sup, tasks_source: "tasks.json (authoritative)",
  tasks: [
    { id: "T1", state: "RUNNING", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [], priority: 50, model: null, session_id: null, started: null, write_scope: null },
    { id: "T2", state: "READY", attempts: 0, branch: "t2", base: "main", worktree: null, depends_on: ["T1", "X"], priority: 50, model: null, session_id: null, started: null, write_scope: null },
  ],
  runs: [], head_seq: 1, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: "deepseek/deepseek-flash", architect_model: "opus", max_workers: 3, auto_architect: true, source: "configuration, not an observation" },
};
const ev = (seq: number, kind: string): DccEvent => ({
  seq, event_id: `e${seq}`, kind, observed_at_utc: "t", recorded_at_utc: "t", project_id: "p1", mission_id: null,
  task_id: "T1", attempt: 1, run_id: null, source: "supervisor", actor_role: "supervisor", actor_id: null,
  provider: null, model: null, session_id: null, provenance: "supervisor_measured", visibility: "project_local",
  payload: {}, raw_ref: null, has_content: false,
});

describe("App", () => {
  it("shows real state, dependencies, unknowns and live events without duplicates", async () => {
    const bridge = new FakeBridge({ projects: [{ id: "p1", name: "Project One", repo: null, base_branch: "main", supervisor: sup, event_store: true, head_seq: 1 }],
                                    snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] } });
    render(<App bridge={bridge} />);
    expect(await screen.findByText(/T1 \(RUNNING\), X \(missing\)/)).toBeTruthy();
    expect(screen.getByText("task.created")).toBeTruthy();
    await act(async () => { bridge.push(ev(2, "tool.completed")); bridge.push(ev(2, "tool.completed")); });
    expect(screen.getAllByText("tool.completed")).toHaveLength(1);
    expect(fmt(null)).toBe("unknown");
  });
});
