import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ConversationItem, DccEvent, Snapshot, TaskView } from "../api/types";
import { MissionControl, missionTitle } from "./MissionControl";

afterEach(cleanup);

const R2 = "Delegated mission R2 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate PERSIST, second wave): workspace and harness groundwork.";

describe("missionTitle", () => {
  it("strips the delegated-mission provenance at the last `):`", () => {
    const { title, provenance } = missionTitle(R2);
    expect(title).toBe("Workspace and harness groundwork.");
    expect(provenance).toBe(
      "Delegated mission R2 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate PERSIST, second wave)",
    );
    expect(provenance!.endsWith(")")).toBe(true);
  });

  it("uses the last `):` when the first line has more than one", () => {
    const { title, provenance } = missionTitle("Delegated mission (note): first part (wave): the real title");
    expect(title).toBe("The real title");
    expect(provenance).toBe("Delegated mission (note): first part (wave)");
  });

  it("falls back to the first Markdown ATX heading", () => {
    expect(missionTitle("# Ship the release\n\nDetails follow.")).toEqual({ title: "Ship the release", provenance: null });
    expect(missionTitle("## Ship it ##\n\nDetails.")).toEqual({ title: "Ship it", provenance: null });
    // A heading anywhere in the text wins over the first sentence of the first line.
    expect(missionTitle("Please ship it.\n\n# Ship the release")).toEqual({ title: "Ship the release", provenance: null });
  });

  it("falls back to the first sentence of the first non-empty line", () => {
    expect(missionTitle("\n\n  Fix the crash. Then ship the release.")).toEqual({ title: "Fix the crash.", provenance: null });
    expect(missionTitle("Ship it! Then celebrate?")).toEqual({ title: "Ship it!", provenance: null });
    expect(missionTitle("No terminator here")).toEqual({ title: "No terminator here", provenance: null });
  });

  it("keeps a title of exactly 120 characters and caps longer ones at 120 with an ellipsis", () => {
    const exact = missionTitle(`Delegated mission (x): ${"a".repeat(120)}`).title;
    expect(exact).toHaveLength(120);
    expect(exact.endsWith("…")).toBe(false);
    expect(exact).toBe(`A${"a".repeat(119)}`);

    const capped = missionTitle(`Delegated mission (x): ${"a".repeat(130)}`).title;
    expect(capped).toHaveLength(120);
    expect(capped).toBe(`A${"a".repeat(118)}…`);
  });

  it("capitalises only a lowercase first letter and leaves every other start and the rest unchanged (D2)", () => {
    expect(missionTitle("Delegated mission (x): lowercase first").title).toBe("Lowercase first");
    expect(missionTitle("Delegated mission (x): Lowercase rest KEPT").title).toBe("Lowercase rest KEPT");
    expect(missionTitle("Delegated mission (x): 3 failures remain").title).toBe("3 failures remain");
    expect(missionTitle("Delegated mission (x): (parenthetical) start").title).toBe("(parenthetical) start");
    expect(missionTitle("Delegated mission (x):  lower then spaces").title).toBe("Lower then spaces");
  });

  it("returns an empty title for empty or whitespace-only input", () => {
    expect(missionTitle("")).toEqual({ title: "", provenance: null });
    expect(missionTitle("   \n\t\n  ")).toEqual({ title: "", provenance: null });
  });
});

function ev(seq: number, kind: string, over: Partial<DccEvent> = {}): DccEvent {
  const stamp = `2026-12-05T16:45:${String(seq % 60).padStart(2, "0")}Z`;
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: stamp,
    recorded_at_utc: stamp,
    project_id: "p1",
    mission_id: null,
    task_id: null,
    attempt: null,
    run_id: null,
    source: "supervisor",
    actor_role: "supervisor",
    actor_id: null,
    provider: null,
    model: null,
    session_id: null,
    provenance: "supervisor_measured",
    visibility: "project_local",
    payload: {},
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

function snapshot(tasks: TaskView[]): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "2026-12-05T16:46:00Z",
    supervisor: {
      running: true,
      pid: 4242,
      last_tick: "2026-12-05T16:46:00Z",
      paused: false,
      stop_requested: false,
      runtime: "python 3.12",
    },
    tasks,
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: 10,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: "deepseek/deepseek-flash",
      architect_model: "opus",
      max_workers: 3,
      auto_architect: false,
      source: "configuration, not an observation",
    },
  };
}

function renderMission(text: string) {
  const seq = 5;
  const mission = ev(seq, "owner.instruction");
  const item = { ...ev(seq, "owner.instruction"), content: text, trust: "untrusted" } as unknown as ConversationItem;
  const bridge = new FakeBridge({
    projects: [],
    snapshots: {},
    events: {},
    conversation: { p1: { items: [item], next_after: seq, messages: [] } },
  });
  render(
    <MissionControl snapshot={snapshot([])} events={[mission]} liveSeqs={new Set()} onOpen={vi.fn()} bridge={bridge} projectId="p1" />,
  );
}

describe("Mission Control hero title", () => {
  it("shows the short mission title and the provenance in muted text", async () => {
    renderMission(R2);

    expect(await screen.findByRole("heading", { level: 2, name: "Workspace and harness groundwork." })).toBeTruthy();
    const provenance = await screen.findByText(
      "Delegated mission R2 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate PERSIST, second wave)",
    );
    expect(provenance.className).toContain("muted");
    expect(provenance.className).toContain("small");
  });

  it("falls back to the existing default when the mission text has no title (D26)", async () => {
    renderMission("   \n\t\n  ");
    expect(await screen.findByRole("heading", { level: 2, name: "Owner mission in progress" })).toBeTruthy();
    expect(screen.queryByText(/Delegated mission/)).toBeNull();
  });
});
