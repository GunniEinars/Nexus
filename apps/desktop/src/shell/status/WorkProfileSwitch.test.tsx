// WP1: the "While I'm working" switch. Off shows the hours choice and "I'm working"; on shows the end time and
// the server's description plus "I'm done working". Each action is confirmed before exactly one owner command.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { HonestStatus } from "../../api/bridge";
import {
  WORK_PROFILE_DEFAULT_HOURS, WORK_PROFILE_FEEDBACK_MS, WORK_PROFILE_UNAVAILABLE, WorkProfileSwitch,
  workingConfirmText,
} from "./WorkProfileSwitch";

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

function onStatus(until = "2026-12-15T20:30:00Z", describe = "One worker at a time until 20:30"): HonestStatus {
  return status({
    work_profile: { profile: "working", until_utc: until, describe },
  });
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("WorkProfileSwitch", () => {
  it("shows a calm notice and no buttons when status is null", () => {
    render(<WorkProfileSwitch status={null} submit={vi.fn()} />);
    expect(screen.getByText(WORK_PROFILE_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows the off view with I'm working and an hours choice defaulting to 8", () => {
    render(<WorkProfileSwitch status={status()} submit={vi.fn()} />);
    expect(screen.getByRole("button", { name: "I'm working" })).toBeTruthy();
    const select = screen.getByLabelText("Hours") as HTMLSelectElement;
    expect(select.value).toBe(String(WORK_PROFILE_DEFAULT_HOURS));
    expect(within(select).getAllByRole("option")).toHaveLength(12);
    expect(within(select).getByRole("option", { name: "1 hour" })).toBeTruthy();
    expect(within(select).getByRole("option", { name: "12 hours" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "I'm done working" })).toBeNull();
  });

  it("shows the on view with the local end time, the server description and I'm done working", () => {
    const until = "2026-12-15T20:30:00Z";
    const local = new Date(until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const describe = "One worker at a time until 20:30";
    render(<WorkProfileSwitch status={onStatus(until, describe)} submit={vi.fn()} />);

    expect(screen.getByText(`While you work, until ${local}`)).toBeTruthy();
    expect(screen.getByText(describe)).toBeTruthy();
    expect(screen.getByRole("button", { name: "I'm done working" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "I'm working" })).toBeNull();
  });

  it("uses the chosen hours in the confirmation and submits set_work_profile once", async () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<WorkProfileSwitch status={status()} submit={submit} />);

    fireEvent.change(screen.getByLabelText("Hours"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "I'm working" }));
    expect(submit).not.toHaveBeenCalled();

    const dialog = screen.getByRole("alertdialog", { name: "Confirm I'm working" });
    expect(dialog.textContent).toContain(workingConfirmText(3));
    expect(dialog.textContent).toContain(
      "For the next 3 hours: one worker at a time, and the principal stops at 70% of your weekly allowance. It switches back by itself.",
    );

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("set_work_profile", { profile: "working", hours: 3 });
  });

  it("confirms I'm working with the default 8 hours and submits the exact command once", async () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<WorkProfileSwitch status={status({ work_profile: null })} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "I'm working" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm I'm working" });
    expect(dialog.textContent).toContain(workingConfirmText(8));

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("set_work_profile", { profile: "working", hours: 8 });
  });

  it("confirms I'm done working and submits profile away once", async () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<WorkProfileSwitch status={onStatus()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "I'm done working" }));
    expect(submit).not.toHaveBeenCalled();
    const dialog = screen.getByRole("alertdialog", { name: "Confirm I'm done working" });
    expect(dialog.textContent).toContain("Switch back to your normal worker limit and allowance now?");

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("set_work_profile", { profile: "away" });
  });

  it("cancelling either confirmation sends nothing", () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    const off = render(<WorkProfileSwitch status={status()} submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: "I'm working" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Cancel" }));
    expect(submit).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.getByRole("button", { name: "I'm working" })).toBeTruthy();
    off.unmount();

    render(<WorkProfileSwitch status={onStatus()} submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: "I'm done working" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Cancel" }));
    expect(submit).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.getByRole("button", { name: "I'm done working" })).toBeTruthy();
  });

  it("shows an error on one line when submit rejects", async () => {
    const submit = vi.fn().mockRejectedValue(new Error("first line\nsecond line"));
    render(<WorkProfileSwitch status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "I'm working" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("first line second line");
    expect(screen.queryByText("Done")).toBeNull();
  });

  it("shows Done for five seconds after a successful submit", async () => {
    vi.useFakeTimers();
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<WorkProfileSwitch status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "I'm working" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByText("Done")).toBeTruthy();

    await act(async () => { await vi.advanceTimersByTimeAsync(WORK_PROFILE_FEEDBACK_MS - 1); });
    expect(screen.getByText("Done")).toBeTruthy();

    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    expect(screen.queryByText("Done")).toBeNull();
  });

  it("guards against double clicks while a submit is pending", async () => {
    let resolve!: (value: unknown) => void;
    const submit = vi.fn(() => new Promise<unknown>((r) => { resolve = r; }));
    render(<WorkProfileSwitch status={status()} submit={submit} />);

    fireEvent.click(screen.getByRole("button", { name: "I'm working" }));
    const confirmButton = within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm" });
    act(() => {
      confirmButton.dispatchEvent(new MouseEvent("click", { bubbles: true }));
      confirmButton.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    });

    expect(submit).toHaveBeenCalledTimes(1);
    expect((screen.getByRole("button", { name: "I'm working" }) as HTMLButtonElement).disabled).toBe(true);

    await act(async () => { resolve(undefined); await Promise.resolve(); });
    expect(await screen.findByText("Done")).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
  });
});
