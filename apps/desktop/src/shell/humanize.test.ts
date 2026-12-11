import { describe, expect, it } from "vitest";
import { humanizeCost, humanizeKind, humanizeTime, shortModel } from "./humanize";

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

describe("humanizeTime", () => {
  const localIso = (y: number, m: number, d: number, h: number, min: number): string =>
    new Date(y, m, d, h, min, 0).toISOString();
  const now = new Date(2026, 11, 11, 15, 0, 0);

  it("shows today and yesterday in local time", () => {
    expect(humanizeTime(localIso(2026, 11, 11, 14, 32), now)).toBe("today 14:32");
    expect(humanizeTime(localIso(2026, 11, 10, 9, 10), now)).toBe("yesterday 09:10");
    expect(humanizeTime(localIso(2026, 11, 11, 0, 5), now)).toBe("today 00:05");
  });

  it("shows an older local date and time, with the year only when it differs", () => {
    expect(humanizeTime(localIso(2026, 11, 4, 14, 32), now)).toBe("Dec 4 14:32");
    expect(humanizeTime(localIso(2025, 11, 4, 14, 32), now)).toBe("Dec 4, 2025 14:32");
  });

  it("never throws and says unknown for missing or unparseable input", () => {
    expect(humanizeTime(null, now)).toBe("unknown");
    expect(humanizeTime(undefined, now)).toBe("unknown");
    expect(humanizeTime("", now)).toBe("unknown");
    expect(humanizeTime("not a date", now)).toBe("unknown");
  });
});

describe("humanizeCost", () => {
  it("shows a currency amount with its basis in plain words", () => {
    expect(humanizeCost(0.0507, "estimated (Kilo price table)"))
      .toBe("$0.0507 · estimated (Kilo price table)");
    expect(humanizeCost(0.01234567, "provider_reported"))
      .toBe("$0.0123 · reported by the provider");
    expect(humanizeCost(12, "estimated_subscription")).toBe("$12 · estimated (subscription)");
  });

  it("keeps at most four decimal places and trims trailing zeros", () => {
    expect(humanizeCost(0.01234567, "")).toBe("$0.0123");
    expect(humanizeCost(1234.5678, "")).toBe("$1234.5678");
    expect(humanizeCost(0, "")).toBe("$0");
    expect(humanizeCost(0.0000125, "")).toBe("$0.0000125");
  });

  it("never shows a misleading zero for a missing figure", () => {
    expect(humanizeCost(null, "unknown")).toBe("not measured");
    expect(humanizeCost(undefined, "estimated_subscription")).toBe("estimated (subscription)");
    expect(humanizeCost(null, null)).toBe("unknown");
  });
});

describe("shortModel", () => {
  it("leaves ordinary model ids unchanged", () => {
    expect(shortModel("deepseek/deepseek-flash")).toBe("deepseek/deepseek-flash");
    expect(shortModel("llama3")).toBe("llama3");
  });

  it("uses a readable long name when the last path segment is short", () => {
    expect(shortModel("openrouter/meta-llama/community/llama-3.3-70b-instruct")).toBe("llama-3.3-70b-instruct");
  });

  it("shortens a 64-hex or otherwise very long id to the first eight characters", () => {
    const hex = "a1b2c3d4".repeat(8);
    expect(hex).toHaveLength(64);
    expect(shortModel(hex)).toBe("a1b2c3d4…");
    expect(shortModel("z".repeat(60))).toBe("zzzzzzzz…");
  });

  it("says unknown for a missing id", () => {
    expect(shortModel(null)).toBe("unknown");
    expect(shortModel("   ")).toBe("unknown");
  });
});
