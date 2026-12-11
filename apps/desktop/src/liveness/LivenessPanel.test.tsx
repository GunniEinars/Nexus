// G6: the "Who is active" panel. Reads go through the existing FakeBridge; the panel shows a tone and a plain
// reason per run, never raw ids. Fake timers cover the 10 s poll and that unmount stops it. Liveness is read-only,
// so this panel has no owner actions to confirm.
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { LivenessInfo, LivenessRun } from "../api/bridge";
import {
  LIVENESS_EMPTY, LIVENESS_POLL_MS, LIVENESS_READ_FAILED, LIVENESS_UNAVAILABLE, LivenessPanel,
} from "./LivenessPanel";

const PROJECT = "proj-alpha";
const RESUME = "2026-12-11T04:30:00Z";

function run(over: Partial<LivenessRun> & Pick<LivenessRun, "kind" | "state">): LivenessRun {
  return {
    id: `${over.kind}-${over.state}`,
    reason: "working through the current task",
    since_utc: "2026-12-11T03:00:00Z",
    resume_utc: null,
    ...over,
  };
}

function info(runs: LivenessRun[]): LivenessInfo {
  return { runs };
}

function bridgeWith(livenessInfo: LivenessInfo | null): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    livenessInfo: { [PROJECT]: livenessInfo },
  });
}

function chip(text: string): HTMLElement {
  return screen.getByText(text).closest(".state-chip") as HTMLElement;
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("LivenessPanel", () => {
  it("lists every worker and principal with a coloured state and its plain reason", async () => {
    const parked = `paused for Claude limits until ${new Date(RESUME).toLocaleString()}`;
    const bridge = bridgeWith(info([
      run({ kind: "worker", state: "working", reason: "Writing the liveness panel" }),
      run({ kind: "worker", state: "quiet", reason: "No task assigned yet" }),
      run({ kind: "worker", state: "waiting_lane", reason: "Another test run holds the heavy lane" }),
      run({ kind: "principal", state: "parked_limit", reason: "Claude usage limit reached", resume_utc: RESUME }),
      run({ kind: "worker", state: "stalled", reason: "No output for 20 minutes" }),
      run({ kind: "worker", state: "ended", reason: "The task finished" }),
    ]));
    render(<LivenessPanel bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText("Writing the liveness panel")).toBeTruthy();
    expect(screen.getByLabelText("Active work")).toBeTruthy();

    expect(chip("working").className).toContain("tone-emerald");
    expect(chip("quiet").className).toContain("tone-slate");
    expect(chip("waiting for another job").className).toContain("tone-amber");
    expect(chip(parked).className).toContain("tone-violet");
    expect(chip("stalled").className).toContain("tone-rose");
    expect(chip("finished").className).toContain("tone-slate");

    expect(screen.getByText("Another test run holds the heavy lane")).toBeTruthy();
    expect(screen.getByText("Claude usage limit reached")).toBeTruthy();
    // Plain words only: the raw run ids are never rendered.
    expect(screen.queryByText("worker-working")).toBeNull();
    expect(screen.queryByText("principal-parked_limit")).toBeNull();
  });

  it("says the limit clears when no resume time is known", async () => {
    render(<LivenessPanel bridge={bridgeWith(info([
      run({ kind: "principal", state: "parked_limit", reason: "Claude usage limit reached" }),
    ]))} projectId={PROJECT} />);

    expect(await screen.findByText("paused for Claude limits until the limit clears")).toBeTruthy();
  });

  it("shows a calm empty line when no work is running", async () => {
    render(<LivenessPanel bridge={bridgeWith(info([]))} projectId={PROJECT} />);

    expect(await screen.findByText(LIVENESS_EMPTY)).toBeTruthy();
    expect(screen.queryByLabelText("Active work")).toBeNull();
  });

  it("shows a calm notice when an older NEXUS has no liveness route", async () => {
    render(<LivenessPanel bridge={bridgeWith(null)} projectId={PROJECT} />);

    expect(await screen.findByText(LIVENESS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a calm notice when the first read fails, without crashing", async () => {
    const bridge = bridgeWith(info([]));
    bridge.liveness = async () => { throw new Error("HTTP 500: boom"); };
    render(<LivenessPanel bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(LIVENESS_READ_FAILED)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("polls every 10 s and stops polling on unmount", async () => {
    vi.useFakeTimers();
    const bridge = bridgeWith(info([run({ kind: "worker", state: "working" })]));
    const spy = vi.spyOn(bridge, "liveness");
    const view = render(<LivenessPanel bridge={bridge} projectId={PROJECT} />);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(spy).toHaveBeenCalledTimes(1);

    await act(async () => { await vi.advanceTimersByTimeAsync(LIVENESS_POLL_MS); });
    expect(spy).toHaveBeenCalledTimes(2);

    view.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(LIVENESS_POLL_MS * 3); });
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
