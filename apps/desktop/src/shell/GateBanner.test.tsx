// D144 (BUNDLE): a waiting gate is visible with its reason and minutes; "Run anyway" is two steps, only for a CPU
// wait, and goes through the launcher (audited there); nothing is shown when no gate waits.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { GateWaiting } from "../api/bridge";
import { GateBanner, gateLabel } from "./GateBanner";

const CPU: GateWaiting = {
  who: "gate run AI Development Command Center", kind: "cpu", reason: "the host CPU is 91% busy (limit 60%)",
  head: "0323a16", since: "2026-12-08T12:00:00Z", waited_min: 7.4, max_wait_min: 30, can_run_anyway: true,
};
const LANE: GateWaiting = {
  who: "merge gate dcc-auto GATE-abc", kind: "lane", reason: "the host heavy lane is held by promote 0323a16bb815",
  head: "abc", since: "t", waited_min: 2, max_wait_min: 30, can_run_anyway: false,
};

function bridgeWith(waiting: GateWaiting[] | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, gatesInfo: waiting && { waiting } });
}

afterEach(cleanup);

describe("GateBanner", () => {
  it("shows nothing when no gate waits, or on an older API", async () => {
    const { container } = render(<GateBanner bridge={bridgeWith([])} />);
    await waitFor(() => expect(container.textContent).toBe(""));
    cleanup();
    const old = render(<GateBanner bridge={bridgeWith(null)} />);
    await waitFor(() => expect(old.container.textContent).toBe(""));
  });

  it("shows a CPU wait with its minutes and reason, and runs anyway in two steps through the launcher", async () => {
    const bridge = bridgeWith([CPU]);
    render(<GateBanner bridge={bridge} />);
    expect(await screen.findByText("gate waiting: CPU busy, 7 min")).toBeTruthy();
    expect(screen.getByText(/the host CPU is 91% busy/)).toBeTruthy();
    expect(screen.getByText(/gives up after 30 min/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Run anyway" }));
    expect(bridge.controls).toEqual([]);                                   // first click only asks
    fireEvent.click(screen.getByRole("button", { name: "Confirm: run the gate on a busy CPU" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["gate_run_anyway"]));
    await waitFor(() => expect(screen.queryByText(/gate waiting/)).toBeNull());   // the gate started
  });

  it("offers no override for a heavy-lane wait", async () => {
    render(<GateBanner bridge={bridgeWith([LANE])} />);
    expect(await screen.findByText("gate waiting: heavy lane busy, 2 min")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Run anyway" })).toBeNull();
  });

  it("labels the wait in whole minutes", () => {
    expect(gateLabel({ ...CPU, waited_min: 0.2 })).toBe("gate waiting: CPU busy, 0 min");
    expect(gateLabel({ ...LANE, waited_min: null })).toBe("gate waiting: heavy lane busy, 0 min");
  });
});
