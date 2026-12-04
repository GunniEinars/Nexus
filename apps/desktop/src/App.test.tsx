import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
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

// vitest globals are off, so testing-library cannot register its automatic cleanup: unmount between tests.
afterEach(cleanup);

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

  const run = { run_id: "T1-1", task_id: "T1", attempt: 1, role: "worker", provider: "kilo", model: "deepseek/deepseek-flash",
                session_id: null, started_utc: "t", ended_utc: null, exit_code: null, last_seq: 3 };
  const project = { id: "p1", name: "Project One", repo: null, base_branch: "main", supervisor: sup, event_store: true, head_seq: 3 };
  const runEv: DccEvent = { ...ev(3, "message.final"), run_id: "T1-1", source: "kilo", actor_role: "worker",
                            payload: { role: "assistant", chars: 5 }, has_content: true, visibility: "transcript" };
  const makeBridge = (s: Snapshot = { ...snap, runs: [run], head_seq: 3 }) => new FakeBridge({
    projects: [project], snapshots: { p1: s }, events: { p1: [ev(1, "task.created"), ev(2, "legacy.scope_wait"), runEv] },
    content: { "p1:3": { seq: 3, kind: "message.final", text: "<b>hi</b>", trust: "untrusted" } },
  });

  it("navigates between views by mouse and keyboard with the health bar on every view", async () => {
    render(<App bridge={makeBridge()} />);
    const dashboard = await screen.findByRole("tab", { name: "Dashboard" });
    expect(dashboard.getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("status", { name: "Health" })).toBeTruthy();

    act(() => { dashboard.focus(); });
    fireEvent.keyDown(dashboard, { key: "ArrowRight" });
    const plan = screen.getByRole("tab", { name: "Plan" });
    expect(plan.getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(plan);
    expect(screen.getByRole("region", { name: "Critical path" })).toBeTruthy();
    expect(screen.getByRole("status", { name: "Health" })).toBeTruthy();

    fireEvent.keyDown(plan, { key: "End" });
    expect(screen.getByRole("tab", { name: "Activity" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByText(/3 of 3 events/)).toBeTruthy();
    expect(screen.getByRole("status", { name: "Health" })).toBeTruthy();

    fireEvent.keyDown(screen.getByRole("tab", { name: "Activity" }), { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: "Dashboard" }).getAttribute("aria-selected")).toBe("true");

    fireEvent.click(screen.getByRole("tab", { name: "Runs" }));
    expect(screen.getByRole("status", { name: "Health" })).toBeTruthy();
    expect(screen.getByText("Select a run to inspect it.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "T1-1" }));
    const show = await screen.findByRole("button", { name: /Show provider text/ });
    fireEvent.click(show);
    expect(await screen.findByText("<b>hi</b>")).toBeTruthy();
    expect(screen.getByText("untrusted provider output")).toBeTruthy();
  });

  it("shows the auth hold prominently on every view", async () => {
    render(<App bridge={makeBridge({ ...snap, runs: [run], head_seq: 3, auth_hold: "route mismatch" })} />);
    expect((await screen.findAllByRole("alert")).some((a) => a.textContent?.includes("route mismatch"))).toBe(true);
    fireEvent.click(screen.getByRole("tab", { name: "Activity" }));
    expect(screen.getAllByRole("alert").some((a) => a.textContent?.includes("route mismatch"))).toBe(true);
  });

  it("shows a health bar with unknown stream before any project is selected", async () => {
    render(<App bridge={new FakeBridge({ projects: [], snapshots: {}, events: {} })} />);
    expect(await screen.findByText("No registered projects.")).toBeTruthy();
    const bar = screen.getByRole("status", { name: "Health" });
    expect(bar.textContent).toContain("reachable");
    expect(bar.textContent).toContain("unknown");
  });
});
