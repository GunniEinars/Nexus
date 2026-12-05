// Human-readable labels for the event kinds DCC emits (F1/F1B). Pure and total: an unlisted kind gets a
// deterministic generic form, never a throw and never an empty string. The raw kind stays available for a tooltip.

const UNKNOWN_KIND = "Unknown event";

const HUMAN_KIND: Record<string, string> = {
  // task lifecycle and governance
  "task.created": "Task created",
  "task.transition": "Task state changed",
  "task.dispatched": "Task dispatched",
  "review.recorded": "Review recorded",
  "correction.requested": "Correction requested",
  "integration.merged": "Integration merged",
  "test.result": "Test result",
  // runs, sessions and provider activity
  "run.started": "Run started",
  "run.ended": "Run ended",
  "run.interrupted": "Run interrupted",
  "session.started": "Session started",
  "session.resumed": "Session resumed",
  "session.ended": "Session ended",
  "message.final": "Final message",
  "reasoning.observed": "Reasoning observed",
  "tool.started": "Tool started",
  "tool.progress": "Tool working",
  "tool.completed": "Tool finished",
  "step.completed": "Step completed",
  "usage.observed": "Usage observed",
  // owner commands and messages
  "owner.instruction": "Owner instruction",
  "owner.approval": "Owner approval",
  "command.state": "Command state changed",
  "command.accepted": "Command accepted",
  "command.executing": "Command executing",
  "command.succeeded": "Command succeeded",
  "command.failed": "Command failed",
  "command.rejected": "Command rejected",
  "message.delivery": "Message delivery",
  // infrastructure, errors and safety nets
  "lease.changed": "Lease changed",
  "supervisor.started": "Supervisor started",
  "supervisor.stopped": "Supervisor stopped",
  "integrity.drift": "State drift",
  "cancel.state": "Cancellation updated",
  "error.provider": "Provider error",
  "error.supervisor": "Supervisor error",
  "resource.observed": "Resource observed",
  "lane.changed": "Lane changed",
  "provider.unknown": "Unknown provider event",
  "provider.malformed": "Malformed provider line",
  // legacy harness events mirrored as legacy.<name>
  "legacy.worker_done": "Worker handed back",
  "legacy.worker_failed": "Worker failed",
  "legacy.worker_stopped": "Worker stopped",
  "legacy.worker_stalled": "Worker stalled",
  "legacy.worker_fast_fail_retry": "Worker retrying after fast failure",
  "legacy.worker_overrun": "Worker overran its limit",
  "legacy.dispatched": "Worker dispatched",
  "legacy.dispatch_failed": "Dispatch failed",
  "legacy.scope_wait": "Waiting for write scope",
  "legacy.task_cancelled": "Task cancelled",
  "legacy.owner_instruction": "Owner instruction",
  "legacy.architect_run_ended": "Principal activation ended",
  "legacy.cancel_state": "Cancellation updated",
  "legacy.supervisor_started": "Supervisor started",
  "legacy.supervisor_stopped": "Supervisor stopped",
  "legacy.supervisor_error": "Supervisor error",
  "legacy.registry_migrated": "Registry migrated",
  "legacy.auth_route_mismatch": "Auth route mismatch",
  "legacy.heavy_lock_released": "Heavy lane released",
  "legacy.plan_hold_opened": "Plan awaiting approval",
  "legacy.plan_hold_released": "Plan approved",
};

function words(part: string): string[] {
  return part.split(/[._\s]+/).filter((word) => word.length > 0);
}

function capitalize(word: string): string {
  return word.length ? word.charAt(0).toUpperCase() + word.slice(1) : word;
}

/**
 * A display label for an event kind. Empty/whitespace input returns "Unknown event"; an unlisted kind is
 * formatted deterministically (`legacy.x_y` -> "X y (legacy)", `a.b_c` -> "A: b c") and falls back to the raw
 * kind when there is nothing to humanise.
 */
export function humanizeKind(kind: string): string {
  if (Object.prototype.hasOwnProperty.call(HUMAN_KIND, kind)) return HUMAN_KIND[kind];
  const raw = typeof kind === "string" ? kind : "";
  if (!raw.trim()) return UNKNOWN_KIND;

  if (raw.startsWith("legacy.")) {
    const rest = words(raw.slice("legacy.".length));
    return rest.length ? `${capitalize(rest.join(" "))} (legacy)` : `${capitalize(raw)} (legacy)`;
  }

  const dot = raw.indexOf(".");
  if (dot > 0) {
    const scope = capitalize(raw.slice(0, dot));
    const rest = words(raw.slice(dot + 1));
    return rest.length ? `${scope}: ${rest.join(" ")}` : scope;
  }

  const rest = words(raw);
  return rest.length ? capitalize(rest.join(" ")) : raw;
}
