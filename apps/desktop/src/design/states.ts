// Work-state language (DESIGN_SYSTEM.md §3). The single mapping from harness task states to UI states.
// Colour + glyph + label together; anything unmapped is "unknown" and never looks like success.

export type UiState =
  | "active" | "waiting" | "blocked" | "reviewing" | "submitted" | "correction"
  | "accepted" | "integrated" | "failed" | "cancelled" | "unknown";

export interface StateVisual {
  ui: UiState;
  label: string;
  /** CSS custom property name of the accent (from tokens.css). */
  tone: "blue" | "slate" | "amber" | "violet" | "cyan" | "emerald" | "rose" | "faint";
  glyph: "dot" | "ring" | "bar" | "eye" | "up" | "rotate" | "check" | "check-solid" | "cross" | "slash" | "question";
}

const VISUALS: Record<UiState, Omit<StateVisual, "ui">> = {
  active: { label: "Active", tone: "blue", glyph: "dot" },
  waiting: { label: "Waiting", tone: "slate", glyph: "ring" },
  blocked: { label: "Blocked", tone: "amber", glyph: "bar" },
  reviewing: { label: "Reviewing", tone: "violet", glyph: "eye" },
  submitted: { label: "Submitted", tone: "cyan", glyph: "up" },
  correction: { label: "Correction", tone: "amber", glyph: "rotate" },
  accepted: { label: "Accepted", tone: "emerald", glyph: "check" },
  integrated: { label: "Integrated", tone: "emerald", glyph: "check-solid" },
  failed: { label: "Failed", tone: "rose", glyph: "cross" },
  cancelled: { label: "Cancelled", tone: "faint", glyph: "slash" },
  unknown: { label: "Unknown", tone: "faint", glyph: "question" },
};

const MAP: Record<string, UiState> = {
  RUNNING: "active",
  READY: "waiting", RETRY_WAIT: "waiting",
  CONTINUE: "correction", NEEDS_FIX: "correction",
  HOLD: "blocked", PARKED: "blocked",
  REVIEWING: "reviewing",
  WORKER_DONE: "submitted",
  ACCEPTED: "accepted",
  MERGED: "integrated",
  WORKER_FAILED: "failed", WORKER_STOPPED: "failed", DISPATCH_FAILED: "failed",
  CANCELLED: "cancelled",
};

export function stateVisual(harnessState: string | null | undefined): StateVisual {
  const ui = (harnessState && MAP[harnessState]) || "unknown";
  return { ui, ...VISUALS[ui] };
}

export const UI_STATES = Object.keys(VISUALS) as UiState[];

/** Order used for boards and summaries: what needs attention first. */
export const STATE_ORDER: UiState[] = ["failed", "blocked", "correction", "submitted", "reviewing", "active",
  "waiting", "accepted", "integrated", "cancelled", "unknown"];
