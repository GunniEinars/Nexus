// G8/R16: the morning report panel. Reads go through the existing FakeBridge with `morningReportInfo` seeded; the
// panel renders the contract in plain words (never raw task ids or model keys), shows parked work first, says so
// plainly when a list is empty, and treats a null answer as an older NEXUS (a calm notice, not an error). It is
// read-only, so there is no owner action to confirm; the FakeBridge's recorded owner actions stay empty.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { MorningReport, UsageGroup, UsageReport } from "../api/bridge";
import {
  AUTOPILOT_LABEL, CLAUDE_SUBSCRIPTION_LABEL, MORNING_CHOOSE_TIME, MORNING_REPORT_UNAVAILABLE,
  MorningReportPanel, NOTHING_DONE, NOTHING_PARKED, NOTHING_REJECTED, NO_USAGE, PROBLEM_REPORTS_TITLE,
} from "./MorningReportPanel";

const PROJECT = "p1";
const HOUR = 60 * 60 * 1000;

function group(over: Partial<UsageGroup> = {}): UsageGroup {
  return {
    steps: 0, input_tokens: 0, output_tokens: 0, reasoning_tokens: 0, cache_read_tokens: 0,
    cache_write_tokens: 0, tokens_label: "measured", cost: null, cost_label: "not measured", ...over,
  };
}

function usage(): UsageReport {
  return {
    totals: group({
      steps: 4, input_tokens: 2000, output_tokens: 1000, cost: 0.43, cost_label: "estimated (mixed sources)",
    }),
    by_role: {},
    by_model: {
      "deepseek/deepseek-chat": group({
        steps: 3, input_tokens: 1800, output_tokens: 900, cost: 0.42, cost_label: "estimated (Kilo price table)",
      }),
      "claude/sonnet": group({
        steps: 1, input_tokens: 200, output_tokens: 100, cost: 0.01,
        cost_label: "estimated by Claude Code (subscription; not billed per token)",
      }),
    },
    by_task: {},
    notes: [],
  };
}

function report(over: Partial<MorningReport> = {}): MorningReport {
  return {
    since_utc: "2026-12-10T18:00:00Z",
    done: [{ task: "n01-alpha", title: "N01 alpha", evidence: "tests 12 passed" }],
    rejected: [{ task: "n02-beta", reason: "The tests failed on the login screen" }],
    parked: [{ task: "n03-gamma", reason: "Needs your decision on the account" }],
    usage: usage(),
    hours_unattended: 9.5,
    ...over,
  };
}

function bridgeWith(value: MorningReport | null): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {}, morningReportInfo: { [PROJECT]: value }, ownerActionCalls: [],
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  cleanup();
});

