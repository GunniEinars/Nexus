import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App, SECTIONS } from "../App";
import { FakeBridge } from "../api/bridge";
import type { DccEvent, Snapshot } from "../api/types";
import { UsageView } from "./UsageView";

afterEach(cleanup);

/** Fixed local noon so "today" is the local day of the fixture timestamps, independent of the host timezone. */
const NOW = new Date(2026, 4, 15, 12, 0, 0, 0).getTime();
const atLocal = (year: number, month: number, day: number, hour = 12): string =>
  new Date(year, month, day, hour).toISOString();
const TODAY = atLocal(2026, 4, 15);
const YESTERDAY = atLocal(2026, 4, 14);

function event(seq: number, iso: string, payload: Record<string, unknown>, over: Partial<DccEvent> = {}): DccEvent {
  return {
    seq,
    event_id: `e${seq}`,
    kind: "usage.observed",
    observed_at_utc: iso,
    recorded_at_utc: iso,
    project_id: "p1",
    mission_id: null,
    task_id: "T1",
    attempt: 1,
    run_id: "R1",
    source: "claude",
    actor_role: "worker",
    actor_id: null,
    provider: "claude",
    model: "claude-opus-5-5",
    session_id: null,
    provenance: "provider_reported",
    visibility: "project_local",
    payload,
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

const tokens = (input: number, output: number, reasoning: number, cacheRead: number, cacheWrite: number) => ({
  cost_basis: "provider_reported", input_tokens: input, output_tokens: output, reasoning_tokens: reasoning,
  cache_read_tokens: cacheRead, cache_write_tokens: cacheWrite,
});

const events: DccEvent[] = [
  event(1, YESTERDAY, { ...tokens(50, 10, 1, 5, 2), cost_basis: "estimated_subscription" }),
  event(2, TODAY, { ...tokens(100, 20, 1, 5, 2), cost_basis: "provider_reported", cost: 0.1, currency: "USD" }),
  event(3, TODAY, { ...tokens(7, 3, 0, 0, 0), cost_basis: "provider_reported", cost: 0.125, currency: "USD" }, {
    task_id: "T2", run_id: "R2", provider: "kilo", source: "kilo", model: "deepseek/deepseek-flash",
  }),
];

function panel(title: string): HTMLElement {
  const heading = screen.getByRole("heading", { name: title });
  const section = heading.closest("section");
  if (!section) throw new Error(`no panel for ${title}`);
  return section;
}

describe("UsageView", () => {
  it("states the evidence window and shows today vs project and per run/task/provider totals", () => {
    render(<UsageView events={events} now={NOW} />);

    expect(screen.getByText(/Evidence window/)).toBeTruthy();
    expect(screen.getByText(/3 usage observations/)).toBeTruthy();
    expect(screen.getByText(/3 events retained in this view/)).toBeTruthy();

    const totals = panel("Totals");
    expect(within(totals).getByText("157")).toBeTruthy();   // project input tokens
    expect(within(totals).getByText("107")).toBeTruthy();   // today input tokens
    expect(within(totals).getByText("33")).toBeTruthy();    // project output tokens
    expect(within(totals).getByText("23")).toBeTruthy();    // today output tokens

    const runs = panel("Per run");
    expect(within(runs).getByText("R1")).toBeTruthy();
    expect(within(runs).getByText("R2")).toBeTruthy();
    expect(within(runs).getByText("claude · claude-opus-5-5")).toBeTruthy();

    const tasks = panel("Per task");
    expect(within(tasks).getByText("T1")).toBeTruthy();
    expect(within(tasks).getByText("T2")).toBeTruthy();

    const providers = panel("Per provider/harness");
    expect(within(providers).getByText("claude")).toBeTruthy();
    expect(within(providers).getByText("kilo")).toBeTruthy();
  });

  it("labels reported costs by basis and never invents a price; absent cost uses the exact wording", () => {
    const costEvents: DccEvent[] = [
      event(1, TODAY, { cost_basis: "provider_reported", cost: 0.5, currency: "USD", input_tokens: 1 }),
      event(2, TODAY, { cost_basis: "estimated_subscription", cost: 2, input_tokens: 1 }),
      event(3, TODAY, { cost_basis: "unknown", cost: 0.25, input_tokens: 1 }),
      event(4, TODAY, { cost_basis: "unknown", input_tokens: 1 }, {
        provider: "codex", source: "codex", run_id: "R9", task_id: "T9",
      }),
    ];
    render(<UsageView events={costEvents} now={NOW} />);

    const totals = panel("Totals");
    // Today and project columns each list the same reported groups; each label is present at least once.
    for (const label of ["provider reported", "provider estimate (subscription, not billed)", "cost basis unknown",
                         "0.5 USD", "2", "0.25"]) {
      expect(within(totals).getAllByText(label).length).toBeGreaterThan(0);
    }

    // The codex observation reported no cost: the exact phrase, and no derived amount.
    const providers = panel("Per provider/harness");
    expect(within(providers).getByText("cost not reported by this provider")).toBeTruthy();
  });

  it("shows missing token fields as unknown, never as 0", () => {
    const partial = [
      event(1, TODAY, { cost_basis: "unknown", input_tokens: 10 }),
    ];
    render(<UsageView events={partial} now={NOW} />);
    const runs = panel("Per run");
    expect(within(runs).getByText("10")).toBeTruthy();
    // Output, reasoning, cache read and cache write (four cells) are unknown, not zero.
    expect(within(runs).getAllByText("unknown")).toHaveLength(4);
  });

  it("shows the empty state when no usage was observed", () => {
    const { container } = render(<UsageView events={[]} now={NOW} />);
    expect(screen.getByText("No usage observations in the retained events")).toBeTruthy();
    expect(screen.getByText(/cost not reported by this provider/)).toBeTruthy();
    expect(container.textContent ?? "").not.toContain("Evidence window");
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("Usage section registration", () => {
  it("registers Usage in the Operate group and renders it from the App", async () => {
    expect(SECTIONS.find((s) => s.id === "usage")).toMatchObject({ label: "Usage", group: "Operate" });

    const sup = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: "abc" };
    const snapshot: Snapshot = {
      api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: sup, tasks_source: "sqlite (authoritative)",
      tasks: [{ id: "T1", state: "RUNNING", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [],
                priority: 50, model: null, session_id: null, started: null, write_scope: null }],
      runs: [], head_seq: 3, drift: [], lease: null, auth_hold: null,
      configured: { worker_model: null, architect_model: null, max_workers: 1, auto_architect: false, source: "test" },
    };
    const project = { id: "p1", name: "Project One", repo: null, base_branch: "main", supervisor: sup,
                      event_store: true, head_seq: 3 };
    // A non-usage event keeps the Mission Control shell populated; the usage events feed the view.
    const created = event(0, TODAY, {}, { kind: "task.created", task_id: "T1" });
    const bridge = new FakeBridge({
      projects: [project], snapshots: { p1: snapshot }, events: { p1: [created, ...events] },
    });

    render(<App bridge={bridge} />);
    await screen.findByText("Needs attention");
    const rail = screen.getByRole("navigation", { name: "Sections" });
    fireEvent.click(within(rail).getByRole("button", { name: "Usage" }));
    expect(await screen.findByText(/Evidence window/)).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Usage");
    expect(screen.getByRole("heading", { name: "Totals" })).toBeTruthy();
  });
});
