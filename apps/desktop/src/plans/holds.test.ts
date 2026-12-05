import { describe, expect, it } from "vitest";
import type { DccEvent, TaskView } from "../api/types";
import { isPlanHeld, PLAN_HELD_LABEL, planHolds } from "./holds";

let counter = 0;

function ev(kind: string, payload: unknown, over: Partial<DccEvent> = {}): DccEvent {
  const seq = over.seq ?? ++counter;
  if (seq > counter) counter = seq;
  const stamp = `2026-12-05T16:${String(Math.floor(seq / 60) % 60).padStart(2, "0")}:${String(
    seq % 60,
  ).padStart(2, "0")}Z`;
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: stamp,
    recorded_at_utc: stamp,
    project_id: "P",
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
    payload: payload as Record<string, unknown>,
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

function opened(messageId: string, over: Partial<DccEvent> = {}): DccEvent {
  return ev("legacy.plan_hold_opened", { message_id: messageId }, over);
}

function released(messageId: string, list: string, over: Partial<DccEvent> = {}): DccEvent {
  return ev("legacy.plan_hold_released", { message_id: messageId, released: list }, over);
}

function created(taskId: string, state: string, over: Partial<DccEvent> = {}): DccEvent {
  return ev("task.created", { state }, { task_id: taskId, ...over });
}

function task(id: string, state: string): TaskView {
  return {
    id,
    state,
    attempts: 0,
    branch: null,
    base: null,
    worktree: null,
    depends_on: [],
    priority: 50,
    model: null,
    session_id: null,
    started: null,
    write_scope: null,
  };
}

function withPlanHold(t: TaskView, planHold: unknown): TaskView {
  return { ...t, plan_hold: planHold } as unknown as TaskView;
}

describe("planHolds", () => {
  it("returns an empty, complete state when there are no plan events", () => {
    const state = planHolds([], [task("T1", "READY")]);

    expect(state.open).toEqual([]);
    expect(state.released).toEqual([]);
    expect(state.heldFor).toEqual({});
    expect(state.releasedBy).toEqual({});
    expect(state.windowComplete).toBe(true);
    expect(isPlanHeld(state, "T1")).toBe(false);
    expect(PLAN_HELD_LABEL).toBe("held for plan approval");
  });

  it("attributes the HOLD tasks created while a plan is open", () => {
    const hold = opened("M1");
    const events = [hold, created("T2", "HOLD"), created("T1", "HOLD")];

    const state = planHolds(events, [task("T1", "HOLD"), task("T2", "HOLD")]);

    expect(state.open).toHaveLength(1);
    expect(state.open[0].messageId).toBe("M1");
    expect(state.open[0].openedSeq).toBe(hold.seq);
    expect(state.open[0].openedUtc).toBe(hold.observed_at_utc);
    expect(state.open[0].heldTaskIds).toEqual(["T1", "T2"]);
    expect(state.heldFor).toEqual({ T1: "M1", T2: "M1" });
    expect(isPlanHeld(state, "T1")).toBe(true);
    expect(isPlanHeld(state, "T2")).toBe(true);
    expect(isPlanHeld(state, "T3")).toBe(false);
    expect(state.windowComplete).toBe(true);
  });

  it("does not attribute a HOLD created before the hold or a non-HOLD created during it", () => {
    const events = [
      created("T-before", "HOLD"),
      opened("M1"),
      created("T-ready", "READY"),
      created("T-during", "HOLD"),
    ];

    const state = planHolds(events, [
      task("T-before", "HOLD"),
      task("T-ready", "READY"),
      task("T-during", "HOLD"),
    ]);

    expect(state.heldFor).toEqual({ "T-during": "M1" });
    expect(state.open[0].heldTaskIds).toEqual(["T-during"]);
    expect(isPlanHeld(state, "T-before")).toBe(false);
    expect(isPlanHeld(state, "T-ready")).toBe(false);
  });

  it("attributes a task created after two opens to the most recently opened hold", () => {
    const events = [opened("H1"), opened("H2"), created("T1", "HOLD")];

    const state = planHolds(events, [task("T1", "HOLD")]);

    expect(state.open.map((hold) => hold.messageId)).toEqual(["H1", "H2"]);
    expect(state.open[1].heldTaskIds).toEqual(["T1"]);
    expect(state.open[0].heldTaskIds).toEqual([]);
    expect(state.heldFor).toEqual({ T1: "H2" });
  });

  it("keeps the first open when the same hold is opened again", () => {
    const first = opened("M1");
    const second = opened("M1");

    const state = planHolds([first, second], []);

    expect(state.open).toHaveLength(1);
    expect(state.open[0].openedSeq).toBe(first.seq);
    expect(state.open[0].openedUtc).toBe(first.observed_at_utc);
  });

  it("closes a released hold, parses its tasks and fills releasedBy", () => {
    const events = [opened("M1"), created("T1", "HOLD"), created("T2", "HOLD")];
    const release = released("M1", "T2, T1 ,,");
    events.push(release);

    const state = planHolds(events, [task("T1", "READY"), task("T2", "READY")]);

    expect(state.open).toEqual([]);
    expect(state.released).toHaveLength(1);
    expect(state.released[0].messageId).toBe("M1");
    expect(state.released[0].releasedSeq).toBe(release.seq);
    expect(state.released[0].releasedUtc).toBe(release.observed_at_utc);
    expect(state.released[0].releasedTaskIds).toEqual(["T2", "T1"]);
    expect(state.releasedBy).toEqual({ T1: "M1", T2: "M1" });
    expect(state.heldFor).toEqual({});
    expect(isPlanHeld(state, "T1")).toBe(false);
    expect(state.windowComplete).toBe(true);
  });

  it('treats released: "" as an empty release list', () => {
    const events = [opened("M1"), created("T1", "HOLD"), released("M1", "")];

    const state = planHolds(events, [task("T1", "READY")]);

    expect(state.open).toEqual([]);
    expect(state.released[0].releasedTaskIds).toEqual([]);
    expect(state.releasedBy).toEqual({});
    expect(state.heldFor).toEqual({});
  });

  it("drops an attributed task whose snapshot state is no longer HOLD", () => {
    const events = [opened("M1"), created("T1", "HOLD"), created("T2", "HOLD")];

    const state = planHolds(events, [task("T1", "CANCELLED"), task("T2", "HOLD")]);

    expect(state.heldFor).toEqual({ T2: "M1" });
    expect(state.open[0].heldTaskIds).toEqual(["T2"]);
    expect(isPlanHeld(state, "T1")).toBe(false);
  });

  it("marks the window incomplete for a release of a hold never opened in it", () => {
    const state = planHolds([released("M-missing", "T9")], []);

    expect(state.windowComplete).toBe(false);
    expect(state.open).toEqual([]);
    expect(state.released).toHaveLength(1);
    expect(state.released[0].messageId).toBe("M-missing");
    expect(state.released[0].releasedTaskIds).toEqual(["T9"]);
    expect(state.releasedBy).toEqual({ T9: "M-missing" });
  });

  it("adds a synthetic open hold for a snapshot plan_hold not opened in the window", () => {
    const state = planHolds([], [withPlanHold(task("T1", "HOLD"), "M-offwindow")]);

    expect(state.windowComplete).toBe(false);
    expect(state.open).toEqual([
      { messageId: "M-offwindow", openedSeq: -1, openedUtc: "", heldTaskIds: ["T1"] },
    ]);
    expect(state.heldFor).toEqual({ T1: "M-offwindow" });
    expect(isPlanHeld(state, "T1")).toBe(true);
  });

  it("lets the snapshot plan_hold override event attribution", () => {
    const events = [opened("H1"), created("T1", "HOLD"), opened("H2")];

    const state = planHolds(events, [withPlanHold(task("T1", "HOLD"), "H2")]);

    expect(state.heldFor).toEqual({ T1: "H2" });
    expect(state.open.map((hold) => hold.messageId)).toEqual(["H1", "H2"]);
    expect(state.open[0].heldTaskIds).toEqual([]);
    expect(state.open[1].heldTaskIds).toEqual(["T1"]);
    expect(state.windowComplete).toBe(true);
  });

  it("skips malformed payloads without throwing", () => {
    const events = [
      ev("legacy.plan_hold_opened", {}),
      ev("legacy.plan_hold_opened", { message_id: 7 }),
      ev("legacy.plan_hold_opened", null),
      ev("legacy.plan_hold_released", {}),
      ev("legacy.plan_hold_released", { message_id: null }),
      ev("task.created", { state: "HOLD" }),
      opened("M1"),
      created("T1", "HOLD"),
      ev("task.created", { state: "HOLD" }, { task_id: 99 as unknown as string }),
    ];

    const state = planHolds(events, [task("T1", "HOLD")]);

    expect(state.open).toHaveLength(1);
    expect(state.open[0].messageId).toBe("M1");
    expect(state.heldFor).toEqual({ T1: "M1" });
    expect(state.released).toEqual([]);
    expect(state.windowComplete).toBe(true);
  });

  it("treats a non-string released list as empty", () => {
    const events = [opened("M1"), created("T1", "HOLD")];
    events.push(ev("legacy.plan_hold_released", { message_id: "M1", released: 5 }));

    const state = planHolds(events, [task("T1", "READY")]);

    expect(state.open).toEqual([]);
    expect(state.released[0].releasedTaskIds).toEqual([]);
    expect(state.releasedBy).toEqual({});
    expect(state.windowComplete).toBe(true);
  });

  it("lists at most five releases, newest first", () => {
    const events: DccEvent[] = [];
    for (let i = 1; i <= 7; i += 1) {
      events.push(opened(`M${i}`));
      events.push(released(`M${i}`, ""));
    }

    const state = planHolds(events, []);

    expect(state.released).toHaveLength(5);
    expect(state.released.map((plan) => plan.messageId)).toEqual(["M7", "M6", "M5", "M4", "M3"]);
  });
});
