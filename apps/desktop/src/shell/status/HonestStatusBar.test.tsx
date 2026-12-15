// S6: the one honest status bar. It renders the `HonestStatus` contract through FakeBridge: one headline with a
// colour per state, who is working, up to three blockers, a confirmed Resume for parked/stuck, and a calm notice on
// an older API. Fake timers cover the 15 s poll and that unmount stops it.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { HonestState, HonestStatus } from "../../api/bridge";
import {
  HONEST_STATUS_POLL_MS, HONEST_STATUS_UNAVAILABLE, HonestStatusBar, startMissionNotice,
} from "./HonestStatusBar";

const PROJECT = "proj-alpha";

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

function bridgeWith(honestStatusInfo: HonestStatus | null): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    honestStatusInfo: { [PROJECT]: honestStatusInfo },
  });
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("HonestStatusBar", () => {
  it("renders the headline with a colour class for every state", async () => {
    const cases: { state: HonestState; headline: string; tone: string }[] = [
      { state: "working", headline: "Working: the principal (opus, claude) and 1 worker(s)", tone: "tone-blue" },
      { state: "waiting", headline: "Waiting: dependency F01", tone: "tone-slate" },
      { state: "parked", headline: "Parked until 09:00 UTC (usage limit)", tone: "tone-amber" },
      { state: "stuck", headline: "Stuck: nothing has moved for 20 min; principal must act", tone: "tone-rose" },
      { state: "idle", headline: "Idle: nothing is waiting", tone: "tone-faint" },
    ];
    for (const c of cases) {
      const view = render(<HonestStatusBar bridge={bridgeWith(status({ state: c.state, headline: c.headline }))} projectId={PROJECT} />);
      const headline = await screen.findByText(c.headline);
      expect(headline.className).toContain(c.tone);
      expect(headline.closest(".honest-status")?.className).toContain(c.tone);
      expect(headline.closest(".honest-status")?.getAttribute("data-state")).toBe(c.state);
      view.unmount();
    }
  });

  it("shows the principal's model, kind and account and the number of workers", async () => {
    render(<HonestStatusBar
      bridge={bridgeWith(status({
        state: "working",
        headline: "Working: the principal (opus, claude) and 2 worker(s)",
        who: {
          principal: { model: "opus", kind: "claude", account: "work-account" },
          workers: [
            { task: "T1", model: "deepseek-flash", provider: "deepseek" },
            { task: "T2", model: "deepseek-flash", provider: "deepseek" },
          ],
        },
      }))}
      projectId={PROJECT}
    />);

    expect(await screen.findByText("Working: the principal (opus, claude) and 2 worker(s)")).toBeTruthy();
    const who = document.querySelector(".honest-status-who") as HTMLElement;
    expect(who.textContent).toContain("opus");
    expect(who.textContent).toContain("claude");
    expect(who.textContent).toContain("work-account");
    expect(who.textContent).toContain("2 worker(s)");
  });

  it("shows up to three blockers as who must act: detail", async () => {
    const blockers = [
      { task: "T1", waits_for: "review", who_must_act: "owner", detail: "approve the plan" },
      { task: "T2", waits_for: "gate", who_must_act: "gate", detail: "tests are waiting" },
      { task: "T3", waits_for: "hold", who_must_act: "principal", detail: "resolve the hold" },
      { task: "T4", waits_for: "dependency", who_must_act: "supervisor", detail: "this one is hidden" },
    ];
    render(<HonestStatusBar
      bridge={bridgeWith(status({
        state: "waiting", headline: "Waiting: approve the plan", blockers,
      }))}
      projectId={PROJECT}
    />);

    expect(await screen.findByText("Waiting: approve the plan")).toBeTruthy();
    const list = screen.getByLabelText("Blockers");
    expect(within(list).getByText("owner: approve the plan")).toBeTruthy();
    expect(within(list).getByText("gate: tests are waiting")).toBeTruthy();
    expect(within(list).getByText("principal: resolve the hold")).toBeTruthy();
    expect(within(list).queryByText(/this one is hidden/)).toBeNull();
    expect(within(list).getAllByRole("listitem")).toHaveLength(3);
  });

  it("asks for confirmation before Resume and then calls onResume", async () => {
    const onResume = vi.fn();
    render(<HonestStatusBar
      bridge={bridgeWith(status({ state: "parked", headline: "Parked until 09:00 UTC (usage limit)",
        resume: { target: "principal_limit", label: "Lift the limit park now" } }))}
      projectId={PROJECT}
      onResume={onResume}
    />);

    expect(await screen.findByText("Parked until 09:00 UTC (usage limit)")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Lift the limit park now" }));
    expect(onResume).not.toHaveBeenCalled();

    const dialog = screen.getByRole("alertdialog", { name: "Confirm resume" });
    expect(dialog.textContent).toContain("Lift the limit park now?");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(onResume).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Lift the limit park now" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Lift the limit park now" }));
    fireEvent.click(within(screen.getByRole("alertdialog", { name: "Confirm resume" }))
      .getByRole("button", { name: "Confirm resume" }));
    expect(onResume).toHaveBeenCalledTimes(1);
    expect(onResume).toHaveBeenCalledWith("principal_limit");   // D178: the cause, never a fixed action
  });

  it("offers Resume only when the status names a cause to resume (D178)", async () => {
    const working = render(<HonestStatusBar
      bridge={bridgeWith(status({ state: "working", headline: "Working: 1 worker(s)" }))}
      projectId={PROJECT}
    />);
    await screen.findByText("Working: 1 worker(s)");
    expect(screen.queryByRole("button")).toBeNull();
    working.unmount();

    const stuck = render(<HonestStatusBar
      bridge={bridgeWith(status({ state: "stuck", headline: "Stuck: nothing has moved for 5 min" }))}
      projectId={PROJECT}
    />);
    await screen.findByText("Stuck: nothing has moved for 5 min");
    expect(screen.queryByRole("button")).toBeNull();          // stuck with nothing paused: someone must act, no Resume
    stuck.unmount();

    render(<HonestStatusBar
      bridge={bridgeWith(status({ state: "parked", headline: "Paused by you (update)",
        resume: { target: "autonomy", label: "Resume all autonomy" } }))}
      projectId={PROJECT}
    />);
    await screen.findByText("Paused by you (update)");
    expect(screen.getByRole("button", { name: "Resume all autonomy" })).toBeTruthy();
  });

  it("shows a calm one-line notice when an older NEXUS has no status route", async () => {
    render(<HonestStatusBar bridge={bridgeWith(null)} projectId={PROJECT} />);

    expect(await screen.findByText(HONEST_STATUS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("polls every 15 s and stops polling on unmount", async () => {
    vi.useFakeTimers();
    const bridge = bridgeWith(status({ state: "working", headline: "Working: 1 worker(s)" }));
    const spy = vi.spyOn(bridge, "honestStatus");
    const view = render(<HonestStatusBar bridge={bridge} projectId={PROJECT} />);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy).toHaveBeenCalledWith(PROJECT);

    await act(async () => { await vi.advanceTimersByTimeAsync(HONEST_STATUS_POLL_MS); });
    expect(spy).toHaveBeenCalledTimes(2);

    view.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(HONEST_STATUS_POLL_MS * 3); });
    expect(spy).toHaveBeenCalledTimes(2);
  });
});

describe("startMissionNotice", () => {
  it("says Start a mission with no confirm when the state is ok", () => {
    expect(startMissionNotice(status())).toEqual({ label: "Start a mission", confirm: null });
  });

  it("says Queue the mission with no confirm when the state is queue", () => {
    const queued = status({
      state: "parked",
      start_mission: { state: "queue", text: "Will start at 09:00 UTC" },
    });
    expect(startMissionNotice(queued)).toEqual({ label: "Queue the mission", confirm: null });
  });

  it("turns the warning text into a confirmation question when the state is warn", () => {
    const warned = status({
      state: "stuck",
      start_mission: { state: "warn", text: "Stuck: someone must act before a mission can start" },
    });
    expect(startMissionNotice(warned)).toEqual({
      label: "Start a mission",
      confirm: "Stuck: someone must act before a mission can start?",
    });
    expect(startMissionNotice(warned).confirm).toContain(warned.start_mission.text);
  });

  it("falls back to the plain Start a mission label when there is no status", () => {
    expect(startMissionNotice(null)).toEqual({ label: "Start a mission", confirm: null });
  });
});
