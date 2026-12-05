// Plan-hold model (D66). Pure derivation from the retained event window plus the snapshot: no React, no DOM,
// no I/O. Backend facts mirrored here (read-only):
//   src/command_center/orch.py  open_plan_hold / release_plan_hold / add_task / _legacy_event / registry_events
//   src/command_center/api.py   snapshot
// How the evidence reaches the desktop: legacy events are mirrored as kind `legacy.<name>` with task_id null for
// the OWNER pseudo-task, so a plan is opened by `legacy.plan_hold_opened` ({message_id}) and closed by
// `legacy.plan_hold_released` ({message_id, released: "A,B"}), and a task registered while a hold is open is a
// `task.created` with payload.state "HOLD". The server attributes such a task to the most recently opened hold
// that is still open (add_task), which is the open hold with the greatest openedSeq here.
//
// Truth rule: when the loaded window cannot explain a release or a plan_hold, windowComplete becomes false and
// callers must say "unknown" rather than pretend the evidence is complete.
import type { DccEvent, TaskView } from "../api/types";

export interface PlanHold {
  messageId: string;
  openedSeq: number;
  openedUtc: string; // observed_at_utc of the opened event
  heldTaskIds: string[]; // tasks attributed to this hold that are still HOLD in the snapshot, sorted
}

export interface ReleasedPlan {
  messageId: string;
  releasedSeq: number;
  releasedUtc: string;
  releasedTaskIds: string[];
}

export interface PlanHoldState {
  open: PlanHold[]; // oldest first
  released: ReleasedPlan[]; // newest first, at most 5
  heldFor: Record<string, string>; // taskId -> messageId, only tasks currently HOLD and attributed
  releasedBy: Record<string, string>; // taskId -> messageId for tasks released by an approval in the window
  // false when a release or a plan_hold task refers to a hold not opened in the window
  windowComplete: boolean;
}

export const PLAN_HELD_LABEL = "held for plan approval";

const OPENED_KIND = "legacy.plan_hold_opened";
const RELEASED_KIND = "legacy.plan_hold_released";
const CREATED_KIND = "task.created";
const HOLD_STATE = "HOLD";
const MAX_RELEASED = 5;

function payloadOf(event: DccEvent): Record<string, unknown> | null {
  const payload = event?.payload;
  return payload && typeof payload === "object" ? (payload as Record<string, unknown>) : null;
}

function seqOf(event: DccEvent): number {
  return typeof event?.seq === "number" && Number.isFinite(event.seq) ? event.seq : 0;
}

function utcOf(event: DccEvent): string {
  return typeof event?.observed_at_utc === "string" ? event.observed_at_utc : "";
}

function nonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value !== "";
}

/**
 * Derive the open/released plan holds from the event window and the task snapshot. Events are walked in `seq`
 * order and every kind other than the three plan-hold/task-created kinds is ignored. Malformed payloads are
 * skipped, never thrown on.
 */
