import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DccEvent, Snapshot } from "../api/types";
import css from "./mobile.css?raw";
import { MobileError } from "./client";
import type { MobileClientLike } from "./shared";
import { COST_NOT_REPORTED } from "../usage/model";
import { UsageScreen } from "./UsageScreen";

/** A fixed local noon so "today" is the local day of the fixtures, independent of the host timezone. */
const NOW = new Date(2026, 4, 15, 12, 0, 0, 0).getTime();
const TODAY = new Date(2026, 4, 15, 12).toISOString();
const YESTERDAY = new Date(2026, 4, 14, 12).toISOString();

const supervisor = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: "abc" };

const snapshot: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor, tasks: [], runs: [],
  tasks_source: "tasks.json (authoritative)", head_seq: 0, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: null, auto_architect: null, source: "config" },
};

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

/** A fake paired client: the snapshot supplies the head seq and the events route pages forward from `after`. */
function setup(events: DccEvent[] = []) {
  const head = events.reduce((max, entry) => Math.max(max, entry.seq), 0);
  const get = vi.fn(async (path: string): Promise<unknown> => {
    if (path.endsWith("/snapshot")) return { ...snapshot, head_seq: head };
    if (path.includes("/events")) {
      const query = new URLSearchParams(path.split("?")[1] ?? "");
      const after = Number(query.get("after") ?? 0);
      const limit = Number(query.get("limit") ?? 200);
      const page = events
        .filter((entry) => entry.seq > after)
        .sort((a, b) => a.seq - b.seq)
        .slice(0, limit);
      return { events: page };
    }
    throw new Error(`unexpected path ${path}`);
  });
  const client: MobileClientLike = {
    pair: vi.fn(),
    get: get as unknown as MobileClientLike["get"],
    command: vi.fn(),
    checkConfirmed: vi.fn(),
  };
  return { client, get };
}

afterEach(() => {
  cleanup();
});

