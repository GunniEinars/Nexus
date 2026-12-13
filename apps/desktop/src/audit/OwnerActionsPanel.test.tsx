// N47: the owner's own action history. It renders only the read-only `OwnerActionLog` contract in plain words
// (a sentence per action, the project, a humanised time and the outcome), shows the newest 20 with "Show all",
// and treats an empty log, a missing route (older NEXUS) and a failed read as calm states, never errors.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { OwnerActionLog, OwnerActionRecord } from "../api/bridge";
import {
  OWNER_ACTIONS_EMPTY,
  OWNER_ACTIONS_READ_FAILED,
  OWNER_ACTIONS_UNAVAILABLE,
  OwnerActionsPanel,
  ownerActionLabel,
} from "./OwnerActionsPanel";

const NOW = new Date(2026, 11, 11, 9, 0, 0);

/** A local wall-clock time in the frozen test month (December 2026), as the UTC string the log carries. */
function at(day: number, hours: number, minutes: number): string {
  return new Date(2026, 11, day, hours, minutes).toISOString();
}

function record(over: Partial<OwnerActionRecord> = {}): OwnerActionRecord {
  return {
    time_utc: at(11, 3, 12), action: "merge_integration", project: "Apollo", ok: true,
    message: "The team's work is now on main.", ...over,
  };
}

function bridgeWith(ownerActionLogInfo?: OwnerActionLog | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, ownerActionLogInfo });
}

/** Render with a clock fixed at NOW that keeps advancing, so "today"/"yesterday" stay deterministic through the
 *  asynchronous load (the times are formatted after the data arrives); afterEach restores real timers. Restoring
 *  them right after the first render made the test pass only on 11 Dec 2026 (found by the gate on 13 Dec). */
function renderAtNow(log: OwnerActionLog | null, bridge: FakeBridge = bridgeWith(log)) {
  vi.useFakeTimers({ now: NOW, shouldAdvanceTime: true });
  const view = render(<OwnerActionsPanel bridge={bridge} />);
  return view;
}

beforeEach(() => { vi.useFakeTimers({ now: NOW }); });

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("ownerActionLabel", () => {
  it("uses the owner's sentence for each action the app performs", () => {
    expect(ownerActionLabel("merge_integration")).toBe("Merged into main");
    expect(ownerActionLabel("push_main")).toBe("Pushed main");
    expect(ownerActionLabel("switch_claude_account")).toBe("Switched the principal's Claude account");
    expect(ownerActionLabel("create_project")).toBe("Set up a project");
  });

  it("humanises a future word-like action and never shows a raw or id-like name", () => {
    expect(ownerActionLabel("archive_project")).toBe("Archive project");
    expect(ownerActionLabel("")).toBe("Other action");
    expect(ownerActionLabel("9f2c1b")).toBe("Other action");
  });
});

describe("OwnerActionsPanel", () => {
  it("lists each action with its project, humanised time and done or refused outcome", async () => {
    renderAtNow({ actions: [
      record(),
      record({ time_utc: at(10, 22, 40), action: "push_main" }),
      record({ time_utc: at(10, 20, 5), action: "switch_claude_account", project: "Borealis" }),
      record({
        time_utc: at(9, 14, 30), action: "create_project", project: "Cygnus", ok: false,
        message: "The folder was not empty, so nothing was created.",
      }),
    ] });

    expect(await screen.findByText("Merged into main")).toBeTruthy();
    expect(screen.getByText("Pushed main")).toBeTruthy();
    expect(screen.getByText("Switched the principal's Claude account")).toBeTruthy();
    expect(screen.getByText("Set up a project")).toBeTruthy();
    expect(screen.getAllByText("Apollo")).toHaveLength(2);
    expect(screen.getByText("Borealis")).toBeTruthy();
    expect(screen.getByText("Cygnus")).toBeTruthy();

    expect(screen.getByText("today 03:12")).toBeTruthy();
    expect(screen.getByText("yesterday 22:40")).toBeTruthy();
    expect(screen.getByText("yesterday 20:05")).toBeTruthy();
    expect(screen.getByText("Dec 9 14:30")).toBeTruthy();

    // Three done actions carry the tick; the refused one carries the plain reason instead.
    expect(screen.getAllByRole("img", { name: "Done" })).toHaveLength(3);
    expect(screen.getByText("The folder was not empty, so nothing was created.")).toBeTruthy();
    const refusedItem = screen.getByText("Set up a project").closest("li") as HTMLElement;
    expect(within(refusedItem).queryByRole("img", { name: "Done" })).toBeNull();

    // Plain words only: raw action names and the success message never reach the owner.
    expect(screen.queryByText("merge_integration")).toBeNull();
    expect(screen.queryByText("push_main")).toBeNull();
    expect(screen.queryByText("The team's work is now on main.")).toBeNull();
    expect(screen.queryByRole("button", { name: /Show all/ })).toBeNull();
  });

  it("says calmly that the owner has not acted from the app yet", async () => {
    renderAtNow({ actions: [] });
    expect(await screen.findByText(OWNER_ACTIONS_EMPTY)).toBeTruthy();
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows a calm notice when the API has no action history route", async () => {
    renderAtNow(null);
    expect(await screen.findByText(OWNER_ACTIONS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("stays calm when the history cannot be read", async () => {
    const bridge = bridgeWith({ actions: [] });
    bridge.ownerActionLog = () => Promise.reject(new Error("offline"));
    vi.useFakeTimers({ now: NOW });
    render(<OwnerActionsPanel bridge={bridge} />);
    vi.useRealTimers();

    expect(await screen.findByText(OWNER_ACTIONS_READ_FAILED)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the newest 20 and reveals the rest with Show all", async () => {
    const actions = Array.from({ length: 25 }, (_, i) => record({
      time_utc: at(11, 8, 59 - i), project: `Project ${i + 1}`, ok: true,
    }));
    renderAtNow({ actions });

    expect(await screen.findByText("Project 1")).toBeTruthy();
    expect(screen.getByText("Project 20")).toBeTruthy();
    expect(screen.queryByText("Project 21")).toBeNull();
    expect(screen.getAllByRole("listitem")).toHaveLength(20);

    const button = screen.getByRole("button", { name: "Show all 25 actions" });
    await act(async () => { fireEvent.click(button); });

    expect(screen.getAllByRole("listitem")).toHaveLength(25);
    expect(screen.getByText("Project 25")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Show fewer" })).toBeTruthy();
  });
});
