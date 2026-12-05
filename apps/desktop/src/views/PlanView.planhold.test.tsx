import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { PLAN_HELD_LABEL } from "../plans/holds";
import { PlanView } from "./PlanView";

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

function opened(seq: number, messageId: string): DccEvent {
  return event(seq, "legacy.plan_hold_opened", null, { message_id: messageId });
}

function created(seq: number, taskId: string): DccEvent {
  return event(seq, "task.created", taskId, { state: "HOLD" });
}

function released(seq: number, messageId: string, taskId: string): DccEvent {
  return event(seq, "legacy.plan_hold_released", null, { message_id: messageId, released: taskId });
}

function card(section: HTMLElement, id: string): HTMLElement {
  const button = within(section).getByRole("button", { name: new RegExp(`^${id}\\b`) });
  return button.closest("li") as HTMLElement;
}

describe("PlanView plan holds (D66)", () => {
  it("marks a held task distinctly and keeps an ordinary HOLD rendering intact", () => {
    const messageId = "plan-7";
    const events = [opened(1, messageId), created(2, "H1")];
    const tasks = [task("H1", "HOLD"), task("O1", "HOLD")];
    render(<PlanView snapshot={snapshot(tasks)} events={events} />);

    const heldNode = screen.getByRole("button", { name: /^Task H1, held for plan approval/ });
    expect(heldNode.className).toContain("pv-plan-held");
    expect(within(heldNode).getByText(PLAN_HELD_LABEL)).toBeTruthy();
    expect(within(heldNode).getByTitle(`Held for plan approval · plan ${messageId}`)).toBeTruthy();

    const ordinaryNode = screen.getByRole("button", { name: /^Task O1, Blocked/ });
    expect(ordinaryNode.className).not.toContain("pv-plan-held");
    expect(within(ordinaryNode).getByText("Blocked")).toBeTruthy();

    const holdColumn = screen.getByLabelText("HOLD");
    const heldCard = card(holdColumn, "H1");
    expect(heldCard.className).toContain("pv-plan-held");
    expect(within(heldCard).getByText(PLAN_HELD_LABEL)).toBeTruthy();
    expect(within(heldCard).getByTitle(`Held for plan approval · plan ${messageId}`)).toBeTruthy();
    expect(within(heldCard).getByText(`waiting for the owner to approve plan ${messageId}`)).toBeTruthy();

    const ordinaryCard = card(holdColumn, "O1");
    expect(ordinaryCard.className).not.toContain("pv-plan-held");
    expect(within(ordinaryCard).getByText("state HOLD")).toBeTruthy();
    expect(within(ordinaryCard).queryByText(PLAN_HELD_LABEL)).toBeNull();

    // The plan hold is a separate legend item; the existing HOLD/Blocked item is not renamed.
    const legend = screen.getByRole("group", { name: "Filter by state" });
    expect(within(legend).getByRole("button", { name: /Blocked/ })).toBeTruthy();
    const heldLegend = within(legend).getByRole("button", { name: /Held for plan/ });

    fireEvent.click(heldNode);
    const panel = screen.getByLabelText("Task H1 details");
    expect(within(panel).getAllByText(PLAN_HELD_LABEL).length).toBeGreaterThan(0);
    expect(within(panel).getByText(messageId)).toBeTruthy();
    expect(within(panel).queryByText("Blocked")).toBeNull();

    fireEvent.click(heldLegend);
    expect(screen.queryByRole("button", { name: /^Task H1, held for plan approval/ })).toBeNull();
    expect(screen.getByRole("button", { name: /^Task O1, Blocked/ })).toBeTruthy();
  });

  it("shows the READY rendering and a release note after the release event, without the held label", () => {
    const messageId = "plan-9";
    const openEvents = [opened(1, messageId), created(2, "R1")];
    const releaseEvent = released(3, messageId, "R1");
    const { rerender } = render(<PlanView snapshot={snapshot([task("R1", "HOLD")])} events={openEvents} />);
    expect(screen.getByRole("button", { name: /^Task R1, held for plan approval/ })).toBeTruthy();

    rerender(<PlanView snapshot={snapshot([task("R1", "READY")])} events={[...openEvents, releaseEvent]} />);

    expect(screen.queryByText(PLAN_HELD_LABEL)).toBeNull();
    expect(screen.queryByText("Held for plan")).toBeNull();
    const readyNode = screen.getByRole("button", { name: /^Task R1, Waiting/ });
    expect(readyNode.className).not.toContain("pv-plan-held");
    expect(within(screen.getByLabelText("READY")).getByText("R1")).toBeTruthy();

    const note = screen.getByText(/released by plan/);
    expect(note.textContent).toContain(`released by plan ${messageId} approval`);
  });

  it("renders an untrusted plan id as text, never as markup", () => {
    const messageId = '<img src=x onerror="alert(1)">';
    const events = [opened(1, messageId), created(2, "U1")];
    const { container } = render(<PlanView snapshot={snapshot([task("U1", "HOLD")])} events={events} />);

    expect(screen.getByText(messageId)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
  });
});