describe("UsageScreen", () => {
  it("shows today's token totals and the provider-reported cost from fixture events", async () => {
    const { client } = setup([
      event(1, TODAY, { cost_basis: "provider_reported", cost: 0.1, currency: "USD", input_tokens: 100, output_tokens: 20 }),
      event(2, TODAY, { cost_basis: "provider_reported", cost: 0.002, currency: "USD", input_tokens: 7, output_tokens: 3 }, {
        run_id: "R2", task_id: "T2", provider: "kilo", source: "kilo",
      }),
      event(3, YESTERDAY, { cost_basis: "provider_reported", cost: 5, currency: "USD", input_tokens: 999, output_tokens: 999 }),
    ]);
    render(<UsageScreen client={client} projectId="p1" now={NOW} />);

    await screen.findByText("Today");
    const today = screen.getByRole("region", { name: "Today's usage" });

    expect(within(today).getByText("107")).toBeTruthy();
    expect(within(today).getByText("23")).toBeTruthy();
    // Today's cost is the reported sum; the older event is outside the local day.
    expect(within(today).getByText("0.102 USD")).toBeTruthy();
    expect(within(today).getByText("provider reported")).toBeTruthy();
    expect(within(today).queryByText("999")).toBeNull();
  });

  it("hides the money when no cost was reported and never renders a zero substitute", async () => {
    const { client } = setup([
      event(1, TODAY, { cost_basis: "provider_reported", input_tokens: 10, output_tokens: 5 }),
    ]);
    const { container } = render(<UsageScreen client={client} projectId="p1" now={NOW} />);

    await screen.findByText("Today");
    const today = screen.getByRole("region", { name: "Today's usage" });

    expect(within(today).getByText(COST_NOT_REPORTED)).toBeTruthy();
    expect(within(today).getByText("10")).toBeTruthy();
    expect(within(today).getByText("5")).toBeTruthy();
    expect(container.textContent).not.toContain("$");
    expect(within(today).queryByText(/USD/)).toBeNull();
  });

  it("hides an amount supplied with an unknown basis but shows and labels a subscription estimate", async () => {
    const { client } = setup([
      event(1, TODAY, { cost_basis: "unknown", cost: 0.5, input_tokens: 4, output_tokens: 1 }),
      event(2, TODAY, { cost_basis: "estimated_subscription", cost: 2, input_tokens: 1, output_tokens: 1 }, { run_id: "R2" }),
    ]);
    const { container } = render(<UsageScreen client={client} projectId="p1" now={NOW} />);

    await screen.findByText("Today");
    const today = screen.getByRole("region", { name: "Today's usage" });

    // The unknown-basis 0.5 is not money: it is never summed or shown.
    expect(within(today).queryByText(/0\.5/)).toBeNull();
    const costText = today.querySelector('[data-usage-key="cost"] dd')?.textContent ?? "";
    expect(costText).toContain("2");
    expect(costText).toContain("provider estimate (subscription, not billed)");
    expect(costText).not.toContain("0.5");
    expect(container.textContent).not.toContain("$");
  });

  it("shows an empty state when there are no usage observations", async () => {
    const { client } = setup([event(1, TODAY, {}, { kind: "run.started" })]);
    render(<UsageScreen client={client} projectId="p1" now={NOW} />);

    expect(await screen.findByText("No usage observed yet")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Today's usage" })).toBeNull();
  });

  it("shows a distinct error state after a failed fetch and refetches on Retry", async () => {
    const { client, get } = setup([]);
    get.mockRejectedValueOnce(new MobileError("network", "offline"));
    render(<UsageScreen client={client} projectId="p1" now={NOW} />);

    expect(await screen.findByText("Cannot reach the workstation")).toBeTruthy();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    });

    expect(await screen.findByText("No usage observed yet")).toBeTruthy();
    expect(get).toHaveBeenCalled();
  });

  it("lists at most five runs, newest first, with provider and tokens in/out", async () => {
    const events = Array.from({ length: 6 }, (_, index) => {
      const n = index + 1;
      return event(n, TODAY, { cost_basis: "provider_reported", input_tokens: n, output_tokens: n * 2 }, {
        run_id: `run-${n}`, task_id: `T${n}`, provider: n % 2 === 0 ? "kilo" : "claude",
      });
    });
    const { client } = setup(events);
    render(<UsageScreen client={client} projectId="p1" now={NOW} />);

    await screen.findByText("Recent runs");
    const recent = screen.getByRole("region", { name: "Recent runs" });
    const ids = Array.from(recent.querySelectorAll(".mt-usage-run-id")).map((el) => el.textContent);
    expect(ids).toEqual(["run-6", "run-5", "run-4", "run-3", "run-2"]);

    // The newest run's provider and token line are shown; every amount comes from the reported event.
    expect(within(recent).getByText("Task T6 · kilo")).toBeTruthy();
    expect(within(recent).getByText("in 6 · out 12")).toBeTruthy();
    expect(within(recent).queryByText("run-1")).toBeNull();
  });

  it("renders untrusted provider text as text in a 390 px column with wrapping CSS and no fixed widths", async () => {
    const maliciousRun = '<img src=x onerror="alert(1)">' + "x".repeat(200);
    const maliciousProvider = '<script>alert("x")</script>' + "y".repeat(200);
    const { client } = setup([
      event(1, TODAY, { cost_basis: "provider_reported", input_tokens: 1, output_tokens: 1 }, {
        run_id: maliciousRun, provider: maliciousProvider,
      }),
    ]);
    const { container } = render(
      <div style={{ width: 390 }}>
        <UsageScreen client={client} projectId="p1" now={NOW} />
      </div>,
    );

    await screen.findByText("Recent runs");
    const usage = container.querySelector(".mt-usage") as HTMLElement;
    expect(usage).toBeTruthy();
    // The run id and provider are text content, never parsed as markup.
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText(maliciousRun)).toBeTruthy();

    // No element sets a fixed width; the wrapping that keeps a 390 px phone intact lives in mobile.css.
    for (const el of [usage, ...Array.from(usage.querySelectorAll("*"))]) {
      expect((el as HTMLElement).style.width).toBe("");
    }
    expect(css).toMatch(/\.mt-usage\s*\{[^}]*min-width:\s*0/s);
    expect(css).toMatch(/\.mt-usage\s*\{[^}]*max-width:\s*100%/s);
    expect(css).toMatch(/\.mt-usage-run-id\s*\{[^}]*overflow-wrap:\s*anywhere/s);
    expect(css).toMatch(/\.mt-usage-run-id\s*\{[^}]*word-break:\s*break-word/s);
    expect(css).toMatch(/\.mt-usage-row dd\s*\{[^}]*overflow-wrap:\s*anywhere/s);
  });
});
