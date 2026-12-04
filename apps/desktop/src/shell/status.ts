// Operational status (SIGNAL_2.md §4): one human statement of what the operation is doing right now, derived only
// from the API's reachability and the project snapshot. Pure; the pill and the palette both use it.
import type { Snapshot } from "../api/types";

export type OpTone = "blue" | "violet" | "emerald" | "amber" | "rose" | "slate";

export interface OpStatus {
  key: "api_unreachable" | "loading" | "auth_hold" | "offline" | "paused" | "developing" | "principal" | "idle" | "stopping";
  label: string;
  detail: string;
  tone: OpTone;
  /** true while agents are visibly working: drives the active/idle adaptation of Mission Control. */
  active: boolean;
}

export function principalWorking(snap: Snapshot | null): boolean {
  return !!snap?.lease && snap.lease.holder.startsWith("headless-runner");
}

export function operationalStatus(apiReachable: boolean | null, snap: Snapshot | null): OpStatus {
  if (apiReachable === false) return { key: "api_unreachable", label: "API unreachable", detail: "The desktop cannot read the local API", tone: "rose", active: false };
  if (!snap) return { key: "loading", label: "Connecting", detail: "Reading the project state", tone: "slate", active: false };
  const workers = snap.tasks.filter((t) => t.state === "RUNNING").length;
  const principal = principalWorking(snap);
  if (snap.auth_hold) return { key: "auth_hold", label: "Auth hold", detail: "Principal activations halted", tone: "rose", active: workers > 0 };
  if (!snap.supervisor.running) {
    return { key: "offline", label: "Supervisor offline", detail: workers ? `${workers} task${workers === 1 ? "" : "s"} recorded as running` : "Nothing is dispatched", tone: "amber", active: false };
  }
  if (snap.supervisor.stop_requested) return { key: "stopping", label: "Stopping", detail: "Supervisor stops after this tick", tone: "amber", active: workers > 0 || principal };
  if (snap.supervisor.paused) {
    return { key: "paused", label: "Paused", detail: workers ? `${workers} running, no new dispatch` : "No new dispatch", tone: "amber", active: workers > 0 || principal };
  }
  if (workers > 0) {
    return { key: "developing", label: `Developing · ${workers} worker${workers === 1 ? "" : "s"}`,
             detail: principal ? "Principal also working" : "Principal idle until handback", tone: "blue", active: true };
  }
  if (principal) return { key: "principal", label: "Principal working", detail: "Planning, reviewing or integrating", tone: "violet", active: true };
  return { key: "idle", label: "Idle", detail: "Ready for a mission", tone: "emerald", active: false };
}
