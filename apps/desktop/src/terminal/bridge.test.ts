import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));

import { invoke } from "@tauri-apps/api/core";
import { FakeTerminalBridge, TauriTerminalBridge, type TerminalSessionInfo } from "./bridge";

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

describe("TauriTerminalBridge.closeProject", () => {
  beforeEach(() => {
    vi.mocked(invoke).mockReset();
    vi.mocked(invoke).mockResolvedValue(2);
  });

  it("invokes terminal_close_project with exactly { projectId, profile }", async () => {
    const closed = await new TauriTerminalBridge().closeProject("p1", "task-low");
    expect(closed).toBe(2);
    expect(vi.mocked(invoke)).toHaveBeenCalledTimes(1);
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("terminal_close_project", {
      projectId: "p1",
      profile: "task-low",
    });
  });
});

describe("FakeTerminalBridge.closeProject", () => {
  it("ends only that project's task-low sessions, counts them and emits closed", async () => {
    const fake = new FakeTerminalBridge({
      sessions: [
        session("owner-p1", "p1", "owner"),
        session("low-p1-a", "p1", "task-low"),
        session("low-p1-b", "p1", "task-low"),
        session("low-p2", "p2", "task-low"),
      ],
    });
    const closedEvents: string[] = [];
    await fake.subscribe((event) => { if (event.kind === "closed") closedEvents.push(event.session_id); });

    const closed = await fake.closeProject("p1", "task-low");

    expect(closed).toBe(2);
    expect(fake.closeProjectCalls).toEqual([{ projectId: "p1", profile: "task-low" }]);
    expect(fake.sessions.map((s) => ({ id: s.session_id, state: s.state }))).toEqual([
      { id: "owner-p1", state: "running" },
      { id: "low-p1-a", state: "ended" },
      { id: "low-p1-b", state: "ended" },
      { id: "low-p2", state: "running" },
    ]);
    expect(closedEvents.sort()).toEqual(["low-p1-a", "low-p1-b"]);
  });

  it("returns 0 and records the call when nothing matches", async () => {
    const fake = new FakeTerminalBridge({ sessions: [session("owner-p1", "p1", "owner")] });
    expect(await fake.closeProject("p1", "task-low")).toBe(0);
    expect(fake.sessions[0].state).toBe("running");
    expect(fake.closeProjectCalls).toEqual([{ projectId: "p1", profile: "task-low" }]);
  });
});
