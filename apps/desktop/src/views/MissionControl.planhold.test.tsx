import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { MissionControl } from "./MissionControl";

afterEach(cleanup);

function ev(
  seq: number,
  kind: string,
  payload: Record<string, unknown>,
  over: Partial<DccEvent> = {},
): DccEvent {
  const stamp = `2026-12-05T16:45:${String(seq % 60).padStart(2, "0")}Z`;
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: stamp,
    recorded_at_utc: stamp,
    project_id: "p1",
    mission_id: null,
    task_id: null,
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
    ...over,
  };
}

function opened(seq: number, messageId: string): DccEvent {
  return ev(seq, "legacy.plan_hold_opened", { message_id: messageId });
}

function released(seq: number, messageId: string, tasks: string): DccEvent {
  return ev(seq, "legacy.plan_hold_released", { message_id: messageId, released: tasks });
}

function created(seq: number, taskId: string, state: string): DccEvent {
  return ev(seq, "task.created", { state }, { task_id: taskId });
}

function task(id: string, state: string): TaskView {
  return {
    id,
    state,
    attempts: 0,
    branch: id.toLowerCase(),
    base: "main",
    worktree: null,
    depends_on: [],
    priority: 50,
    model: null,
    session_id: null,
    started: null,
    write_scope: null,
  };
}

function snapshot(tasks: TaskView[]): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "2026-12-05T16:46:00Z",
    supervisor: {
      running: true,
      pid: 4242,
      last_tick: "2026-12-05T16:46:00Z",
      paused: false,
      stop_requested: false,
      runtime: "python 3.12",
    },
    tasks,
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: 10,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: "deepseek/deepseek-flash",
      architect_model: "opus",
      max_workers: 3,
      auto_architect: false,
      source: "configuration, not an observation",
    },
  };
}

function renderView(events: DccEvent[], tasks: TaskView[], onOpen = vi.fn()) {
  render(
    <MissionControl
      snapshot={snapshot(tasks)}
      events={events}
      liveSeqs={new Set()}
      onOpen={onOpen}
    />,
  );
  return onOpen;
}

describe("Mission Control plan holds", () => {
  it("shows the banner and labels a plan-held task as held for plan approval", () => {
    renderView(
      [opened(1, "MSG-20261205T164454234"), created(2, "P1", "HOLD")],
      [task("P1", "HOLD")],
    );

    expect(screen.getByText("Plan awaiting your approval")).toBeTruthy();
    expect(screen.getByText("MSG-20261205T164454234")).toBeTruthy();
    const attention = screen.getByRole("region", { name: "Needs attention" });
    expect(within(attention).getByText("P1 is held for plan approval")).toBeTruthy();
    expect(within(attention).queryByText("P1 is hold")).toBeNull();
  });

  it("shows an ordinary HOLD task created before the hold as on hold, not plan-held (D26)", () => {
    renderView(
      [created(1, "P0", "HOLD"), opened(2, "M1"), created(3, "P1", "HOLD")],
      [task("P0", "HOLD"), task("P1", "HOLD")],
    );

    expect(screen.getByText("Plan awaiting your approval")).toBeTruthy();
    const attention = screen.getByRole("region", { name: "Needs attention" });
    expect(within(attention).getByText("P0 is on hold")).toBeTruthy();
    expect(within(attention).queryByText("P0 is hold")).toBeNull();
    expect(within(attention).getByText("P1 is held for plan approval")).toBeTruthy();
  });

  it("removes the banner and the attention item after the hold is released", () => {
    renderView(
      [opened(1, "M1"), created(2, "P1", "HOLD"), released(3, "M1", "P1")],
      [task("P1", "READY")],
    );

    expect(screen.queryByText("Plan awaiting your approval")).toBeNull();
    const attention = screen.getByRole("region", { name: "Needs attention" });
    expect(within(attention).queryByText(/P1 is/)).toBeNull();
  });

  it("opens the Principal workspace when the banner button is clicked", () => {
    const onOpen = renderView(
      [opened(1, "M1"), created(2, "P1", "HOLD")],
      [task("P1", "HOLD")],
    );

    fireEvent.click(screen.getByRole("button", { name: "Open Principal workspace" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onOpen).toHaveBeenCalledWith("principal");
  });
});
