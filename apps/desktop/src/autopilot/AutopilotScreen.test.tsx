// AP2: the Autopilot screen. Covers the run-until options and hours field, the preflight call and six items in
// order, Start gating, clearing the check on input changes, the confirmation with one onStart call, the older-NEXUS
// null notice and the onStart error path.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { AutopilotPreflight, PreflightItem } from "../api/bridge";
import { AUTOPILOT_PREFLIGHT_UNAVAILABLE, AutopilotScreen } from "./AutopilotScreen";
import type { AutopilotPlan } from "./AutopilotScreen";

const PROJECT = "demo";

function item(key: string, label: string, state: PreflightItem["state"], detail: string): PreflightItem {
  return { key, label, state, detail };
}

function readyPreflight(): AutopilotPreflight {
  return {
    ok: true,
    items: [
      item("principal_wakes", "Principal wakes", "ok", "The principal is ready to start."),
      item("keys_present", "Keys present", "ok", "No keys are needed for this check."),
      item("toolchain", "Toolchain", "warn", "Toolchain versions were not reported."),
      item("preconditions", "Preconditions", "ok", "The project is not paused."),
      item("budget", "Budget", "ok", "The budget is available."),
      item("run_until", "Run limit", "ok", "The run will stop when you are back."),
    ],
  };
}

function failingPreflight(): AutopilotPreflight {
  return {
    ok: false,
    items: [
      item("principal_wakes", "Principal wakes", "fail", "This project is paused."),
      item("keys_present", "Keys present", "ok", "Keys are present."),
      item("toolchain", "Toolchain", "ok", "The toolchain is ready."),
      item("preconditions", "Preconditions", "ok", "Nothing else blocks the run."),
      item("budget", "Budget", "ok", "The budget is available."),
      item("run_until", "Run limit", "fail", "The run limit is not possible."),
    ],
  };
}

function bridgeWith(answer: AutopilotPreflight | null): FakeBridge {
  return new FakeBridge({
    projects: [],
    snapshots: {},
    events: {},
    preflightInfo: { [PROJECT]: answer },
  });
}

afterEach(cleanup);

