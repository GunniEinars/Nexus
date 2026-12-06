// Emergency stop closes the project's task sandboxes only when the stop was accepted (D90, D26: the refused path
// and the legitimate path are both exercised).
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CommandReceipt, Snapshot } from "../api/types";
import { FakeTerminalBridge, type TerminalSessionInfo } from "../terminal/bridge";
import { CommandLog, OwnerControls, useCommands } from "./OwnerControls";

const snap: Snapshot = {
  api_version: 1,
  project_id: "p1",
  generated_at_utc: "t",
  supervisor: { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "rt" },
  tasks: [],
  tasks_source: "sqlite (authoritative)",
  runs: [],
  head_seq: 1,
  drift: [],
  lease: null,
  auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: false, source: "test" },
};

const session = (id: string, project: string, profile: "owner" | "task-low"): TerminalSessionInfo => ({
  session_id: id,
  project_id: project,
  task_id: profile === "task-low" ? "T1" : null,
  profile,
  integrity: profile === "owner" ? "medium" : "low",
  started_utc: "t",
  state: "running",
  exit_code: null,
});

function makeBridge(): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {} });
}

/** The fake's default receipt is narrowed to `accepted`; tests need every receipt state and the throw path. */
function stubCommand(bridge: FakeBridge, result: CommandReceipt | Error): void {
  const spy = vi.spyOn(bridge, "command") as unknown as {
    mockResolvedValue(value: CommandReceipt): void;
    mockRejectedValue(value: unknown): void;
  };
  if (result instanceof Error) spy.mockRejectedValue(result);
  else spy.mockResolvedValue(result);
}

function Harness({ bridge, terminal, projectId = "p1" }: {
  bridge: FakeBridge;
  terminal?: FakeTerminalBridge;
  projectId?: string;
}) {
  const { tracked, submit } = useCommands(bridge, projectId, true);
  return (
    <>
      <OwnerControls bridge={bridge} projectId={projectId} snapshot={snap} submit={submit} terminal={terminal} />
      <CommandLog tracked={tracked} />
    </>
  );
}

async function confirmEmergency(): Promise<void> {
  fireEvent.click(screen.getByRole("button", { name: "Emergency stop" }));
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Confirm" })); });
}

async function confirmStop(): Promise<void> {
  fireEvent.click(screen.getByRole("button", { name: "Stop" }));
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Confirm" })); });
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("emergency stop closes task sandboxes", () => {
  it("closes task-low sessions of the project once, leaves owner and other-project sessions running", async () => {
    const bridge = makeBridge();
    const terminal = new FakeTerminalBridge({
      sessions: [
        session("owner-p1", "p1", "owner"),
        session("low-p1", "p1", "task-low"),
        session("low-p2", "p2", "task-low"),
      ],
    });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    await waitFor(() => expect(terminal.closeProjectCalls).toHaveLength(1));
    expect(terminal.closeProjectCalls).toEqual([{ projectId: "p1", profile: "task-low" }]);
    const state = (id: string) => terminal.sessions.find((s) => s.session_id === id)?.state;
    expect(state("low-p1")).toBe("ended");
    expect(state("owner-p1")).toBe("running");
    expect(state("low-p2")).toBe("running");
    expect(await screen.findByText("1 task sandbox terminal closed")).toBeTruthy();
  });

  it("uses the plural notice for two closed sessions", async () => {
    const bridge = makeBridge();
    const terminal = new FakeTerminalBridge({
      sessions: [session("low-a", "p1", "task-low"), session("low-b", "p1", "task-low")],
    });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    expect(await screen.findByText("2 task sandbox terminals closed")).toBeTruthy();
  });

  it("shows nothing when no task-low session matched", async () => {
    const bridge = makeBridge();
    const terminal = new FakeTerminalBridge({ sessions: [session("owner-p1", "p1", "owner")] });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    await waitFor(() => expect(terminal.closeProjectCalls).toHaveLength(1));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("treats succeeded as accepted and closes", async () => {
    const bridge = makeBridge();
    stubCommand(bridge, {
      command_id: "c1", state: "succeeded", duplicate: false, supervisor_running: true, note: "done",
    });
    const terminal = new FakeTerminalBridge({ sessions: [session("low-p1", "p1", "task-low")] });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    await waitFor(() => expect(terminal.closeProjectCalls).toHaveLength(1));
    expect(screen.getByText("1 task sandbox terminal closed")).toBeTruthy();
  });
});

describe("refused or failed stops never close terminals (D26)", () => {
  it("does not close when the API rejects the stop", async () => {
    const bridge = makeBridge();
    stubCommand(bridge, {
      command_id: "c1", state: "rejected", duplicate: false, supervisor_running: true, note: "project is not running",
    });
    const terminal = new FakeTerminalBridge({ sessions: [session("low-p1", "p1", "task-low")] });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    await screen.findByText("rejected");
    expect(terminal.closeProjectCalls).toHaveLength(0);
    expect(terminal.sessions[0].state).toBe("running");
  });

  it("does not close when submitting the stop throws", async () => {
    const bridge = makeBridge();
    stubCommand(bridge, new Error("api unreachable"));
    const terminal = new FakeTerminalBridge({ sessions: [session("low-p1", "p1", "task-low")] });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    await screen.findByText("error");
    expect(terminal.closeProjectCalls).toHaveLength(0);
  });

  it("a plain Stop never closes terminals", async () => {
    const bridge = makeBridge();
    const terminal = new FakeTerminalBridge({ sessions: [session("low-p1", "p1", "task-low")] });
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmStop();

    await waitFor(() => expect(bridge.submitted.map((s) => s.kind)).toEqual(["stop"]));
    expect(terminal.closeProjectCalls).toHaveLength(0);
  });
});

describe("close errors are shown without changing the stop's tracked state", () => {
  it("shows an alert and keeps the accepted command", async () => {
    const bridge = makeBridge();
    const terminal = new FakeTerminalBridge({ sessions: [session("low-p1", "p1", "task-low")] });
    vi.spyOn(terminal, "closeProject").mockRejectedValue("pipe busy");
    render(<Harness bridge={bridge} terminal={terminal} />);

    await confirmEmergency();

    expect((await screen.findByRole("alert")).textContent).toBe("Could not close task sandbox terminals: pipe busy");
    expect(screen.getByText("accepted (not yet executed)")).toBeTruthy();
  });
});
