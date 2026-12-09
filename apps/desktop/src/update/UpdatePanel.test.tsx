// CP4: the "Update NEXUS" panel. It renders only the `GET /v1/update` contract (labels and plain words, never
// ids), starts the launcher action behind a confirmation, polls while a run is in progress, and offers a
// confirmed rollback only when the back end says there is a version to go back to.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { UpdateInfo, UpdateStep, UpdateStepName } from "../api/bridge";
import { UPDATE_POLL_RUNNING_MS, UPDATE_UNAVAILABLE, UpdatePanel } from "./UpdatePanel";

const CURRENT = { label: "9 Dec 18:55 - cost tracking", when: "2026-12-09T18:55:00Z" };
const AVAILABLE = { label: "10 Dec 09:00 - faster gates", when: "2026-12-10T09:00:00Z" };
const PREVIOUS = { label: "8 Dec 12:00 - stable", when: "2026-12-08T12:00:00Z" };

function step(name: UpdateStepName, state: UpdateStep["state"], label: string,
              detail: string | null = null): UpdateStep {
  return { name, label, state, detail };
}

function info(over: Partial<UpdateInfo> = {}): UpdateInfo {
  return {
    state: "idle", action: null, started_utc: null, ended_utc: null, steps: [],
    current: CURRENT, available: null, rollback_to: null, message: null, ...over,
  };
}

function bridgeWith(updateInfo: UpdateInfo | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, updateInfo });
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("UpdatePanel", () => {
  it("says a newer NEXUS is needed when the API has no update route", async () => {
    render(<UpdatePanel bridge={bridgeWith(null)} />);
    expect(await screen.findByText(UPDATE_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("shows what runs and that NEXUS is up to date", async () => {
    render(<UpdatePanel bridge={bridgeWith(info())} />);
    expect(await screen.findByText(`Running: ${CURRENT.label}`)).toBeTruthy();
    expect(screen.getByText("NEXUS is up to date")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Update NEXUS" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Roll back" })).toBeNull();
  });

  it("offers an update, explains it, and calls the launcher action once after confirmation", async () => {
    const bridge = bridgeWith(info({ available: AVAILABLE }));
    render(<UpdatePanel bridge={bridge} />);
    expect(await screen.findByText(`Update available: ${AVAILABLE.label}`)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Update NEXUS" }));
    expect(bridge.controls).toEqual([]); // the first click only asks

    const dialog = screen.getByRole("alertdialog", { name: "Confirm NEXUS update" });
    expect(dialog.textContent).toContain("Tests run first");
    expect(dialog.textContent).toContain("If they fail, nothing changes");
    expect(dialog.textContent).toContain("The app closes and reopens at the end");

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm update" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["nexus_update"]));
    expect(bridge.controls).toHaveLength(1);
  });

  it("shows the steps while running, disables the buttons and keeps polling", async () => {
    vi.useFakeTimers();
    const bridge = bridgeWith(info({
      state: "running", action: "update", started_utc: "2026-12-09T19:00:00Z",
      available: AVAILABLE, rollback_to: PREVIOUS,
      steps: [
        step("check", "done", "Tests", "1965 tests passed"),
        step("gate", "skipped", "Test gate"),
        step("promote", "running", "Switch to the new version"),
      ],
    }));
    const spy = vi.spyOn(bridge, "update");
    render(<UpdatePanel bridge={bridge} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });

    expect(spy).toHaveBeenCalledTimes(1);
    const list = screen.getByRole("list", { name: "Update steps" });
    expect(within(list).getByText("done")).toBeTruthy();
    expect(within(list).getByText("skipped")).toBeTruthy();
    expect(within(list).getByText("running")).toBeTruthy();
    expect(within(list).getByText("Tests")).toBeTruthy();
    expect(within(list).getByText(/1965 tests passed/)).toBeTruthy();
    expect(within(list).getByText("Switch to the new version")).toBeTruthy();

    const update = screen.getByRole("button", { name: "Update NEXUS" }) as HTMLButtonElement;
    expect(update.disabled).toBe(true);
    expect(screen.queryByRole("button", { name: "Roll back" })).toBeNull();

    await act(async () => { await vi.advanceTimersByTimeAsync(UPDATE_POLL_RUNNING_MS); });
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("reports success with the message and the version now running", async () => {
    const newer = { label: "10 Dec 09:05 - faster gates", when: "2026-12-10T09:05:00Z" };
    render(<UpdatePanel bridge={bridgeWith(info({
      state: "succeeded", action: "update", current: newer,
      message: "Update finished. Faster gates are on.", ended_utc: "2026-12-10T09:05:00Z",
    }))} />);

    const outcome = await screen.findByRole("status");
    expect(outcome.textContent).toContain("Update finished. Faster gates are on.");
    expect(outcome.textContent).toContain(`Now running: ${newer.label}`);
    expect(screen.getByText("NEXUS is up to date")).toBeTruthy();
  });

  it("shows a failure before promote in an error style and says nothing was changed", async () => {
    render(<UpdatePanel bridge={bridgeWith(info({
      state: "failed", action: "update",
      message: "The tests failed, so the update stopped.",
      steps: [step("check", "failed", "Tests", "3 tests failed")],
    }))} />);

    expect(await screen.findByText("The tests failed, so the update stopped.")).toBeTruthy();
    expect(screen.getByText(/Failed at:/).textContent).toContain("Tests");
    expect(screen.getByText("Nothing was changed.")).toBeTruthy();
  });

  it("names the failed step at restart and does not claim nothing changed", async () => {
    render(<UpdatePanel bridge={bridgeWith(info({
      state: "failed", action: "update",
      message: "NEXUS could not start again.",
      steps: [
        step("check", "done", "Tests"),
        step("gate", "done", "Test gate"),
        step("snapshot", "done", "Snapshot"),
        step("promote", "done", "Switch to the new version"),
        step("build_app", "done", "Build the app"),
        step("install_app", "done", "Install the app"),
        step("restart", "failed", "Restart NEXUS"),
      ],
    }))} />);

    expect(await screen.findByText("NEXUS could not start again.")).toBeTruthy();
    expect(screen.getByText(/Failed at:/).textContent).toContain("Restart NEXUS");
    expect(screen.queryByText("Nothing was changed.")).toBeNull();
  });

  it("offers Roll back only when there is a version to go back to, and confirms first", async () => {
    const without = render(<UpdatePanel bridge={bridgeWith(info({ rollback_to: null }))} />);
    expect(await screen.findByText("NEXUS is up to date")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Roll back" })).toBeNull();
    without.unmount();

    const bridge = bridgeWith(info({ state: "succeeded", message: "Updated.", rollback_to: PREVIOUS }));
    render(<UpdatePanel bridge={bridge} />);

    fireEvent.click(await screen.findByRole("button", { name: "Roll back" }));
    expect(bridge.controls).toEqual([]); // the first click only asks

    const dialog = screen.getByRole("alertdialog", { name: "Confirm rollback" });
    expect(dialog.textContent).toContain(`Go back to ${PREVIOUS.label}?`);
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm rollback" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["nexus_rollback"]));
  });

  it("stops polling on unmount", async () => {
    vi.useFakeTimers();
    const bridge = bridgeWith(info({
      state: "running", action: "update",
      steps: [step("promote", "running", "Switch to the new version")],
    }));
    const spy = vi.spyOn(bridge, "update");
    const view = render(<UpdatePanel bridge={bridge} />);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(spy).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(UPDATE_POLL_RUNNING_MS); });
    expect(spy).toHaveBeenCalledTimes(2);

    view.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(UPDATE_POLL_RUNNING_MS); });
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
