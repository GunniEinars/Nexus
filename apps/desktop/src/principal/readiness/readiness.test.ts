// N23: the pure readiness check. Each blocker is exercised alone, then all together, plus the unknown-data path.
import { describe, expect, it } from "vitest";
import { readiness } from "./readiness";
import type { ReadinessFacts } from "./readiness";

const GOOD: ReadinessFacts = {
  autoPrincipal: true,
  activationPaused: false,
  activationsRemaining: 5,
  autonomyPaused: false,
  supervisorRunning: true,
  projectPaused: false,
  claudeLimitAlert: false,
  authHold: null,
};

function facts(over: Partial<ReadinessFacts> = {}): ReadinessFacts {
  return { ...GOOD, ...over };
}

describe("readiness", () => {
  it("is ready when nothing blocks the mission", () => {
    expect(readiness(facts())).toEqual({ ready: true, blockers: [] });
  });

  it("does not guess when the automatic principal setting is unknown", () => {
    expect(readiness(facts({ autoPrincipal: null })).ready).toBe(true);
  });

  it("does not guess when the activation report is unavailable", () => {
    expect(readiness(facts({ activationsRemaining: null })).ready).toBe(true);
  });

  it("blocks when the automatic principal is off, and names the fix", () => {
    const result = readiness(facts({ autoPrincipal: false }));
    expect(result.ready).toBe(false);
    expect(result.blockers).toHaveLength(1);
    expect(result.blockers[0].reason).toBe("The automatic principal is off for this project.");
    expect(result.blockers[0].fix).toContain("Settings → Runtime");
  });

  it("blocks when automatic activation is paused for this project", () => {
    const result = readiness(facts({ activationPaused: true }));
    expect(result.blockers.map((b) => b.reason)).toEqual(["Automatic activation is paused for this project."]);
    expect(result.blockers[0].fix).toContain("Settings → Principal activity");
  });

  it("blocks when the daily activation allowance is used up", () => {
    const result = readiness(facts({ activationsRemaining: 0 }));
    expect(result.blockers.map((b) => b.reason)).toEqual([
      "Today's allowance of automatic activations is used up.",
    ]);
    expect(result.blockers[0].fix).toContain("daily reset");
  });

  it("treats a negative remaining count as used up rather than as ready", () => {
    expect(readiness(facts({ activationsRemaining: -1 })).ready).toBe(false);
  });

  it("blocks when all autonomy is paused", () => {
    const result = readiness(facts({ autonomyPaused: true }));
    expect(result.blockers.map((b) => b.reason)).toEqual(["All autonomy is paused."]);
    expect(result.blockers[0].fix).toContain("Resume autonomy");
  });

  it("blocks when the supervisor is not running", () => {
    const result = readiness(facts({ supervisorRunning: false }));
    expect(result.blockers.map((b) => b.reason)).toEqual(["The supervisor is not running."]);
    expect(result.blockers[0].fix).toBe("Start the supervisor.");
  });

  it("blocks when this project is paused", () => {
    const result = readiness(facts({ projectPaused: true }));
    expect(result.blockers.map((b) => b.reason)).toEqual(["This project is paused."]);
    expect(result.blockers[0].fix).toBe("Resume this project.");
  });

  it("blocks on an active Claude usage limit alert", () => {
    const result = readiness(facts({ claudeLimitAlert: true }));
    expect(result.blockers.map((b) => b.reason)).toEqual(["A Claude usage limit alert is active."]);
    expect(result.blockers[0].fix).toContain("switch to another Claude account");
  });

  it("blocks on an authentication hold", () => {
    const result = readiness(facts({ authHold: "the Claude sign-in no longer matches" }));
    expect(result.blockers.map((b) => b.reason)).toEqual([
      "An authentication hold is stopping principal activations.",
    ]);
    expect(result.blockers[0].fix).toContain("Sign in to Claude again");
  });

  it("treats an empty authentication hold text as no hold", () => {
    expect(readiness(facts({ authHold: "" })).ready).toBe(true);
  });

  it("lists every blocker together in a stable order", () => {
    const result = readiness(facts({
      autoPrincipal: false,
      activationPaused: true,
      activationsRemaining: 0,
      autonomyPaused: true,
      supervisorRunning: false,
      projectPaused: true,
      claudeLimitAlert: true,
      authHold: "sign-in mismatch",
    }));
    expect(result.ready).toBe(false);
    expect(result.blockers.map((b) => b.reason)).toEqual([
      "The automatic principal is off for this project.",
      "Automatic activation is paused for this project.",
      "Today's allowance of automatic activations is used up.",
      "All autonomy is paused.",
      "The supervisor is not running.",
      "This project is paused.",
      "A Claude usage limit alert is active.",
      "An authentication hold is stopping principal activations.",
    ]);
    expect(result.blockers.every((b) => b.fix.trim().length > 0)).toBe(true);
  });
});
