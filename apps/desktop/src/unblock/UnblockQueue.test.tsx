// N25 / audit 4.4: the unblock-me queue. Per item kind, the empty state, an older NEXUS answering null, and the
// two-step confirmation every mutating action needs (no call before the owner confirms).
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { GateWaiting, OwnerAlert, ProviderHold } from "../api/bridge";
import type { Goal, GoalCriterion, PendingDevice, Snapshot, TaskView } from "../api/types";
import { UNBLOCK_EMPTY, UNBLOCK_OLDER, UnblockQueue } from "./UnblockQueue";

const PROJECT = "demo";

function snapshotWith(tasks: TaskView[]): Snapshot {
  return {
    api_version: 1,
    project_id: PROJECT,
    generated_at_utc: "2026-12-11T00:00:00Z",
    supervisor: { running: true, pid: 1, last_tick: null, paused: false, stop_requested: false, runtime: null },
    tasks,
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: null,
    drift: null,
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: null, architect_model: null, max_workers: null, auto_architect: null, source: "test",
    },
  };
}

function task(id: string, state: string, extras: Record<string, unknown> = {}): TaskView {
  return {
    id, state, attempts: 0, branch: null, base: null, worktree: null, depends_on: [], priority: 50,
    model: null, session_id: null, started: null, write_scope: null, ...extras,
  } as TaskView;
}

function criterion(over: Partial<GoalCriterion> = {}): GoalCriterion {
  return {
    criterion_id: "C-1", goal_id: "G-1", kind: "owner_review", spec: { question: "Ship it?" },
    state: "pending", evidence: null, evaluated_utc: null, ...over,
  };
}

function goal(over: Partial<Goal> = {}): Goal {
  return {
    goal_id: "G-1", parent_id: null, level: "project", title: "Ship the release", outcome: "",
    state: "active", priority: 50, responsible: "principal", spec: {}, limits: {}, created_by: "owner",
    created_utc: "2026-12-10T00:00:00Z", updated_utc: "2026-12-10T00:00:00Z", completed_utc: null,
    blocked_reason: null, version: 1, criteria: [], depends_on: [], ...over,
  };
}

/** A bridge whose nullable reads answer "empty" unless overridden; null means an older NEXUS. */
function bridgeWith(over: {
  alerts?: OwnerAlert[] | null;
  holds?: ProviderHold[] | null;
  gates?: GateWaiting[] | null;
  goals?: Goal[];
  devices?: PendingDevice[];
} = {}): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    alertsInfo: over.alerts === null ? null : { alerts: over.alerts ?? [] },
    providerHoldsInfo: over.holds === null ? null : { holds: over.holds ?? [] },
    gatesInfo: over.gates === null ? null : { waiting: over.gates ?? [] },
    goals: { [PROJECT]: { goals: over.goals ?? [], schema: "v4" } },
    remotePending: over.devices ?? [],
  });
}

function show(bridge: FakeBridge, tasks: TaskView[] = []) {
  const onOpen = vi.fn();
  render(<UnblockQueue bridge={bridge} projectId={PROJECT} snapshot={snapshotWith(tasks)} onOpen={onOpen} />);
  return onOpen;
}

afterEach(cleanup);

