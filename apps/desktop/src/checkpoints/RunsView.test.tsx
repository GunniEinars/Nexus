// R14B: the mount. `RunsView` is the Runs inspector plus the checkpoints panel for the selected task; a run with no
// task keeps the inspector only. This test guards the mount itself (the panel's own behaviour is in its test file).
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge, type UsageGroup, type UsageReport } from "../api/bridge";
import type { CheckpointsInfo, RunView } from "../api/types";
import { RunsView } from "../views/RunsView";
import { AGENT_METER_NO_USAGE } from "../views/runs/AgentMeter";

const PROJECT = "proj-alpha";
const TASK = "T-1";

const run: RunView = {
  run_id: "run-1", task_id: TASK, attempt: 1, role: "worker", provider: "deepseek",
  model: "deepseek/deepseek-flash", session_id: "session-1", started_utc: "2026-12-07T00:00:00Z",
  ended_utc: "2026-12-07T00:10:00Z", exit_code: 0, last_seq: 1,
};

const info: CheckpointsInfo = {
  checkpoints: [{
    checkpoint_id: "CKPT-1", task_id: TASK, harness: "kilo", session_id: "session-1", state: "valid",
    label: "anchor", created_utc: "2026-12-07T01:00:00Z",
    git: { head: "abc", branch: "r14b" }, transcript: { support: "supported", kind: "kilo-sqlite" },
  }],
  support: { kilo: "supported" },
};

function usageGroup(over: Partial<UsageGroup> = {}): UsageGroup {
  return {
    steps: 7, input_tokens: 12_300, output_tokens: 4_500, reasoning_tokens: 1_200,
    cache_read_tokens: 3_400, cache_write_tokens: 900, tokens_label: "measured",
    cost: 0.03, cost_label: "estimated (Kilo price table)", ...over,
  };
}

function usageReport(over: Partial<UsageReport> = {}): UsageReport {
  const totals = usageGroup();
  return { totals, by_role: {}, by_model: {}, by_task: { [TASK]: totals }, notes: [], ...over };
}

afterEach(cleanup);

describe("RunsView", () => {
  it("mounts the checkpoints panel for a run with a task", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {}, checkpointsInfo: { [`${PROJECT}:${TASK}`]: info },
    });
    render(<RunsView bridge={bridge} projectId={PROJECT} run={run} />);

    expect(await screen.findByText("Checkpoints")).toBeTruthy();
    expect(await screen.findByText("anchor")).toBeTruthy();
  });

  it("does not mount the checkpoints panel for a run with no task", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    render(<RunsView bridge={bridge} projectId={PROJECT} run={{ ...run, task_id: null }} />);

    expect(await screen.findByText("Timeline")).toBeTruthy();
    expect(screen.queryByText("Checkpoints")).toBeNull();
  });

  it("loads usage once for the selected task and shows its agent meter", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {},
      usageReportInfo: { [PROJECT]: usageReport() },
    });
    render(<RunsView bridge={bridge} projectId={PROJECT} run={run} />);

    expect(await screen.findByText("$0.03 estimated (Kilo price table)")).toBeTruthy();
    expect(screen.getByText("12.3k")).toBeTruthy();
    expect(screen.getByLabelText("Agent usage")).toBeTruthy();
    await waitFor(() => expect(bridge.usageReportCalls).toHaveLength(1));
    expect(bridge.usageReportCalls[0]).toEqual({ projectId: PROJECT, opts: { tasks: [TASK] } });
  });

  it("shows the no-usage text when the usage report is null", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {},
      usageReportInfo: { [PROJECT]: null },
    });
    render(<RunsView bridge={bridge} projectId={PROJECT} run={run} />);

    expect(await screen.findByText(AGENT_METER_NO_USAGE)).toBeTruthy();
    await waitFor(() => expect(bridge.usageReportCalls).toHaveLength(1));
  });
});
