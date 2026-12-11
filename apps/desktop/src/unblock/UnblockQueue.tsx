// N25 / audit 4.4: one list of everything waiting on the owner, each row with exactly one action. Reads only the
// contracts that already exist on `Bridge`: alerts, provider holds, waiting gates, goals and pending phones. Tasks
// come from the snapshot the view already holds. An older NEXUS that answers null is said calmly, never as an error.
// Mutating actions (resume a provider, run a gate anyway, confirm a phone) are always two steps.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { AlertsInfo, Bridge, ControlAction, GateWaiting, GatesInfo, OwnerAlert, ProviderHold,
  ProviderHoldsInfo } from "../api/bridge";
import type { Goal, GoalsInfo, PendingDevice, Snapshot, TaskView } from "../api/types";
import { gateLabel } from "../shell/GateBanner";
import "./UnblockQueue.css";

/** The app sections this queue can open. These are `SectionId` values; the principal wires `onOpen`. */
export type UnblockSection = "mission" | "plan" | "principal" | "quality" | "connections";

export const UNBLOCK_EMPTY = "Nothing is waiting for you";
export const UNBLOCK_OLDER = "Some checks need a newer NEXUS";
export const UNBLOCK_FAILED = "Some checks could not run just now";
export const UNBLOCK_POLL_MS = 10000;

/** Providers with a resume action in the launcher (the same one the credit banner uses). */
const RESUME: Record<string, ControlAction> = { deepseek: "provider_resume_deepseek" };

type ItemKind = "alert" | "provider" | "gate" | "task" | "approval" | "device";

type QueueAction =
  | { type: "open"; label: string; section: UnblockSection }
  | { type: "control"; label: string; action: ControlAction; question: string; confirm: string }
  | { type: "device"; label: string; device: PendingDevice; question: string; confirm: string };

interface QueueItem {
  key: string;
  kind: ItemKind;
  title: string;
  detail: string | null;
  action: QueueAction;
}

type ReadResult<T> = { ok: true; value: T } | { ok: false };

async function read<T>(fn: () => Promise<T>): Promise<ReadResult<T>> {
  try {
    return { ok: true, value: await fn() };
  } catch {
    return { ok: false };
  }
}

/** A task's optional server facts (the snapshot carries them when the server knows them). */
type TaskExtras = TaskView & { hold_reason?: unknown; plan_hold?: unknown };

function taskDetail(task: TaskView): string | null {
  const extras = task as TaskExtras;
  if (typeof extras.plan_hold === "string" && extras.plan_hold.trim() !== "") {
    return "Waiting for you to approve its plan.";
  }
  const reason = typeof extras.hold_reason === "string" ? extras.hold_reason.trim() : "";
  if (reason.startsWith("out_of_credit:")) return "Waiting for provider credit.";
  return null;
}

function taskTitle(task: TaskView): string {
  return task.state === "HOLD" ? "A task is on hold" : "A task is parked";
}

function providerLabel(hold: ProviderHold): string {
  return hold.label?.trim() || hold.provider || "A provider";
}

function deviceName(device: PendingDevice): string {
  const name = device.name?.trim();
  return name ? name : "A phone";
}

function goalNeedsReview(goal: Goal): boolean {
  if (goal.state === "complete" || goal.state === "cancelled") return false;
  return (goal.criteria ?? []).some((criterion) => criterion.kind === "owner_review" && criterion.state === "pending");
}

function goalTitle(goal: Goal): string {
  const title = goal.title?.trim();
  return title ? `${title} is waiting for your review` : "A goal is waiting for your review";
}

