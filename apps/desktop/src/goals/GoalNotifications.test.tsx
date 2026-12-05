import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DccEvent } from "../api/types";
import { GoalNotifications } from "./GoalNotifications";

const now = new Date().toISOString();
const MALICIOUS = "<img src=x onerror=alert(1)>";

function event(seq: number, kind: string, payload: Record<string, unknown> = {}): DccEvent {
  return {
    seq, event_id: `e${seq}`, kind, observed_at_utc: now, recorded_at_utc: now, project_id: "p1",
    mission_id: null, task_id: null, attempt: null, run_id: null, source: "supervisor", actor_role: "supervisor",
    actor_id: null, provider: null, model: null, session_id: null, provenance: "supervisor_measured",
    visibility: "project_local", payload, raw_ref: null, has_content: false,
  };
}

const goalState = (seq: number, state: string, goalId: string, reason?: string): DccEvent =>
  event(seq, "goal.state", { goal_id: goalId, state, ...(reason !== undefined ? { reason } : {}) });

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("GoalNotifications", () => {
  it("never toasts goal events that already exist at mount", () => {
    render(<GoalNotifications events={[goalState(1, "complete", "G-1")]} onOpen={() => {}} />);
    expect(screen.queryByLabelText("Goal notifications")).toBeNull();
  });

  it("toasts later complete and blocked events once and dedupes by seq", () => {
    const initial = [goalState(1, "active", "G-1")];
    const { rerender } = render(<GoalNotifications events={initial} onOpen={() => {}} />);

    const complete = goalState(2, "complete", "G-2");
    rerender(<GoalNotifications events={[...initial, complete]} onOpen={() => {}} />);
    expect(screen.getByText("Goal G-2 complete")).toBeTruthy();

    const blocked = goalState(3, "blocked", "G-3", "waiting on review");
    rerender(<GoalNotifications events={[...initial, complete, blocked]} onOpen={() => {}} />);
    expect(screen.getByText("Goal G-3 blocked: waiting on review")).toBeTruthy();

    // A new array with the same records must not toast again.
    rerender(<GoalNotifications events={[...initial, complete, blocked]} onOpen={() => {}} />);
    expect(screen.getAllByText("Goal G-2 complete")).toHaveLength(1);
    expect(screen.getAllByText("Goal G-3 blocked: waiting on review")).toHaveLength(1);
  });

  it("ignores other goal states and events of other kinds", () => {
    const initial = [goalState(1, "active", "G-1")];
    const { rerender } = render(<GoalNotifications events={initial} onOpen={() => {}} />);

    rerender(<GoalNotifications
      events={[...initial, goalState(2, "paused", "G-2"), event(3, "task.created", { task_id: "T1", state: "complete" })]}
      onOpen={() => {}} />);
    expect(screen.queryByLabelText("Goal notifications")).toBeNull();
  });

  it("calls onOpen once when the toast body is clicked", () => {
    const onOpen = vi.fn();
    const initial = [goalState(1, "active", "G-1")];
    const { rerender } = render(<GoalNotifications events={initial} onOpen={onOpen} />);

    rerender(<GoalNotifications events={[...initial, goalState(2, "complete", "G-2")]} onOpen={onOpen} />);
    fireEvent.click(screen.getByRole("button", { name: "Goal G-2 complete" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
  });

  it("renders an untrusted blocked reason as text only", () => {
    const initial = [goalState(1, "active", "G-1")];
    const { rerender, container } = render(<GoalNotifications events={initial} onOpen={() => {}} />);

    rerender(<GoalNotifications events={[...initial, goalState(2, "blocked", "G-2", MALICIOUS)]} onOpen={() => {}} />);
    expect(screen.getByText(`Goal G-2 blocked: ${MALICIOUS}`)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });

  it("shows at most three notifications", () => {
    const initial = [goalState(1, "active", "G-1")];
    const { rerender } = render(<GoalNotifications events={initial} onOpen={() => {}} />);

    const later = [2, 3, 4, 5].map((seq) => goalState(seq, "complete", `G-${seq}`));
    rerender(<GoalNotifications events={[...initial, ...later]} onOpen={() => {}} />);
    expect(screen.getAllByRole("button", { name: /^Goal G-/ })).toHaveLength(3);
  });

  it("auto-dismisses after ten seconds and offers a dismiss button", () => {
    vi.useFakeTimers();
    const initial = [goalState(1, "active", "G-1")];
    const { rerender } = render(<GoalNotifications events={initial} onOpen={() => {}} />);

    rerender(<GoalNotifications events={[...initial, goalState(2, "complete", "G-2")]} onOpen={() => {}} />);
    expect(screen.getByText("Goal G-2 complete")).toBeTruthy();
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(screen.queryByText("Goal G-2 complete")).toBeNull();

    rerender(<GoalNotifications events={[...initial, goalState(3, "blocked", "G-3")]} onOpen={() => {}} />);
    expect(screen.getByText("Goal G-3 blocked")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss Goal G-3 blocked" }));
    expect(screen.queryByText("Goal G-3 blocked")).toBeNull();
  });
});
