import { describe, expect, it } from "vitest";
import { humanizeKind } from "./humanize";

describe("humanizeKind", () => {
  it("maps known DCC event kinds to short labels", () => {
    expect(humanizeKind("task.created")).toBe("Task created");
    expect(humanizeKind("task.transition")).toBe("Task state changed");
    expect(humanizeKind("task.dispatched")).toBe("Task dispatched");
    expect(humanizeKind("run.started")).toBe("Run started");
    expect(humanizeKind("run.ended")).toBe("Run ended");
    expect(humanizeKind("session.started")).toBe("Session started");
    expect(humanizeKind("session.ended")).toBe("Session ended");
    expect(humanizeKind("message.final")).toBe("Final message");
    expect(humanizeKind("reasoning.observed")).toBe("Reasoning observed");
    expect(humanizeKind("tool.started")).toBe("Tool started");
    expect(humanizeKind("tool.progress")).toBe("Tool working");
    expect(humanizeKind("tool.completed")).toBe("Tool finished");
    expect(humanizeKind("step.completed")).toBe("Step completed");
    expect(humanizeKind("usage.observed")).toBe("Usage observed");
    expect(humanizeKind("error.provider")).toBe("Provider error");
    expect(humanizeKind("error.supervisor")).toBe("Supervisor error");
    expect(humanizeKind("integration.merged")).toBe("Integration merged");
    expect(humanizeKind("review.recorded")).toBe("Review recorded");
    expect(humanizeKind("correction.requested")).toBe("Correction requested");
    expect(humanizeKind("owner.instruction")).toBe("Owner instruction");
    expect(humanizeKind("cancel.state")).toBe("Cancellation updated");
    expect(humanizeKind("command.accepted")).toBe("Command accepted");
    expect(humanizeKind("command.executing")).toBe("Command executing");
    expect(humanizeKind("command.succeeded")).toBe("Command succeeded");
    expect(humanizeKind("command.failed")).toBe("Command failed");
    expect(humanizeKind("command.rejected")).toBe("Command rejected");
    expect(humanizeKind("message.delivery")).toBe("Message delivery");
    expect(humanizeKind("lease.changed")).toBe("Lease changed");
    expect(humanizeKind("supervisor.started")).toBe("Supervisor started");
    expect(humanizeKind("supervisor.stopped")).toBe("Supervisor stopped");
    expect(humanizeKind("integrity.drift")).toBe("State drift");
    expect(humanizeKind("provider.unknown")).toBe("Unknown provider event");
    expect(humanizeKind("provider.malformed")).toBe("Malformed provider line");
  });

  it("maps the legacy harness event kinds", () => {
    expect(humanizeKind("legacy.worker_done")).toBe("Worker handed back");
    expect(humanizeKind("legacy.worker_failed")).toBe("Worker failed");
    expect(humanizeKind("legacy.worker_stopped")).toBe("Worker stopped");
    expect(humanizeKind("legacy.dispatched")).toBe("Worker dispatched");
    expect(humanizeKind("legacy.dispatch_failed")).toBe("Dispatch failed");
    expect(humanizeKind("legacy.scope_wait")).toBe("Waiting for write scope");
    expect(humanizeKind("legacy.task_cancelled")).toBe("Task cancelled");
    expect(humanizeKind("legacy.owner_instruction")).toBe("Owner instruction");
    expect(humanizeKind("legacy.architect_run_ended")).toBe("Principal activation ended");
    expect(humanizeKind("legacy.plan_hold_opened")).toBe("Plan awaiting approval");
    expect(humanizeKind("legacy.plan_hold_released")).toBe("Plan approved");
  });

  it("formats unlisted kinds deterministically", () => {
    expect(humanizeKind("legacy.some_new_thing")).toBe("Some new thing (legacy)");
    expect(humanizeKind("a.b_c")).toBe("A: b c");
    expect(humanizeKind("a_b")).toBe("A b");
    expect(humanizeKind("brand.new.kind")).toBe("Brand: new kind");
  });

  it("never returns an empty string, even for empty or odd input", () => {
    expect(humanizeKind("")).toBe("Unknown event");
    expect(humanizeKind("   ")).toBe("Unknown event");
    expect(humanizeKind("...")).toBe("...");
    const long = `x.${"y".repeat(10_000)}`;
    const label = humanizeKind(long);
    expect(label.startsWith("X: ")).toBe(true);
    expect(label.length).toBeGreaterThan(0);
  });
});
