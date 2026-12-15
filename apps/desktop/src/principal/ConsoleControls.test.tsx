// CC1: the principal's console controls. Each action is confirmed before exactly one owner command is submitted;
// visibility follows the status cause for pause/resume and the working state for stop.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { HonestStatus } from "../api/bridge";
import {
  CONSOLE_CONTROLS_UNAVAILABLE, CONSOLE_FEEDBACK_MS, ConsoleControls,
} from "./ConsoleControls";

const PRINCIPAL = { model: "opus", kind: "claude", account: null };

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
  vi.useRealTimers();
});

describe("ConsoleControls", () => {
  it("shows a calm notice and no buttons when status is null", () => {
    render(<ConsoleControls status={null} submit={vi.fn()} />);
    expect(screen.getByText(CONSOLE_CONTROLS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows Pause unless the principal is paused, and Resume only when it is paused", () => {
    const normal = render(<ConsoleControls status={status()} submit={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Pause the principal" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Resume the principal" })).toBeNull();
    normal.unmount();

    const other = render(<ConsoleControls
      status={status({ resume: { target: "autonomy", label: "Resume all autonomy" } })}
      submit={vi.fn()}
    />);
    expect(screen.getByRole("button", { name: "Pause the principal" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Resume the principal" })).toBeNull();
    other.unmount();

    render(<ConsoleControls
      status={status({ resume: { target: "principal_paused", label: "Resume the principal" } })}
      submit={vi.fn()}
    />);
    expect(screen.getByRole("button", { name: "Resume the principal" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Pause the principal" })).toBeNull();
  });

  it("confirms Pause and submits the exact command once", async () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<ConsoleControls status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "Pause the principal" }));
    expect(submit).not.toHaveBeenCalled();
    const dialog = screen.getByRole("alertdialog");
    expect(dialog.textContent).toContain("Pause the principal?");

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("set_activation_allowance", {
      paused: true, reason: "owner paused from the console",
    });
  });

  it("confirms Resume and submits the exact command once", async () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<ConsoleControls
      status={status({ resume: { target: "principal_paused", label: "Resume the principal" } })}
      submit={submit}
    />);

    fireEvent.click(screen.getByRole("button", { name: "Resume the principal" }));
    expect(submit).not.toHaveBeenCalled();
    const dialog = screen.getByRole("alertdialog");
    expect(dialog.textContent).toContain("Resume the principal?");

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("set_activation_allowance", {
      paused: false, reason: "owner resumed from the console",
    });
  });

  it("enables Stop only while the principal is working, and its confirmation explains the effect", async () => {
    const notWorking = render(<ConsoleControls
      status={status({ state: "parked", who: { principal: PRINCIPAL, workers: [] } })}
      submit={vi.fn()}
    />);
    expect((screen.getByRole("button", { name: "Stop the current activation" }) as HTMLButtonElement).disabled).toBe(true);
    notWorking.unmount();

    const noPrincipal = render(<ConsoleControls
      status={status({ state: "working", who: { principal: null, workers: [] } })}
      submit={vi.fn()}
    />);
    expect((screen.getByRole("button", { name: "Stop the current activation" }) as HTMLButtonElement).disabled).toBe(true);
    noPrincipal.unmount();

    const submit = vi.fn().mockResolvedValue(undefined);
    render(<ConsoleControls
      status={status({ state: "working", who: { principal: PRINCIPAL, workers: [] } })}
      submit={submit}
    />);
    const stop = screen.getByRole("button", { name: "Stop the current activation" }) as HTMLButtonElement;
    expect(stop.disabled).toBe(false);

    fireEvent.click(stop);
    expect(submit).not.toHaveBeenCalled();
    const dialog = screen.getByRole("alertdialog");
    expect(dialog.textContent).toContain(
      "The principal stops what it is doing now; nothing is lost and it can be woken again.",
    );

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("cancel_principal", {
      reason: "owner stopped it from the console",
    });
  });

  it("cancelling the confirmation sends nothing", () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<ConsoleControls status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "Pause the principal" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Cancel" }));

    expect(submit).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Pause the principal" })).toBeTruthy();
  });

  it("shows an error on one line when submit rejects", async () => {
    const submit = vi.fn().mockRejectedValue(new Error("first line\nsecond line"));
    render(<ConsoleControls status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "Pause the principal" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("first line second line");
    expect(screen.queryByText("Done")).toBeNull();
  });

  it("shows Done for five seconds after a successful submit", async () => {
    vi.useFakeTimers();
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<ConsoleControls status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "Pause the principal" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByText("Done")).toBeTruthy();

    await act(async () => { await vi.advanceTimersByTimeAsync(CONSOLE_FEEDBACK_MS - 1); });
    expect(screen.getByText("Done")).toBeTruthy();

    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    expect(screen.queryByText("Done")).toBeNull();
  });

  it("guards against double clicks while a submit is pending", async () => {
    let resolve!: (value: unknown) => void;
    const submit = vi.fn(() => new Promise<unknown>((r) => { resolve = r; }));
    render(<ConsoleControls status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "Pause the principal" }));
    const confirmButton = within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" });
    act(() => {
      confirmButton.dispatchEvent(new MouseEvent("click", { bubbles: true }));
      confirmButton.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    });

    expect(submit).toHaveBeenCalledTimes(1);
    expect((screen.getByRole("button", { name: "Pause the principal" }) as HTMLButtonElement).disabled).toBe(true);

    await act(async () => { resolve(undefined); await Promise.resolve(); });
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
  });
});
