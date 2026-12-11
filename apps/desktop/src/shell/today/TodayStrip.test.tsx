// N24: the header's "today" line. Every item comes from the bridge contracts or the snapshot already passed in; a
// null read (an older NEXUS) hides its item and leaves one calm note instead of an error.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { ClaudeAccountsInfo, UsageGroup, UsageReport } from "../../api/bridge";
import type { Snapshot, TaskView } from "../../api/types";
import { TODAY_REFRESH_MS, TodayStrip, USAGE_UNAVAILABLE } from "./TodayStrip";

const SUP = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: null };

function task(id: string, state: string): TaskView {
  return {
    id, state, attempts: 1, branch: null, base: null, worktree: null, depends_on: [],
    priority: 1, model: null, session_id: null, started: null, write_scope: null,
  };
}

const SNAPSHOT: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: SUP,
  tasks: [task("A", "RUNNING"), task("B", "RUNNING"), task("C", "ACCEPTED"), task("D", "WORKER_DONE")],
  tasks_source: "test", runs: [], head_seq: 1, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: 3, auto_architect: false, source: "test" },
};

const ACCOUNTS: ClaudeAccountsInfo = {
  reserve: 0.9,
  accounts: [{
    name: "Work", signed_in: true, active: true,
    five_hour: { utilization: 0.12, resets_utc: null, status: "allowed" },
    seven_day: { utilization: 0.34, resets_utc: null, status: "allowed" },
    observed_utc: "2026-12-11T12:00:00Z",
  }],
};

function group(overrides: Partial<UsageGroup> = {}): UsageGroup {
  return {
    steps: 0, input_tokens: 0, output_tokens: 0, reasoning_tokens: 0,
    cache_read_tokens: 0, cache_write_tokens: 0, tokens_label: "measured",
    cost: null, cost_label: "not measured", ...overrides,
  };
}

const REPORT: UsageReport = {
  totals: group(),
  by_role: { worker: group({ steps: 3, cost: 4.2, cost_label: "estimated (Kilo price table)" }) },
  by_model: {}, by_task: {}, notes: [],
};

function bridgeWith(data: { accounts?: ClaudeAccountsInfo | null; report?: UsageReport | null } = {}): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: { p1: SNAPSHOT }, events: {},
    claudeAccountsInfo: data.accounts === undefined ? ACCOUNTS : data.accounts,
    usageReportInfo: data.report === undefined ? { p1: REPORT } : data.report === null ? {} : { p1: data.report },
  });
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("TodayStrip", () => {
  it("shows Claude usage, today's DeepSeek spend, active workers and waiting merges", async () => {
    const onOpen = vi.fn();
    render(<TodayStrip bridge={bridgeWith()} projectId="p1" snapshot={SNAPSHOT} onOpen={onOpen} />);

    expect(await screen.findByRole("button", { name: "Claude 12% 5h · 34% wk" })).toBeTruthy();
    expect(await screen.findByRole("button", { name: "DeepSeek $4.20 est." })).toBeTruthy();
    expect(screen.getByRole("button", { name: "2 of 3 workers" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "2 merges waiting" })).toBeTruthy();
    expect(screen.queryByText(USAGE_UNAVAILABLE)).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("hides the usage items when an older NEXUS has no usage routes, with one calm note", async () => {
    render(<TodayStrip bridge={bridgeWith({ accounts: null, report: null })} projectId="p1" snapshot={SNAPSHOT}
                       onOpen={vi.fn()} />);

    expect(await screen.findByText(USAGE_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Claude/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /DeepSeek/ })).toBeNull();
    expect(screen.getByRole("button", { name: "2 of 3 workers" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "2 merges waiting" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("hides only the Claude windows that were not reported", async () => {
    const accounts: ClaudeAccountsInfo = {
      ...ACCOUNTS,
      accounts: [{ ...ACCOUNTS.accounts[0], five_hour: null }],
    };
    render(<TodayStrip bridge={bridgeWith({ accounts })} projectId="p1" snapshot={SNAPSHOT} onOpen={vi.fn()} />);

    expect(await screen.findByRole("button", { name: "Claude 34% wk" })).toBeTruthy();
    expect(screen.queryByText(/5h/)).toBeNull();
    expect(screen.queryByText(USAGE_UNAVAILABLE)).toBeNull();
  });

  it("opens the matching section for each item", async () => {
    const onOpen = vi.fn();
    render(<TodayStrip bridge={bridgeWith()} projectId="p1" snapshot={SNAPSHOT} onOpen={onOpen} />);

    fireEvent.click(await screen.findByRole("button", { name: "Claude 12% 5h · 34% wk" }));
    fireEvent.click(screen.getByRole("button", { name: "DeepSeek $4.20 est." }));
    fireEvent.click(screen.getByRole("button", { name: "2 of 3 workers" }));
    fireEvent.click(screen.getByRole("button", { name: "2 merges waiting" }));

    expect(onOpen.mock.calls).toEqual([["usage"], ["usage"], ["team"], ["plan"]]);
  });

  it("refreshes every 60 s and never sooner, and stops on unmount", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-11T12:34:56"));
    const bridge = bridgeWith();
    const accountsSpy = vi.spyOn(bridge, "claudeAccounts");
    const usageSpy = vi.spyOn(bridge, "usageReport");
    const view = render(<TodayStrip bridge={bridge} projectId="p1" snapshot={SNAPSHOT} onOpen={vi.fn()} />);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(accountsSpy).toHaveBeenCalledTimes(1);
    expect(usageSpy).toHaveBeenCalledTimes(1);
    const midnight = new Date("2026-12-11T12:34:56");
    midnight.setHours(0, 0, 0, 0);
    expect(bridge.usageReportCalls[0].opts.since).toBe(midnight.toISOString());

    await act(async () => { await vi.advanceTimersByTimeAsync(TODAY_REFRESH_MS - 1); });
    expect(accountsSpy).toHaveBeenCalledTimes(1);
    expect(usageSpy).toHaveBeenCalledTimes(1);

    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    expect(accountsSpy).toHaveBeenCalledTimes(2);
    expect(usageSpy).toHaveBeenCalledTimes(2);
    expect(bridge.usageReportCalls[1].opts.since).toBe(midnight.toISOString());

    view.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(TODAY_REFRESH_MS * 3); });
    expect(accountsSpy).toHaveBeenCalledTimes(2);
    expect(usageSpy).toHaveBeenCalledTimes(2);
  });
});
