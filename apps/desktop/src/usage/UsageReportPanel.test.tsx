import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { UsageGroup, UsageReport } from "../api/bridge";
import { UsageReportPanel, USAGE_REPORT_UNAVAILABLE, usageWindowSince } from "./UsageReportPanel";
import { UsageView } from "./UsageView";

/** Fixed local noon, so "Today" is the host's local midnight and the test is timezone-independent. */
const NOW = new Date(2026, 4, 15, 12, 0, 0, 0).getTime();
const HOUR = 60 * 60 * 1000;
const DAY = 24 * HOUR;

function group(over: Partial<UsageGroup> = {}): UsageGroup {
  return {
    steps: 0, input_tokens: 0, output_tokens: 0, reasoning_tokens: 0, cache_read_tokens: 0,
    cache_write_tokens: 0, tokens_label: "measured", cost: null, cost_label: "not measured", ...over,
  };
}

function report(over: Partial<UsageReport> = {}): UsageReport {
  return { totals: group(), by_role: {}, by_model: {}, by_task: {}, notes: [], ...over };
}

function bridgeWith(value: UsageReport | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, usageReportInfo: { p1: value } });
}

afterEach(() => {
  vi.restoreAllMocks();
  cleanup();
});

describe("UsageReportPanel window picker", () => {
  it("asks for the right since for each window option", async () => {
    vi.spyOn(Date, "now").mockReturnValue(NOW);
    const bridge = bridgeWith(report({ totals: group({ steps: 1 }) }));
    render(<UsageReportPanel bridge={bridge} projectId="p1" />);

    // Defaults to Today: the local start of the day, as ISO UTC.
    await waitFor(() => expect(bridge.usageReportCalls).toHaveLength(1));
    expect(bridge.usageReportCalls[0].projectId).toBe("p1");
    expect(bridge.usageReportCalls[0].opts.since).toBe(usageWindowSince("today", NOW));

    fireEvent.change(screen.getByLabelText("Usage window"), { target: { value: "12h" } });
    await waitFor(() => expect(bridge.usageReportCalls).toHaveLength(2));
    expect(bridge.usageReportCalls[1].opts.since).toBe(new Date(NOW - 12 * HOUR).toISOString());

    fireEvent.change(screen.getByLabelText("Usage window"), { target: { value: "7d" } });
    await waitFor(() => expect(bridge.usageReportCalls).toHaveLength(3));
    expect(bridge.usageReportCalls[2].opts.since).toBe(new Date(NOW - 7 * DAY).toISOString());

    // All: no lower bound, so no since is sent.
    fireEvent.change(screen.getByLabelText("Usage window"), { target: { value: "all" } });
    await waitFor(() => expect(bridge.usageReportCalls).toHaveLength(4));
    expect(bridge.usageReportCalls[3].opts.since).toBeUndefined();
  });
});

describe("UsageReportPanel figures and labels", () => {
  const full = report({
    totals: group({
      steps: 12, input_tokens: 1234, output_tokens: 567, reasoning_tokens: 89, cache_read_tokens: 10,
      cache_write_tokens: 2, tokens_label: "measured", cost: 0.0305, cost_label: "estimated (Kilo price table)",
    }),
    by_role: {
      principal: group({
        steps: 3, input_tokens: 1000, cost: 0.01,
        cost_label: "estimated by Claude Code (subscription; not billed per token)",
      }),
      worker: group({ steps: 9, input_tokens: 234, cost: null, cost_label: "not measured" }),
    },
    by_model: {
      "deepseek/deepseek-flash": group({ steps: 9, input_tokens: 234, cost: 0.0205, cost_label: "measured" }),
    },
    by_task: {
      T1: group({ steps: 12, input_tokens: 1234, cost: 0.0305, cost_label: "estimated (Kilo price table)" }),
    },
    notes: ["DeepSeek spend is estimated from the Kilo price table."],
  });

  it("shows every cost with its server label and never a bare amount", async () => {
    render(<UsageReportPanel bridge={bridgeWith(full)} projectId="p1" />);

    const totals = await screen.findByLabelText("Usage totals");
    expect(within(totals).getByText("$0.0305")).toBeTruthy();
    expect(within(totals).getByText(/estimated \(Kilo price table\)/)).toBeTruthy();

    const roles = screen.getByLabelText("By role");
    // Measured, Kilo-estimated and Claude-subscription labels all come straight from the server.
    expect(within(roles).getByText(/estimated by Claude Code \(subscription; not billed per token\)/)).toBeTruthy();
    expect(within(roles).getByText("not measured")).toBeTruthy();

    const models = screen.getByLabelText("By model");
    expect(within(models).getByText("$0.0205")).toBeTruthy();
    expect(within(models).getByText("· measured")).toBeTruthy();

    // The report's own notes are listed.
    expect(screen.getByText("DeepSeek spend is estimated from the Kilo price table.")).toBeTruthy();
  });

  it("formats token counts with thousands separators", async () => {
    render(<UsageReportPanel bridge={bridgeWith(full)} projectId="p1" />);
    const totals = await screen.findByLabelText("Usage totals");
    expect(within(totals).getByText("1,234")).toBeTruthy();
    expect(within(totals).getByText("567")).toBeTruthy();
  });

  it("shows an empty report as an honest empty state", async () => {
    render(<UsageReportPanel bridge={bridgeWith(report())} projectId="p1" />);
    expect(await screen.findByText("No usage in this window")).toBeTruthy();
    expect(screen.queryByText(/\$/)).toBeNull();
  });

  it("says a newer NEXUS is needed when the route is absent", async () => {
    render(<UsageReportPanel bridge={bridgeWith(null)} projectId="p1" />);
    expect(await screen.findByText(USAGE_REPORT_UNAVAILABLE)).toBeTruthy();
  });
});

describe("UsageView mounting", () => {
  it("mounts the server usage report at the top when the project and bridge are supplied", async () => {
    const bridge = bridgeWith(report({ totals: group({ steps: 1 }) }));
    render(<UsageView events={[]} bridge={bridge} projectId="p1" />);
    expect(await screen.findByText("Usage report")).toBeTruthy();
    expect(bridge.usageReportCalls[0].projectId).toBe("p1");
  });

  it("keeps the existing events-based view working without a bridge", () => {
    render(<UsageView events={[]} />);
    expect(screen.queryByText("Usage report")).toBeNull();
    expect(screen.getByText("No usage observations in the retained events")).toBeTruthy();
  });
});
