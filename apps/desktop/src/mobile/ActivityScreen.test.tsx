// R14F: the mobile Activity screen is read-only except Pause/Resume, and Pause/Resume is enabled only when the
// gateway reports `remote.can_set_allowance`. An older gateway's 404 is an explicit "not available", never a crash.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ActivationInfo } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { ACTIVITY_NEEDS_DESKTOP, ACTIVITY_UNAVAILABLE, ActivityScreen } from "./ActivityScreen";

const PROJECT = "proj-alpha";
const receipt: CommandReceipt = { command_id: "c1", state: "accepted", duplicate: false, supervisor_running: true, note: "" };

function report(over: Partial<ActivationInfo> = {}): ActivationInfo {
  return {
    allowance: { date: "2026-12-07", limit: 100, default: 40, temporary: true, reason: "ACT100" },
    consumed: 7,
    remaining: 93,
    reset: "local midnight",
    timezone: "GMT Standard Time",
    utc_offset: "+0000",
    paused: false,
    breaker_open: true,
    network_wait: false,
    history: [],
    ...over,
  };
}

function setup(info: ActivationInfo | Error, commandImpl = vi.fn(async () => receipt)) {
  const get = vi.fn(async () => {
    if (info instanceof Error) throw info;
    return info;
  });
  const client: MobileClientLike = {
    get: get as unknown as MobileClientLike["get"],
    command: commandImpl,
    pair: vi.fn(),
    checkConfirmed: vi.fn(),
  };
  return { client, command: commandImpl, get };
}

afterEach(cleanup);

describe("ActivityScreen", () => {
  it("renders allowance, consumed, remaining, paused and breaker states", async () => {
    const { client } = setup(report({ paused: true }));
    const { container } = render(<ActivityScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByText("100 for 2026-12-07")).toBeTruthy();
    expect(container.textContent).toContain("Allowance");
    expect(container.textContent).toContain("Consumed");
    expect(container.textContent).toContain("7");
    expect(container.textContent).toContain("Remaining");
    expect(container.textContent).toContain("93");
    expect(container.textContent).toContain("Paused by the owner");
    expect(container.textContent).toContain("Open — activations were repeating");
    expect(container.textContent).toContain("Not waiting");
  });

  it("renders read-only and disables Pause when the gateway does not report the command as allowed", async () => {
    const { client, command } = setup(report());
    render(<ActivityScreen client={client} projectId={PROJECT} />);

    const button = await screen.findByRole("button", { name: "Pause principal" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(screen.getByText(ACTIVITY_NEEDS_DESKTOP)).toBeTruthy();
    expect(screen.queryByLabelText("Extra activations for today")).toBeNull();
    expect(screen.queryByLabelText("Permanent daily default")).toBeNull();

    fireEvent.click(button);
    expect(command).not.toHaveBeenCalled();
  });

  it("pauses after confirmation when the gateway reports the command as allowed", async () => {
    const { client, command } = setup(report({ remote: { can_set_allowance: true } }));
    render(<ActivityScreen client={client} projectId={PROJECT} />);

    const button = await screen.findByRole("button", { name: "Pause principal" }) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
    expect(screen.queryByText(ACTIVITY_NEEDS_DESKTOP)).toBeNull();

    fireEvent.click(button);
    expect(command).not.toHaveBeenCalled();

    const dialog = screen.getByRole("dialog", { name: "Pause the principal?" });
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: "Pause" }));
    });

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith(
      PROJECT,
      "set_activation_allowance",
      { paused: true, reason: "owner paused the principal from mobile" },
      { confirmed: true },
    );
    expect(await screen.findByText(/Accepted — not yet executed/)).toBeTruthy();
  });

  it("shows an explicit not-available state when the gateway has no activation route (404)", async () => {
    const { client } = setup(new MobileError("http", "not found", { status: 404 }));
    render(<ActivityScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByText(ACTIVITY_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /principal/ })).toBeNull();
  });
});