describe("MorningReportPanel sections", () => {
  it("renders the unattended time, all three lists and the usage in plain words", async () => {
    const bridge = bridgeWith(report());
    render(<MorningReportPanel bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();

    const parked = screen.getByLabelText("Parked for you");
    expect(parked.textContent).toContain("Needs your decision on the account");

    const done = screen.getByLabelText("Done");
    expect(done.textContent).toContain("N01 alpha");
    expect(done.textContent).toContain("tests 12 passed");

    const rejected = screen.getByLabelText("Sent back or rejected");
    expect(rejected.textContent).toContain("The tests failed on the login screen");

    const usageBlock = screen.getByLabelText("Usage for this period");
    expect(usageBlock.textContent).toContain("DeepSeek spend:");
    expect(usageBlock.textContent).toContain("$0.42");
    expect(usageBlock.textContent).toContain("2,700");
    expect(usageBlock.textContent).toContain("300 tokens");
    expect(usageBlock.textContent).toContain(CLAUDE_SUBSCRIPTION_LABEL);

    // Plain words only: task ids and model keys never reach the screen.
    expect(screen.queryByText(/n01-alpha/)).toBeNull();
    expect(screen.queryByText(/n03-gamma/)).toBeNull();
    expect(screen.queryByText(/deepseek\/deepseek-chat/)).toBeNull();

    // The panel is read-only: no owner action ran.
    expect(bridge.data.ownerActionCalls).toHaveLength(0);
  });

  it("shows parked work before done and rejected work", async () => {
    render(<MorningReportPanel bridge={bridgeWith(report())} projectId={PROJECT} />);

    const parked = await screen.findByLabelText("Parked for you");
    const done = screen.getByLabelText("Done");
    const rejected = screen.getByLabelText("Sent back or rejected");

    const follows = Node.DOCUMENT_POSITION_FOLLOWING;
    expect(parked.compareDocumentPosition(done) & follows).toBeTruthy();
    expect(done.compareDocumentPosition(rejected) & follows).toBeTruthy();
  });

  it("says plainly when every list is empty", async () => {
    render(<MorningReportPanel bridge={bridgeWith(report({
      done: [], rejected: [], parked: [], usage: {
        totals: group(), by_role: {}, by_model: {}, by_task: {}, notes: [],
      },
    }))} projectId={PROJECT} />);

    expect(await screen.findByText(NOTHING_PARKED)).toBeTruthy();
    expect(screen.getByText(NOTHING_DONE)).toBeTruthy();
    expect(screen.getByText(NOTHING_REJECTED)).toBeTruthy();
    expect(screen.getByText(NO_USAGE)).toBeTruthy();
  });

  it("never says \"Morning report\" in any visible text", async () => {
    const { container } = render(<MorningReportPanel bridge={bridgeWith(report())} projectId={PROJECT} />);

    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();
    expect(screen.getByText("Handback report")).toBeTruthy();
    expect(container.textContent).not.toMatch(/morning report/i);
  });
});

describe("MorningReportPanel unavailable and failure states", () => {
  it("shows a calm notice when an older NEXUS has no handback report route", async () => {
    render(<MorningReportPanel bridge={bridgeWith(null)} projectId={PROJECT} />);

    expect(await screen.findByText(MORNING_REPORT_UNAVAILABLE)).toBeTruthy();
    expect(screen.getByText("Handback reports need a newer NEXUS")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows an error only when the read itself fails", async () => {
    const bridge = bridgeWith(report());
    bridge.morningReport = async () => { throw new Error("HTTP 500: boom"); };
    render(<MorningReportPanel bridge={bridge} projectId={PROJECT} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("HTTP 500: boom");
  });
});

describe("MorningReportPanel Autopilot run and problem reports", () => {
  const TIME_OPTIONS: Intl.DateTimeFormatOptions = { weekday: "short", hour: "2-digit", minute: "2-digit" };
  const PROBLEM_AT = new Date(2026, 11, 16, 7, 12, 0, 0);

  it("shows the Autopilot summary line at the top when a run is present", async () => {
    const summary = "Autopilot ran until the time limit was reached (7 hours, until Wed 07:12 UTC).";
    render(<MorningReportPanel bridge={bridgeWith(report({
      autopilot: {
        active: false, limit: "7 hours", started_utc: "2026-12-16T00:12:00Z",
        ended_utc: "2026-12-16T07:12:00Z", end_reason: "time limit", summary,
      },
    }))} projectId={PROJECT} />);

    const line = await screen.findByText(AUTOPILOT_LABEL);
    const lineParagraph = line.closest("p");
    expect(lineParagraph).not.toBeNull();
    expect(lineParagraph?.textContent).toBe(`${AUTOPILOT_LABEL} ${summary}`);
    const unattended = screen.getByText("Unattended for 9.5 hours.");
    expect(lineParagraph!.compareDocumentPosition(unattended) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("shows nothing for a missing or null autopilot run", async () => {
    const { container, unmount } = render(<MorningReportPanel bridge={bridgeWith(report())} projectId={PROJECT} />);
    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();
    expect(screen.queryByText(AUTOPILOT_LABEL)).toBeNull();

    unmount();
    cleanup();
    render(<MorningReportPanel bridge={bridgeWith(report({ autopilot: null }))} projectId={PROJECT} />);
    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();
    expect(screen.queryByText(AUTOPILOT_LABEL)).toBeNull();
    expect(container.textContent).not.toContain(AUTOPILOT_LABEL);
  });

  it("lists problem reports with local weekday and time, never the raw ISO string", async () => {
    const iso = PROBLEM_AT.toISOString();
    const local = PROBLEM_AT.toLocaleString(undefined, TIME_OPTIONS);
    const { container } = render(<MorningReportPanel bridge={bridgeWith(report({
      problems: [
        { id: "PR-1", utc: iso, text: "The app froze when I opened the project" },
        { id: "PR-2", utc: "2026-12-15T18:30:00Z", text: "The report did not load" },
      ],
    }))} projectId={PROJECT} />);

    const section = await screen.findByLabelText(PROBLEM_REPORTS_TITLE);
    expect(section.textContent).toContain("The app froze when I opened the project");
    expect(section.textContent).toContain("The report did not load");
    expect(section.textContent).toContain(local);
    expect(section.textContent).not.toContain(iso);
    expect(section.textContent).not.toContain("2026-12-15T18:30:00Z");
    expect(container.textContent).not.toContain("PR-1");
  });

  it("shows no problem reports section when absent or empty", async () => {
    render(<MorningReportPanel bridge={bridgeWith(report())} projectId={PROJECT} />);
    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();
    expect(screen.queryByLabelText(PROBLEM_REPORTS_TITLE)).toBeNull();

    cleanup();
    render(<MorningReportPanel bridge={bridgeWith(report({ problems: [] }))} projectId={PROJECT} />);
    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();
    expect(screen.queryByLabelText(PROBLEM_REPORTS_TITLE)).toBeNull();
  });
});

describe("MorningReportPanel since picker", () => {
  const NOW = new Date(2026, 11, 11, 12, 0, 0, 0).getTime();

  it("queries the last 12 hours by default and passes the chosen sinceUtc", async () => {
    vi.spyOn(Date, "now").mockReturnValue(NOW);
    const bridge = bridgeWith(report());
    const read = vi.spyOn(bridge, "morningReport");
    render(<MorningReportPanel bridge={bridge} projectId={PROJECT} />);

    await waitFor(() => expect(read).toHaveBeenCalledTimes(1));
    expect(read.mock.calls[0][0]).toBe(PROJECT);
    expect(read.mock.calls[0][1]).toBe(new Date(NOW - 12 * HOUR).toISOString());

    fireEvent.change(screen.getByLabelText("Report window"), { target: { value: "24h" } });
    await waitFor(() => expect(read).toHaveBeenCalledTimes(2));
    expect(read.mock.calls[1][1]).toBe(new Date(NOW - 24 * HOUR).toISOString());

    // Choosing a custom window waits for a time before asking the bridge.
    fireEvent.change(screen.getByLabelText("Report window"), { target: { value: "custom" } });
    expect(await screen.findByText(MORNING_CHOOSE_TIME)).toBeTruthy();
    expect(read).toHaveBeenCalledTimes(2);

    fireEvent.change(screen.getByLabelText("Since"), { target: { value: "2026-12-10T20:00" } });
    await waitFor(() => expect(read).toHaveBeenCalledTimes(3));
    expect(read.mock.calls[2][1]).toBe(new Date("2026-12-10T20:00").toISOString());
  });
});