describe("AutopilotScreen", () => {
  it("shows the four run-until options and the hours field only for the hours choice", () => {
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={vi.fn()} />);

    for (const label of ["I'm back", "A number of hours", "The budget is spent", "The goal is done"]) {
      expect(screen.getByLabelText(label)).toBeTruthy();
    }
    expect(screen.getByLabelText("What should NEXUS work on?")).toBeTruthy();
    expect(screen.queryByLabelText("Hours")).toBeNull();

    fireEvent.click(screen.getByLabelText("A number of hours"));
    const hours = screen.getByLabelText("Hours") as HTMLInputElement;
    expect(hours.value).toBe("8");
    expect(hours.min).toBe("1");
    expect(hours.max).toBe("24");
  });

  it("checks with the chosen run-until and hours, and with the back choice without hours", async () => {
    const bridge = bridgeWith(readyPreflight());
    render(<AutopilotScreen bridge={bridge} projectId={PROJECT} onStart={vi.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await waitFor(() => expect(bridge.data.preflightCalls?.length).toBe(1));
    expect(bridge.data.preflightCalls?.[0]).toEqual({ projectId: PROJECT, runUntil: "back", hours: undefined });

    fireEvent.click(screen.getByLabelText("A number of hours"));
    fireEvent.change(screen.getByLabelText("Hours"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await waitFor(() => expect(bridge.data.preflightCalls?.length).toBe(2));
    expect(bridge.data.preflightCalls?.[1]).toEqual({ projectId: PROJECT, runUntil: "hours", hours: 5 });
  });

  it("shows the six items in order with their markers, labels and details", async () => {
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={vi.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    const list = await screen.findByRole("list", { name: "Checks before starting" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(6);
    expect(rows.map((row) => row.getAttribute("data-state"))).toEqual(["ok", "ok", "warn", "ok", "ok", "ok"]);
    expect(rows.map((row) => row.querySelector(".autopilot-item-marker")?.textContent)).toEqual(
      ["✓", "✓", "!", "✓", "✓", "✓"],
    );
    expect(rows.map((row) => row.querySelector(".autopilot-item-label")?.textContent)).toEqual([
      "Principal wakes", "Keys present", "Toolchain", "Preconditions", "Budget", "Run limit",
    ]);
    expect(within(rows[2]).getByText("Toolchain versions were not reported.")).toBeTruthy();
  });

  it("keeps Start disabled until there is an ok check and a non-empty mission", async () => {
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={vi.fn()} />);
    const start = screen.getByRole("button", { name: "Start" }) as HTMLButtonElement;
    expect(start.disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    expect(start.disabled).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });
    expect(start.disabled).toBe(false);
  });

  it("keeps Start disabled on a failing check and lists the problems first", async () => {
    render(<AutopilotScreen bridge={bridgeWith(failingPreflight())} projectId={PROJECT} onStart={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));

    const summary = await screen.findByText("2 problems must be fixed first");
    const list = screen.getByRole("list", { name: "Checks before starting" });
    expect(summary.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("clears the check when any input changes", async () => {
    render(<AutopilotScreen bridge={bridgeWith(failingPreflight())} projectId={PROJECT} onStart={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build it well" } });
    expect(screen.queryByRole("list", { name: "Checks before starting" })).toBeNull();
    expect(screen.queryByText("2 problems must be fixed first")).toBeNull();
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });
    fireEvent.click(screen.getByLabelText("The goal is done"));
    expect(screen.queryByRole("list", { name: "Checks before starting" })).toBeNull();
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("asks for confirmation and calls onStart exactly once with the plan", async () => {
    const onStart = vi.fn<(plan: AutopilotPlan) => Promise<void>>(() => new Promise<void>(() => undefined));
    const bridge = bridgeWith(readyPreflight());
    render(<AutopilotScreen bridge={bridge} projectId={PROJECT} onStart={onStart} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "  Fix the tests  " } });
    fireEvent.click(screen.getByLabelText("A number of hours"));
    fireEvent.change(screen.getByLabelText("Hours"), { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm Autopilot start" });
    expect(within(dialog).getByText("Start Autopilot until 6 hours?")).toBeTruthy();
    expect(onStart).not.toHaveBeenCalled();

    const confirm = within(dialog).getByRole("button", { name: "Confirm start" });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    expect(onStart).toHaveBeenCalledTimes(1);
    expect(onStart).toHaveBeenCalledWith({ mission: "Fix the tests", runUntil: "hours", hours: 6 });
  });

  it("shows Started after a successful start", async () => {
    const onStart = vi.fn(() => Promise.resolve());
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={onStart} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm Autopilot start" });
    expect(within(dialog).getByText("Start Autopilot until I'm back?")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm start" }));

    expect(await screen.findByText("Started")).toBeTruthy();
    expect(onStart).toHaveBeenCalledWith({ mission: "Build the app", runUntil: "back" });
  });

  it("shows the error text when onStart fails", async () => {
    const onStart = vi.fn(() => Promise.reject(new Error("The supervisor refused to start.")));
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={onStart} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm Autopilot start" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm start" }));

    expect(await screen.findByText("The supervisor refused to start.")).toBeTruthy();
    expect(screen.queryByText("Started")).toBeNull();
  });

  it("shows the older-NEXUS notice on a null answer and keeps Start disabled", async () => {
    render(<AutopilotScreen bridge={bridgeWith(null)} projectId={PROJECT} onStart={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));

    expect(await screen.findByText(AUTOPILOT_PREFLIGHT_UNAVAILABLE)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows the budget and wake-ups fields with defaults only for the budget choice", () => {
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={vi.fn()} />);

    expect(screen.queryByLabelText("DeepSeek budget (USD)")).toBeNull();
    expect(screen.queryByLabelText("Principal wake-ups")).toBeNull();

    fireEvent.click(screen.getByLabelText("The budget is spent"));
    const budget = screen.getByLabelText("DeepSeek budget (USD)") as HTMLInputElement;
    const wakes = screen.getByLabelText("Principal wake-ups") as HTMLInputElement;
    expect(budget.value).toBe("2.00");
    expect(budget.min).toBe("0.5");
    expect(budget.max).toBe("15");
    expect(budget.step).toBe("0.5");
    expect(wakes.value).toBe("20");
    expect(wakes.min).toBe("1");
    expect(wakes.max).toBe("100");

    fireEvent.click(screen.getByLabelText("A number of hours"));
    expect(screen.queryByLabelText("DeepSeek budget (USD)")).toBeNull();
    expect(screen.queryByLabelText("Principal wake-ups")).toBeNull();
  });

  it("keeps Start disabled with a one-line reason when the budget values are out of range", async () => {
    const bridge = bridgeWith(readyPreflight());
    render(<AutopilotScreen bridge={bridge} projectId={PROJECT} onStart={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByLabelText("The budget is spent"));
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(false);

    fireEvent.change(screen.getByLabelText("DeepSeek budget (USD)"), { target: { value: "20" } });
    expect(screen.getByText("Enter a DeepSeek budget from $0.50 to $15.00.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Check before starting" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(true);
    expect(bridge.data.preflightCalls?.length).toBe(1);

    fireEvent.change(screen.getByLabelText("DeepSeek budget (USD)"), { target: { value: "2.5" } });
    expect(screen.queryByText("Enter a DeepSeek budget from $0.50 to $15.00.")).toBeNull();
    fireEvent.change(screen.getByLabelText("Principal wake-ups"), { target: { value: "0" } });
    expect(screen.getByText("Enter a whole number of principal wake-ups from 1 to 100.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Start" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("asks for confirmation with the budget and passes both values to onStart", async () => {
    const onStart = vi.fn<(plan: AutopilotPlan) => Promise<void>>(() => Promise.resolve());
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={onStart} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "  Build the app  " } });
    fireEvent.click(screen.getByLabelText("The budget is spent"));
    fireEvent.change(screen.getByLabelText("DeepSeek budget (USD)"), { target: { value: "3.5" } });
    fireEvent.change(screen.getByLabelText("Principal wake-ups"), { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm Autopilot start" });
    expect(within(dialog).getByText(
      "Start Autopilot until $3.50 of DeepSeek or 12 principal wake-ups are used?",
    )).toBeTruthy();
    expect(onStart).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm start" }));
    await waitFor(() => expect(onStart).toHaveBeenCalledTimes(1));
    expect(onStart).toHaveBeenCalledWith({
      mission: "Build the app",
      runUntil: "budget",
      budgetUsd: 3.5,
      maxActivations: 12,
    });
  });

  it("carries neither budget value for other run-until choices", async () => {
    const onStart = vi.fn<(plan: AutopilotPlan) => Promise<void>>(() => Promise.resolve());
    render(<AutopilotScreen bridge={bridgeWith(readyPreflight())} projectId={PROJECT} onStart={onStart} />);

    fireEvent.change(screen.getByLabelText("What should NEXUS work on?"), { target: { value: "Build the app" } });
    fireEvent.click(screen.getByLabelText("A number of hours"));
    fireEvent.change(screen.getByLabelText("Hours"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    const dialog = screen.getByRole("alertdialog", { name: "Confirm Autopilot start" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm start" }));
    await waitFor(() => expect(onStart).toHaveBeenCalledTimes(1));
    const plan = onStart.mock.calls[0][0];
    expect(plan).toEqual({ mission: "Build the app", runUntil: "hours", hours: 5 });
    expect(plan).not.toHaveProperty("budgetUsd");
    expect(plan).not.toHaveProperty("maxActivations");
  });
});
