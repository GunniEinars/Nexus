// R14B: the mount. `RunsView` is the Runs inspector plus the checkpoints panel for the selected task; a run with no
// task keeps the inspector only. This test guards the mount itself (the panel's own behaviour is in its test file).
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CheckpointsInfo, RunView } from "../api/types";
import { RunsView } from "../views/RunsView";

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
});