describe("UnblockQueue", () => {
  it("says nothing is waiting when every check is empty", async () => {
    const { container } = render(
      <UnblockQueue bridge={bridgeWith()} projectId={PROJECT} snapshot={snapshotWith([])} onOpen={vi.fn()} />,
    );
    expect(await screen.findByText(UNBLOCK_EMPTY)).toBeTruthy();
    expect(container.querySelector(".unblock-item")).toBeNull();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("is calm when an older NEXUS cannot answer the checks", async () => {
    render(
      <UnblockQueue bridge={bridgeWith({ alerts: null, holds: null, gates: null })} projectId={PROJECT}
                    snapshot={snapshotWith([])} onOpen={vi.fn()} />,
    );
    expect(await screen.findByText(UNBLOCK_OLDER)).toBeTruthy();
    expect(screen.queryByText(UNBLOCK_EMPTY)).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("lists an active alert and opens the overview", async () => {
    const onOpen = show(bridgeWith({ alerts: [{ id: "ALT-1", message: "A key must be replaced", since: null }] }));
    expect(await screen.findByText("A key must be replaced")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Open" }));
    expect(onOpen).toHaveBeenCalledWith("mission");
  });

  it("resumes a topped-up provider only after confirmation", async () => {
    const bridge = bridgeWith({
      holds: [{ provider: "deepseek", label: "DeepSeek", message: "DeepSeek is out of credit" }],
    });
    show(bridge);
    expect(await screen.findByText("DeepSeek is out of credit")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "I topped up" }));
    expect(bridge.controls).toEqual([]); // the first click only asks
    expect(screen.getByText(/Resume DeepSeek now that you have topped up/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Confirm: I topped up" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["provider_resume_deepseek"]));
    await waitFor(() => expect(screen.queryByText("DeepSeek is out of credit")).toBeNull());
  });

  it("runs a CPU-blocked gate anyway only after confirmation", async () => {
    const bridge = bridgeWith({
      gates: [{
        who: "gate run demo", kind: "cpu", reason: "the host CPU is 91% busy (limit 60%)", head: "abc",
        since: "2026-12-11T00:00:00Z", waited_min: 7.4, max_wait_min: 30, can_run_anyway: true,
      }],
    });
    show(bridge);
    expect(await screen.findByText("gate waiting: CPU busy, 7 min")).toBeTruthy();
    expect(screen.getByText(/the host CPU is 91% busy/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Run anyway" }));
    expect(bridge.controls).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Confirm: run anyway" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["gate_run_anyway"]));
    await waitFor(() => expect(screen.queryByText(/gate waiting/)).toBeNull());
  });

  it("lists parked and held tasks with a plain reason and opens the plan", async () => {
    const onOpen = show(bridgeWith(), [
      task("T-1", "PARKED"),
      task("T-2", "HOLD", { plan_hold: "M-1" }),
      task("T-3", "HOLD", { hold_reason: "out_of_credit:deepseek" }),
      task("T-4", "MERGED"),
    ]);
    expect(await screen.findByText("A task is parked")).toBeTruthy();
    expect(screen.getAllByText("A task is on hold")).toHaveLength(2);
    expect(screen.getByText("Waiting for you to approve its plan.")).toBeTruthy();
    expect(screen.getByText("Waiting for provider credit.")).toBeTruthy();

    fireEvent.click(screen.getAllByRole("button", { name: "Open" })[0]);
    expect(onOpen).toHaveBeenCalledWith("plan");
  });

  it("lists a goal whose owner review is pending and opens the principal", async () => {
    const onOpen = show(bridgeWith({ goals: [goal({ criteria: [criterion()] })] }));
    expect(await screen.findByText("Ship the release is waiting for your review")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Open" }));
    expect(onOpen).toHaveBeenCalledWith("principal");
  });

  it("confirms a pending phone in two steps with the code its screen shows", async () => {
    const device: PendingDevice = {
      device_id: "dev-0123456789", name: "Pixel", projects: [PROJECT], redeemed_utc: null,
      confirmation_code: "123456",
    };
    const bridge = bridgeWith({ devices: [device] });
    show(bridge);
    expect(await screen.findByText("Pixel wants to connect")).toBeTruthy();
    expect(screen.getByText("Code on its screen: 123456")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Confirm phone" }));
    expect(bridge.remoteConfirms).toEqual([]);
    const question = screen.getByText(/Compare the code on its screen: 123456/);
    expect(question).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Yes, confirm" }));
    await waitFor(() => expect(bridge.remoteConfirms).toEqual([
      { deviceId: "dev-0123456789", code: "123456" },
    ]));
    await waitFor(() => expect(screen.queryByText("Pixel wants to connect")).toBeNull());
    expect(screen.getByText("Pixel is confirmed")).toBeTruthy();
  });

  it("shows one row per waiting item and a count", async () => {
    show(bridgeWith({
      alerts: [{ id: "ALT-1", message: "An alert", since: null }],
      holds: [{ provider: "deepseek", label: "DeepSeek" }],
      gates: [{
        who: "gate", kind: "lane", reason: "another run holds the lane", head: null, since: null,
        waited_min: 1, max_wait_min: 30, can_run_anyway: false,
      }],
    }), [task("T-1", "PARKED")]);
    expect(await screen.findByText("An alert")).toBeTruthy();
    expect(screen.getByText("DeepSeek is out of credit")).toBeTruthy();
    expect(screen.getByText("A task is parked")).toBeTruthy();
    // A lane wait has no owner action, so it is not shown as a row.
    expect(screen.queryByText(/heavy lane busy/)).toBeNull();
    const list = screen.getByRole("list", { name: "Waiting on you" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByText("3")).toBeTruthy();
  });
});