function buildItems(
  alerts: OwnerAlert[],
  holds: ProviderHold[],
  gates: GateWaiting[],
  goals: Goal[],
  devices: PendingDevice[],
  tasks: TaskView[],
): QueueItem[] {
  const items: QueueItem[] = [];

  for (const alert of alerts) {
    items.push({
      key: `alert:${alert.id}`,
      kind: "alert",
      title: alert.message?.trim() || "An alert needs your attention",
      detail: null,
      action: { type: "open", label: "Open", section: "mission" },
    });
  }

  for (const hold of holds) {
    const label = providerLabel(hold);
    const control = RESUME[hold.provider];
    items.push({
      key: `provider:${hold.provider}`,
      kind: "provider",
      title: hold.message?.trim() || `${label} is out of credit`,
      detail: "Top up, then resume it. Other providers keep working.",
      action: control
        ? { type: "control", label: "I topped up", action: control,
            question: `Resume ${label} now that you have topped up?`, confirm: "Confirm: I topped up" }
        : { type: "open", label: "Open", section: "connections" },
    });
  }

  for (const gate of gates) {
    if (gate.kind !== "cpu") continue;
    items.push({
      key: `gate:${gate.who}`,
      kind: "gate",
      title: gateLabel(gate),
      detail: gate.reason,
      action: gate.can_run_anyway
        ? { type: "control", label: "Run anyway", action: "gate_run_anyway",
            question: "Run this test now, even though the CPU is busy?", confirm: "Confirm: run anyway" }
        : { type: "open", label: "Open", section: "quality" },
    });
  }

  for (const task of tasks) {
    if (task.state !== "PARKED" && task.state !== "HOLD") continue;
    items.push({
      key: `task:${task.id}`,
      kind: "task",
      title: taskTitle(task),
      detail: taskDetail(task),
      action: { type: "open", label: "Open", section: "plan" },
    });
  }

  for (const goal of goals) {
    if (!goalNeedsReview(goal)) continue;
    items.push({
      key: `approval:${goal.goal_id}`,
      kind: "approval",
      title: goalTitle(goal),
      detail: "A goal has a review step that needs you.",
      action: { type: "open", label: "Open", section: "principal" },
    });
  }

  for (const device of devices) {
    const name = deviceName(device);
    items.push({
      key: `device:${device.device_id}`,
      kind: "device",
      title: `${name} wants to connect`,
      detail: `Code on its screen: ${device.confirmation_code}`,
      action: { type: "device", label: "Confirm phone", device,
        question: `Confirm ${name}? Compare the code on its screen: ${device.confirmation_code}.`,
        confirm: "Yes, confirm" },
    });
  }

  return items;
}