export function planHolds(events: DccEvent[], tasks: TaskView[]): PlanHoldState {
  const ordered = (Array.isArray(events) ? events : [])
    .filter((event): event is DccEvent => !!event && typeof event === "object")
    .slice()
    .sort((a, b) => seqOf(a) - seqOf(b));

  /** Every message id that was opened in the window, whether or not it is still open. */
  const openedInWindow = new Set<string>();
  /** Currently open holds, keyed by message id. */
  const openById = new Map<string, PlanHold>();
  const releaseEvents: ReleasedPlan[] = [];
  /** Event attribution: a HOLD task.created while a hold was open -> that hold. */
  const attribution = new Map<string, string>();
  const releasedBy: Record<string, string> = {};
  let windowComplete = true;

  const latestOpen = (): PlanHold | null => {
    let best: PlanHold | null = null;
    for (const hold of openById.values()) {
      if (!best || hold.openedSeq > best.openedSeq) best = hold;
    }
    return best;
  };

  for (const event of ordered) {
    if (event.kind === OPENED_KIND) {
      const payload = payloadOf(event);
      const messageId = payload?.message_id;
      if (!nonEmptyString(messageId)) continue; // malformed: skip, never throw
      openedInWindow.add(messageId);
      if (openById.has(messageId)) continue; // re-opening an open id keeps the first
      openById.set(messageId, {
        messageId,
        openedSeq: seqOf(event),
        openedUtc: utcOf(event),
        heldTaskIds: [],
      });
    } else if (event.kind === RELEASED_KIND) {
      const payload = payloadOf(event);
      const messageId = payload?.message_id;
      if (!nonEmptyString(messageId)) continue;
      if (!openedInWindow.has(messageId)) windowComplete = false;
      openById.delete(messageId);
      const rawReleased = typeof payload?.released === "string" ? payload.released : "";
      const releasedTaskIds = rawReleased
        .split(",")
        .map((taskId) => taskId.trim())
        .filter((taskId) => taskId.length > 0);
      releaseEvents.push({
        messageId,
        releasedSeq: seqOf(event),
        releasedUtc: utcOf(event),
        releasedTaskIds,
      });
      for (const taskId of releasedTaskIds) releasedBy[taskId] = messageId;
    } else if (event.kind === CREATED_KIND) {
      const payload = payloadOf(event);
      if (!payload) continue;
      const taskId = event.task_id;
      if (!nonEmptyString(taskId)) continue;
      if (payload.state !== HOLD_STATE) continue; // a non-HOLD creation is never attributed (D26)
      const hold = latestOpen();
      if (!hold) continue;
      attribution.set(taskId, hold.messageId);
    }
  }

  // The snapshot's plan_hold field (not in types.ts today) is server truth and wins over event attribution.
  const snapshotState = new Map<string, string>();
  for (const task of Array.isArray(tasks) ? tasks : []) {
    if (!task || typeof task.id !== "string") continue;
    snapshotState.set(task.id, typeof task.state === "string" ? task.state : "");
    const planHold = (task as TaskView & { plan_hold?: unknown }).plan_hold;
    if (!nonEmptyString(planHold)) continue;
    attribution.set(task.id, planHold);
    if (openById.has(planHold)) continue;
    if (!openedInWindow.has(planHold)) {
      // The server says this task belongs to a hold whose opened event is outside the window.
      windowComplete = false;
      openById.set(planHold, {
        messageId: planHold,
        openedSeq: -1,
        openedUtc: "",
        heldTaskIds: [],
      });
    } else {
      // Opened and released inside the window, yet the snapshot still claims a hold: evidence conflicts.
      windowComplete = false;
    }
  }

  // Final attribution: only tasks that are still HOLD in the snapshot, and a release outranks an attribution.
  const heldFor: Record<string, string> = {};
  const heldByHold = new Map<string, string[]>();
  for (const [taskId, messageId] of attribution) {
    if (Object.prototype.hasOwnProperty.call(releasedBy, taskId)) continue;
    if (snapshotState.get(taskId) !== HOLD_STATE) continue;
    heldFor[taskId] = messageId;
    const list = heldByHold.get(messageId) ?? [];
    list.push(taskId);
    heldByHold.set(messageId, list);
  }

  const open = [...openById.values()]
    .map((hold) => ({
      ...hold,
      heldTaskIds: [...(heldByHold.get(hold.messageId) ?? [])].sort(),
    }))
    .sort((a, b) =>
      a.openedSeq !== b.openedSeq
        ? a.openedSeq - b.openedSeq
        : a.messageId < b.messageId
          ? -1
          : a.messageId > b.messageId
            ? 1
            : 0,
    );

  const released = [...releaseEvents]
    .sort((a, b) => b.releasedSeq - a.releasedSeq)
    .slice(0, MAX_RELEASED)
    .map((plan) => ({ ...plan, releasedTaskIds: [...plan.releasedTaskIds] }));

  return { open, released, heldFor, releasedBy, windowComplete };
}

/** True when the derivation says this task is held for a plan approval. Never guesses. */
export function isPlanHeld(state: PlanHoldState, taskId: string): boolean {
  return (
    !!state &&
    typeof taskId === "string" &&
    Object.prototype.hasOwnProperty.call(state.heldFor, taskId)
  );
}
