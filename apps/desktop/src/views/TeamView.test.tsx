import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DccEvent, RunView, Snapshot, TaskView } from "../api/types";
import { TeamView } from "./TeamView";
// @ts-ignore -- no node type declarations in this workspace; Vite resolves the ?raw suffix.
import teamCss from "./TeamView.css?raw";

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

function ev(seq: number, kind: string, taskId: string | null, payload: Record<string, unknown> = {}, actor = "supervisor"): DccEvent {
  return {
    seq, event_id: `e${seq}`, kind, observed_at_utc: "2026-12-04T00:00:00Z", recorded_at_utc: "2026-12-04T00:00:00Z",
    project_id: "p1", mission_id: null, task_id: taskId, attempt: 1, run_id: null, source: "supervisor", actor_role: actor,
    actor_id: null, provider: null, model: null, session_id: null, provenance: "supervisor_measured",
    visibility: "project_local", payload, raw_ref: null, has_content: false,
  };
}

const topology = () => screen.getByRole("region", { name: "Team topology" });

describe("TeamView", () => {
  it("lists the principal, the off advisor, the supervisor and every worker instance with state, model and latest run", () => {
    renderView();

    expect(screen.getAllByText("Principal").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Advisor").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Supervisor").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/off — not authorized \(D14\)/).length).toBeGreaterThan(0);

    const list = screen.getByLabelText("Team members");
    expect(within(list).getByText("T1")).toBeTruthy();
    expect(within(list).getByText("T3")).toBeTruthy();
    expect(within(list).getByText("Active")).toBeTruthy();
    expect(within(list).getByText("Failed")).toBeTruthy();
    expect(within(list).getByText("attempts 2")).toBeTruthy();
    expect(within(list).getByText("deepseek/deepseek-flash")).toBeTruthy();
    // configured, not observed: labelled as such
    expect(within(list).getByRole("button", { name: /^T3,/ }).textContent).toContain("configured/worker (configured)");
    expect(within(list).getByText("r2")).toBeTruthy();
  });

  it("shows a task no worker has taken as awaiting a worker, not as a team member (dependencies belong to Plan)", () => {
    renderView();
    const list = screen.getByLabelText("Team members");
    expect(within(list).queryByRole("button", { name: /^T2,/ })).toBeNull();
    expect(within(list).getByText("Awaiting a worker")).toBeTruthy();
    expect(within(list).getByText("T2")).toBeTruthy();
    expect(within(list).getByText("Waiting")).toBeTruthy();
    expect(screen.queryByText(/depends on/)).toBeNull();
  });

  it("opens the latest run when a worker member button is clicked", () => {
    const { onOpenRun } = renderView();
    const list = screen.getByLabelText("Team members");

    fireEvent.click(within(list).getByRole("button", { name: /^T1,.*latest run r2/ }));

    expect(onOpenRun).toHaveBeenCalledTimes(1);
    expect(onOpenRun).toHaveBeenCalledWith("r2");
  });

  it("shows 'no run recorded' and does not open a run when none exists", () => {
    const { onOpenRun } = renderView();
    const list = screen.getByLabelText("Team members");
    const button = within(list).getByRole("button", { name: /^T3,/ });

    expect(within(button).getByText("no run recorded")).toBeTruthy();
    fireEvent.click(button);

    expect(onOpenRun).not.toHaveBeenCalled();
  });

  it("renders an empty project with the principal, advisor and supervisor and no worker", () => {
    renderView(vi.fn(), snapshot([], []));

    expect(screen.getByText("No tasks yet")).toBeTruthy();
    expect(screen.getAllByText("Principal").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/off — not authorized \(D14\)/).length).toBeGreaterThan(0);
    expect(within(screen.getByLabelText("Team members")).queryAllByRole("button")).toHaveLength(0);
    expect(within(topology()).queryByRole("button", { name: /^Worker/ })).toBeNull();
  });

  it("shows unknown for a missing model and renders untrusted text literally", () => {
    const snap = snapshot([task("T4", "RUNNING", [], { model: "<b>x</b>" }), task("T5", "RUNNING")], [], null);
    const { container } = renderView(vi.fn(), snap);
    const list = screen.getByLabelText("Team members");
    const unknown = within(list).getByRole("button", { name: /^T5,/ });

    expect(within(unknown).getByText("unknown")).toBeTruthy();
    expect(screen.getAllByText("<b>x</b>").length).toBeGreaterThan(0);
    expect(container.querySelector("b")).toBeNull();
  });

  it("draws running workers on the canvas; finished workers only on request", () => {
    renderView();
    expect(within(topology()).getByRole("button", { name: "Worker T1, Active, running" })).toBeTruthy();
    expect(within(topology()).queryByRole("button", { name: /^Worker T3/ })).toBeNull();

    fireEvent.click(screen.getByRole("checkbox", { name: /Show recently finished workers/ }));
    expect(within(topology()).getByRole("button", { name: "Worker T3, Failed" })).toBeTruthy();
  });

  it("selecting a node shows its details with an action that opens its latest run", () => {
    const { onOpenRun } = renderView();
    const details = () => screen.getByRole("region", { name: "Agent details" });
    // default selection: the first running worker
    expect(within(details()).getByText("Building its assignment")).toBeTruthy();
    fireEvent.click(within(details()).getByRole("button", { name: /Open latest run r2/ }));
    expect(onOpenRun).toHaveBeenCalledWith("r2");

    fireEvent.click(within(topology()).getByRole("button", { name: /^Advisor/ }));
    expect(within(details()).getByText(/off — not authorized \(D14\)/)).toBeTruthy();
    expect(within(details()).queryByRole("button")).toBeNull();
    expect(within(topology()).getByRole("button", { name: /^Advisor/ }).getAttribute("aria-pressed")).toBe("true");
  });

  it("hovering a node highlights its relationships and dims the rest", () => {
    const snap = snapshot([task("T1", "RUNNING"), task("T6", "RUNNING", [], { attempts: 1 })], []);
    renderView(vi.fn(), snap);
    const worker = within(topology()).getByRole("button", { name: /^Worker T1/ });
    fireEvent.mouseEnter(worker);
    expect(worker.className).toContain("is-related");
    expect(within(topology()).getByRole("button", { name: /^Principal/ }).className).toContain("is-related");
    expect(within(topology()).getByRole("button", { name: /^Worker T6/ }).className).toContain("is-dim");
    fireEvent.mouseLeave(worker);
    expect(within(topology()).getByRole("button", { name: /^Worker T6/ }).className).not.toContain("is-dim");
  });

  it("animates a relation only when its event arrived live, in the relation's direction", () => {
    const snap = snapshot(tasks, runs);
    const dispatched = [ev(5, "task.dispatched", "T1")];
    const { container, rerender } = render(<TeamView snapshot={snap} liveSeqs={new Set()} events={dispatched} onOpenRun={vi.fn()} />);
    expect(container.querySelectorAll(".tc-pulse")).toHaveLength(0);
    expect(container.querySelectorAll(".tc-ping")).toHaveLength(0);

    rerender(<TeamView snapshot={snap} liveSeqs={new Set([5])} events={dispatched} onOpenRun={vi.fn()} />);
    expect(container.querySelectorAll(".tc-pulse.dir-down.tone-blue")).toHaveLength(1);
    expect(container.querySelectorAll(".tc-ping")).toHaveLength(1);

    const handback = [...dispatched, ev(6, "task.transition", "T1", { from_state: "RUNNING", to_state: "WORKER_DONE" })];
    rerender(<TeamView snapshot={snap} liveSeqs={new Set([5, 6])} events={handback} onOpenRun={vi.fn()} />);
    expect(container.querySelectorAll(".tc-pulse.dir-up.tone-cyan")).toHaveLength(1);
  });

  it("describes team activity in plain language", () => {
    render(<TeamView snapshot={snapshot(tasks, runs)} liveSeqs={new Set()} events={[ev(5, "task.dispatched", "T1")]} onOpenRun={vi.fn()} />);
    const log = screen.getByRole("region", { name: "Team activity" });
    expect(within(log).getByText("Assignment T1 dispatched to a worker")).toBeTruthy();
    expect(within(topology()).getByText("Delegated")).toBeTruthy();
  });

  it("fits the stage and the at-rest card to their content, with no filler or 100% stretch (D13)", () => {
    const snap = snapshot([task("A", "MERGED", [], { attempts: 1 })], []);
    const { container } = render(<TeamView snapshot={snap} liveSeqs={new Set()} events={[]} onOpenRun={vi.fn()} />);

    // The main column holds exactly the compact stage and the at-rest card: no spacer element fills the page.
    const main = container.querySelector(".team-main") as HTMLElement;
    expect([...main.children].map((el) => el.className)).toEqual(["card team-stage is-compact", "card team-rest is-idle"]);
    expect(container.querySelector(".team-main > .team-filler")).toBeNull();
    expect((container.querySelector(".team-view") as HTMLElement).style.minHeight).toBe("");

    // The view must not stretch to the viewport; the topology keeps the height its own layout computes.
    const viewRule = teamCss.match(/\.team-view\s*\{[^}]*\}/)?.[0] ?? "";
    expect(viewRule).not.toMatch(/min-height:\s*100%/);
    expect(teamCss).not.toMatch(/\.team-stage[^}]*min-height/);
    expect(teamCss).not.toMatch(/\.team-rest[^}]*min-height/);
    const svg = container.querySelector(".tc-edges") as SVGElement;
    expect(Number(svg.getAttribute("height"))).toBeGreaterThan(0);
  });

  it("idle: shows the team at rest with contribution figures instead of an empty canvas", () => {
    const snap = snapshot([task("A", "MERGED", [], { attempts: 1 }), task("B", "READY")],
                          [{ ...run("a1", "A", 1, "2026-01-01T00:00:00Z"), ended_utc: "2026-01-01T01:00:00Z" }]);
    const events = [ev(7, "task.transition", "A", { from_state: "RUNNING", to_state: "WORKER_DONE" }),
                    ev(8, "task.transition", "A", { from_state: "ACCEPTED", to_state: "MERGED" })];
    render(<TeamView snapshot={snap} liveSeqs={new Set()} events={events} onOpenRun={vi.fn()} />);
    const rest = screen.getByRole("region", { name: "Team at rest" });
    expect(within(rest).getByText("Worker runs completed").parentElement?.textContent).toContain("1");
    expect(within(rest).getByText("Tasks integrated").parentElement?.textContent).toContain("1");
    expect(within(rest).getByText("Handbacks").parentElement?.textContent).toContain("in the retained events");
    expect(within(topology()).queryByRole("button", { name: /^Worker/ })).toBeNull();
    fireEvent.click(within(rest).getByRole("button", { name: /^Worker A, Integrated/ }));
    expect(within(screen.getByRole("region", { name: "Agent details" })).getByText("Finished its assignment")).toBeTruthy();
  });
});

describe("canvasWorkers", () => {
  it("keeps every running worker and adds at most RECENT_FINISHED finished ones on request", async () => {
    const { canvasWorkers, RECENT_FINISHED } = await import("./TeamView");
    const mk = (id: string, running: boolean) => ({ taskId: id, running }) as unknown as Parameters<typeof canvasWorkers>[0][number];
    const workers = [mk("R1", true), mk("R2", true), ...Array.from({ length: 9 }, (_, i) => mk(`F${i}`, false))];
    expect(canvasWorkers(workers, false).map((w) => w.taskId)).toEqual(["R1", "R2"]);
    const all = canvasWorkers(workers, true);
    expect(all).toHaveLength(2 + RECENT_FINISHED);
    expect(all.slice(0, 3).map((w) => w.taskId)).toEqual(["R1", "R2", "F0"]);
  });
});