export function UnblockQueue({ bridge, projectId, snapshot, onOpen }: {
  bridge: Bridge;
  projectId: string;
  snapshot: Snapshot;
  onOpen: (section: UnblockSection) => void;
}): JSX.Element {
  const [alertsInfo, setAlertsInfo] = useState<AlertsInfo | null | undefined>(undefined);
  const [holdsInfo, setHoldsInfo] = useState<ProviderHoldsInfo | null | undefined>(undefined);
  const [gatesInfo, setGatesInfo] = useState<GatesInfo | null | undefined>(undefined);
  const [goalsInfo, setGoalsInfo] = useState<GoalsInfo | undefined>(undefined);
  const [devices, setDevices] = useState<PendingDevice[] | undefined>(undefined);
  const [loaded, setLoaded] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [confirmedDevice, setConfirmedDevice] = useState<string | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const refresh = useCallback(async () => {
    const [alerts, holds, gates, goals, phones] = await Promise.all([
      read(() => bridge.alerts()),
      read(() => bridge.providerHolds()),
      read(() => bridge.gates()),
      read(() => bridge.goals(projectId)),
      read(() => bridge.remotePending()),
    ]);
    if (!mounted.current) return;
    if (alerts.ok) setAlertsInfo(alerts.value);
    if (holds.ok) setHoldsInfo(holds.value);
    if (gates.ok) setGatesInfo(gates.value);
    if (goals.ok) setGoalsInfo(goals.value);
    if (phones.ok) setDevices(phones.value);
    setLoaded(true);
  }, [bridge, projectId]);

  useEffect(() => {
    void refresh();
    const id = setInterval(() => void refresh(), UNBLOCK_POLL_MS);
    return () => clearInterval(id);
  }, [refresh]);

  const items = buildItems(
    alertsInfo?.alerts ?? [],
    holdsInfo?.holds ?? [],
    gatesInfo?.waiting ?? [],
    goalsInfo?.goals ?? [],
    devices ?? [],
    snapshot.tasks ?? [],
  );

  const olderApi = alertsInfo === null || holdsInfo === null || gatesInfo === null;
  const failed = alertsInfo === undefined || holdsInfo === undefined || gatesInfo === undefined
    || goalsInfo === undefined || devices === undefined;
  const notice = olderApi ? UNBLOCK_OLDER : failed ? UNBLOCK_FAILED : null;

  async function run(item: QueueItem) {
    if (item.action.type === "open") {
      onOpen(item.action.section);
      return;
    }
    if (confirming !== item.key) {
      setConfirming(item.key);
      setProblem(null);
      return;
    }
    setBusy(item.key);
    setProblem(null);
    try {
      if (item.action.type === "control") {
        await bridge.control(item.action.action);
      } else {
        const result = await bridge.remoteConfirm(item.action.device.device_id,
          item.action.device.confirmation_code);
        if (result.outcome === "confirmed") {
          setConfirmedDevice(deviceName(item.action.device));
        } else if (result.outcome === "mismatch") {
          setProblem("That did not match. Compare the code on the phone and try again.");
        } else if (result.outcome === "rate_limited") {
          setProblem("Too many attempts just now. Try again in a moment.");
        } else {
          setProblem("Could not confirm the phone just now.");
        }
      }
      if (!mounted.current) return;
      setConfirming(null);
      await refresh();
    } catch {
      if (mounted.current) setProblem("That did not work just now.");
    } finally {
      if (mounted.current) setBusy(null);
    }
  }

  return (
    <section className="unblock-queue card" aria-label="Waiting on you">
      <div className="card-head">
        <div>
          <h2 className="card-title">Waiting on you</h2>
          <div className="card-sub">Everything that needs the owner, each with one action.</div>
        </div>
        {items.length > 0 && <span className="count-chip tone-amber">{items.length}</span>}
      </div>

      {!loaded ? (
        <p className="unblock-state muted">Checking what needs you…</p>
      ) : items.length === 0 ? (
        notice ? <p className="unblock-state muted">{notice}</p> : <p className="unblock-state">{UNBLOCK_EMPTY}</p>
      ) : (
        <ul className="unblock-list" aria-label="Waiting on you">
          {items.map((item) => {
            const open = confirming === item.key;
            return (
              <li key={item.key} className="unblock-item" data-kind={item.kind}>
                <div className="unblock-item-main">
                  <div className="unblock-item-title">{item.title}</div>
                  {item.detail && <div className="unblock-item-detail muted">{item.detail}</div>}
                </div>
                <div className="unblock-item-actions">
                  {open && item.action.type !== "open" && (
                    <p className="unblock-item-question">{item.action.question}</p>
                  )}
                  {open ? (
                    <>
                      <button className="btn primary" onClick={() => void run(item)}
                              disabled={busy !== null} autoFocus>
                        {busy === item.key ? "Working…"
                          : item.action.type === "open" ? "Open" : item.action.confirm}
                      </button>
                      <button className="btn ghost" onClick={() => setConfirming(null)}
                              disabled={busy !== null}>Cancel</button>
                    </>
                  ) : (
                    <button className="btn" onClick={() => void run(item)} disabled={busy !== null}>
                      {item.action.label}
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {loaded && items.length > 0 && notice && <p className="unblock-state muted">{notice}</p>}
      {confirmedDevice && <p className="unblock-state" role="status">{confirmedDevice} is confirmed</p>}
      {problem && <p className="unblock-state muted" role="status">{problem}</p>}
    </section>
  );
}
