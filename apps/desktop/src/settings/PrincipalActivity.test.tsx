// R14F: Settings → Principal activity. Reads and writes go through the existing FakeBridge: every control asks for
// confirmation and submits exactly one `set_activation_allowance`, and an older API without the route says so.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ActivationInfo } from "../api/types";
import { ACTIVITY_UNAVAILABLE, PrincipalActivity } from "./PrincipalActivity";

const PROJECT = "proj-alpha";

function report(over: Partial<ActivationInfo> = {}): ActivationInfo {
  return {
    allowance: { date: "2026-12-07", limit: 100, default: 40, temporary: true, reason: "ACT100" },
    consumed: 7,
    remaining: 93,
    reset: "local midnight",
    timezone: "GMT Standard Time",
    utc_offset: "+0000",
    paused: true,
    breaker_open: true,
    network_wait: true,
    history: [
      { time: "2026-12-07T08:05:00", events: 3, reasons: ["owner.instruction", "task.transition"] },
    ],
    ...over,
  };
}

function bridgeWith(info: ActivationInfo | null): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    activationsInfo: { [PROJECT]: info },
  });
}

function renderPanel(bridge: FakeBridge) {
  return render(<PrincipalActivity bridge={bridge} projectId={PROJECT} />);
}

function summary(): HTMLElement {
  return screen.getByLabelText("Principal activation allowance");
}

afterEach(cleanup);

describe("PrincipalActivity", () => {
  it("renders a temporary allowance, consumption, reset, paused, breaker, network wait and history", async () => {
    renderPanel(bridgeWith(report()));

    await screen.findByText(/temporary for today/);
    expect(summary().textContent).toContain("100");
    expect(summary().textContent).toContain("temporary for today");
    expect(summary().textContent).toContain("permanent default 40");
    expect(summary().textContent).toContain("ACT100");
    expect(summary().textContent).toContain("7 used");
    expect(summary().textContent).toContain("93");
    expect(summary().textContent).toContain("local midnight");
    expect(summary().textContent).toContain("GMT Standard Time (+0000)");
    expect(screen.getByText("paused")).toBeTruthy();
    expect(summary().textContent).toContain("the last activations were given the same pending events");
    expect(summary().textContent).toContain("activation is deferred without using the allowance");

    const history = screen.getByRole("table", { name: "Activation history" });
    expect(within(history).getByText("3")).toBeTruthy();
    expect(within(history).getByText("owner.instruction, task.transition")).toBeTruthy();
  });

  it("renders the permanent, active, closed and reachable states", async () => {
    renderPanel(bridgeWith(report({
      allowance: { date: "2026-12-07", limit: 40, default: 40, temporary: false, reason: "" },
      paused: false, breaker_open: false, network_wait: false, history: [],
    })));

    await screen.findByText(/permanent daily default/);
    expect(summary().textContent).toContain("No");
    expect(screen.getByText("active")).toBeTruthy();
    expect(summary().textContent).toContain("Closed: activations are not repeating");
    expect(summary().textContent).toContain("Not waiting: no provider outage");
    expect(screen.getByText("No principal activation recorded yet.")).toBeTruthy();
  });

  it("shows not available on an older API (the route resolves to null)", async () => {
    renderPanel(new FakeBridge({ projects: [], snapshots: {}, events: {} }));

    expect(await screen.findByText(ACTIVITY_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByLabelText("Principal activation allowance")).toBeNull();
  });

  it("shows a failed read without crashing", async () => {
    const bridge = bridgeWith(report());
    bridge.activations = async () => { throw new Error("HTTP 500: boom"); };
    renderPanel(bridge);

    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "Error: HTTP 500: boom");
  });

  it("sets today's temporary limit after confirmation, submitting exactly one command", async () => {
    const bridge = bridgeWith(report());
    renderPanel(bridge);
    await screen.findByText(/temporary for today/);

    fireEvent.change(screen.getByLabelText("Extra activations for today"), { target: { value: "150" } });
    fireEvent.click(screen.getByRole("button", { name: "Allow N more today" }));
    expect(bridge.submitted).toHaveLength(0);

    const dialog = screen.getByRole("alertdialog", { name: "Confirm principal activity change" });
    expect(dialog.textContent).toContain("Set today's temporary limit to 150");
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].projectId).toBe(PROJECT);
    expect(bridge.submitted[0].kind).toBe("set_activation_allowance");
    expect(bridge.submitted[0].args).toEqual({
      today: 150, reason: "owner set today's temporary allowance in Settings",
    });
    expect(await screen.findByText(/Accepted — not yet executed/)).toBeTruthy();
  });

  it("sets the permanent daily default after confirmation, submitting exactly one command", async () => {
    const bridge = bridgeWith(report());
    renderPanel(bridge);
    await screen.findByText(/temporary for today/);

    fireEvent.change(screen.getByLabelText("Permanent daily default"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Set daily default" }));
    expect(bridge.submitted).toHaveLength(0);

    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].args).toEqual({
      daily: 40, reason: "owner set the permanent daily allowance in Settings",
    });
  });

  it("pauses the principal after confirmation, submitting exactly one command", async () => {
    const bridge = bridgeWith(report({ paused: false }));
    renderPanel(bridge);
    await screen.findByText(/temporary for today/);

    fireEvent.click(screen.getByRole("button", { name: "Pause principal" }));
    expect(bridge.submitted).toHaveLength(0);

    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].args).toEqual({
      paused: true, reason: "owner paused the principal in Settings",
    });
  });

  it("resumes the principal after confirmation, submitting exactly one command", async () => {
    const bridge = bridgeWith(report({ paused: true }));
    renderPanel(bridge);
    await screen.findByText(/temporary for today/);

    fireEvent.click(screen.getByRole("button", { name: "Resume principal" }));
    expect(bridge.submitted).toHaveLength(0);

    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].args).toEqual({
      paused: false, reason: "owner resumed the principal in Settings",
    });
  });

  it("does not submit an out-of-range or malformed allowance", async () => {
    const bridge = bridgeWith(report());
    renderPanel(bridge);
    await screen.findByText(/temporary for today/);

    fireEvent.change(screen.getByLabelText("Extra activations for today"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Allow N more today" }));
    expect(screen.getByRole("alert").textContent).toContain("1 to 500");
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(bridge.submitted).toHaveLength(0);

    fireEvent.change(screen.getByLabelText("Extra activations for today"), { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Allow N more today" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(bridge.submitted).toHaveLength(0);
  });
});
