// S6: Mission Control with the honest status prop. The team card's idle line uses the honest headline (never
// "ready" while the state is not idle), and the Start-a-mission control follows `startMissionNotice`: queue shows
// the queue text under the button, warn asks the confirmation question first. Without the prop nothing changes.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { HonestStatus } from "../api/bridge";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { MissionControl } from "./MissionControl";

afterEach(cleanup);

function task(id: string, state: string): TaskView {
  return {
    id, state, attempts: 1, branch: id.toLowerCase(), base: "main", worktree: null, depends_on: [],
    priority: 50, model: null, session_id: null, started: null, write_scope: null,
  };
}

function snapshot(over: Partial<Snapshot> = {}): Snapshot {
  return {
    api_version: 1, project_id: "p1", generated_at_utc: "2026-12-10T00:00:00Z",
    supervisor: { running: true, pid: 7, last_tick: null, paused: false, stop_requested: false, runtime: "py 3.12" },
    tasks: [], tasks_source: "tasks.json (authoritative)", runs: [], head_seq: 0, drift: [], lease: null, auth_hold: null,
    configured: { worker_model: "deepseek/flash", architect_model: "opus", max_workers: 2, auto_architect: false, source: "configuration" },
    ...over,
  };
}

function honest(over: Partial<HonestStatus> = {}): HonestStatus {
  return {
    state: "idle",
    headline: "Idle: nothing is waiting",
    who: { principal: null, workers: [] },
    start_mission: { state: "ok", text: "A mission can start now" },
    blockers: [],
    ...over,
  };
}

type View = "principal" | "plan" | "runs" | "activity" | "team" | "quality";

function renderMission(opts: { snapshot?: Snapshot; events?: DccEvent[]; honest?: HonestStatus | null } = {}) {
  const onOpen = vi.fn<(view: View) => void>();
  const view = render(
    <MissionControl
      snapshot={opts.snapshot ?? snapshot()}
      events={opts.events ?? []}
      liveSeqs={new Set()}
      onOpen={onOpen}
      honest={opts.honest}
    />,
  );
  return { ...view, onOpen };
}

describe("MissionControl with an honest status", () => {
  it("uses the honest headline for the idle line and never says ready while parked", () => {
    const parked = honest({
      state: "parked",
      headline: "Parked until 09:00 UTC (usage limit)",
      start_mission: { state: "queue", text: "Will start at 09:00 UTC" },
    });
    const { onOpen } = renderMission({ honest: parked });

    expect(screen.queryByText(/ready/i)).toBeNull();
    expect(screen.queryByText("Everyone is idle — ready for the next mission")).toBeNull();
    expect(screen.getByText("Parked until 09:00 UTC (usage limit)")).toBeTruthy();

    const button = screen.getByRole("button", { name: "Queue the mission" });
    expect(screen.getByText("Will start at 09:00 UTC")).toBeTruthy();
    fireEvent.click(button);
    expect(onOpen).toHaveBeenCalledWith("principal");
  });

  it("asks the warning question before starting when the honest status warns", () => {
    const warned = honest({
      state: "stuck",
      headline: "Stuck: nothing has moved for 20 min; principal must act",
      start_mission: { state: "warn", text: "Stuck: someone must act before a mission can start" },
    });
    const { onOpen } = renderMission({ honest: warned });

    expect(screen.queryByText(/ready/i)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Start a mission" }));
    expect(onOpen).not.toHaveBeenCalled();

    const dialog = screen.getByRole("alertdialog", { name: "Confirm starting a mission" });
    expect(dialog.textContent).toContain("Stuck: someone must act before a mission can start?");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(onOpen).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Start a mission" }));
    fireEvent.click(within(screen.getByRole("alertdialog", { name: "Confirm starting a mission" }))
      .getByRole("button", { name: "Confirm start" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onOpen).toHaveBeenCalledWith("principal");
  });

  it("starts directly when the honest status is ok", () => {
    const { onOpen } = renderMission({ honest: honest() });

    expect(screen.getByText("Idle: nothing is waiting")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Start a mission" }));
    expect(onOpen).toHaveBeenCalledWith("principal");
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("keeps today's idle text and Start a mission button without the honest prop", () => {
    const { onOpen } = renderMission();

    expect(screen.getByText("Everyone is idle — ready for the next mission")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Start a mission" }));
    expect(onOpen).toHaveBeenCalledWith("principal");
  });

  it("keeps the queued wording even when a mission already exists", () => {
    const mission: DccEvent = {
      seq: 5, event_id: "e5", kind: "owner.instruction", observed_at_utc: "2026-12-09T12:00:00Z",
      recorded_at_utc: "2026-12-09T12:00:00Z", project_id: "p1", mission_id: null, task_id: null, attempt: null,
      run_id: null, source: "supervisor", actor_role: "owner", actor_id: null, provider: null, model: null,
      session_id: null, provenance: "supervisor_measured", visibility: "project_local", payload: {}, raw_ref: null,
      has_content: false,
    };
    renderMission({
      events: [mission],
      snapshot: snapshot({ tasks: [task("T1", "MERGED")] }),
      honest: honest({
        state: "parked",
        headline: "Parked until 09:00 UTC (usage limit)",
        start_mission: { state: "queue", text: "Will start at 09:00 UTC" },
      }),
    });

    expect(screen.getByRole("button", { name: "Queue the mission" })).toBeTruthy();
    expect(screen.getByText("Will start at 09:00 UTC")).toBeTruthy();
    expect(screen.queryByText(/ready/i)).toBeNull();
  });
});
