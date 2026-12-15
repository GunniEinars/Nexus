// LS1: the read-only "who is acting as the principal" card. Covers the four contract cases (no status, principal
// not running, interactive session, NEXUS's own principal), the worker-count wording and the rule that raw ids are
// never shown to the owner.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { HonestStatus } from "../api/bridge";
import { PrincipalSessionCard, workerCountText } from "./PrincipalSessionCard";

function status(over: Partial<HonestStatus> = {}): HonestStatus {
  return {
    state: "idle",
    headline: "Idle: nothing is waiting",
    who: { principal: null, workers: [] },
    start_mission: { state: "ok", text: "A mission can start now" },
    blockers: [],
    ...over,
  };
}

afterEach(() => {
  cleanup();
});

describe("PrincipalSessionCard", () => {
  it("says plainly when this NEXUS cannot report who is acting as the principal", () => {
    render(<PrincipalSessionCard status={null} />);
    expect(screen.getByText("This NEXUS cannot show who is acting as the principal yet.")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("says the principal is not running when there is no principal", () => {
    render(<PrincipalSessionCard status={status({ who: { principal: null, workers: [] } })} />);
    expect(screen.getByText("The principal is not running right now.")).toBeTruthy();
    expect(screen.getByText("No workers running")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("names an interactive session as the principal and says NEXUS does not start its own", () => {
    render(<PrincipalSessionCard status={status({
      who: {
        principal: { model: "claude-opus", kind: "interactive", account: "work-account" },
        workers: [{ task: "T1", model: "deepseek-flash", provider: "deepseek" }],
      },
    })} />);
    expect(screen.getByText("An interactive session is acting as the principal")).toBeTruthy();
    expect(screen.getByText(
      "Model claude-opus, account work-account. NEXUS does not start its own principal while it works.",
    )).toBeTruthy();
    expect(screen.getByText("1 worker running")).toBeTruthy();
  });

  it("says 'not reported' when an interactive session has no account", () => {
    render(<PrincipalSessionCard status={status({
      who: {
        principal: { model: "claude-opus", kind: "interactive", account: null },
        workers: [],
      },
    })} />);
    expect(screen.getByText(
      "Model claude-opus, account not reported. NEXUS does not start its own principal while it works.",
    )).toBeTruthy();
  });

  it("names NEXUS's own principal for a headless principal", () => {
    render(<PrincipalSessionCard status={status({
      who: {
        principal: { model: "claude-opus", kind: "headless", account: "work-account" },
        workers: [],
      },
    })} />);
    expect(screen.getByText("NEXUS's own principal is working")).toBeTruthy();
    expect(screen.getByText("Model claude-opus, account work-account.")).toBeTruthy();
  });

  it("says 'not reported' when the headless principal has no account", () => {
    render(<PrincipalSessionCard status={status({
      who: {
        principal: { model: "claude-opus", kind: "headless", account: null },
        workers: [],
      },
    })} />);
    expect(screen.getByText("Model claude-opus, account not reported.")).toBeTruthy();
  });

  it("uses the right worker-count wording", () => {
    expect(workerCountText(0)).toBe("No workers running");
    expect(workerCountText(1)).toBe("1 worker running");
    expect(workerCountText(3)).toBe("3 workers running");

    const cases: { count: number; text: string }[] = [
      { count: 0, text: "No workers running" },
      { count: 1, text: "1 worker running" },
      { count: 3, text: "3 workers running" },
    ];
    for (const c of cases) {
      const workers = Array.from({ length: c.count }, (_, i) => ({
        task: `task-${i}`, model: "deepseek-flash", provider: "deepseek",
      }));
      const view = render(<PrincipalSessionCard status={status({
        who: {
          principal: { model: "claude-opus", kind: "headless", account: "work-account" },
          workers,
        },
      })} />);
      expect(screen.getByText(c.text)).toBeTruthy();
      view.unmount();
    }
  });

  it("never shows raw task or provider ids", () => {
    render(<PrincipalSessionCard status={status({
      who: {
        principal: { model: "claude-opus", kind: "headless", account: "work-account" },
        workers: [
          { task: "raw-task-id-42", model: "secret-worker-model", provider: "secret-provider" },
          { task: "raw-task-id-99", model: null, provider: null },
        ],
      },
    })} />);

    const text = document.body.textContent ?? "";
    expect(text).not.toContain("raw-task-id-42");
    expect(text).not.toContain("raw-task-id-99");
    expect(text).not.toContain("secret-worker-model");
    expect(text).not.toContain("secret-provider");
    expect(text).toContain("2 workers running");
  });
});
