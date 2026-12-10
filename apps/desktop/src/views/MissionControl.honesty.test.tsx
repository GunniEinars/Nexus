import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { MissionControl } from "./MissionControl";

const DAY = 24 * 60 * 60_000;
const DISMISS_KEY = "dcc.missionControl.dismissedAttention";

const isoAgo = (ms: number) => new Date(Date.now() - ms).toISOString();

function task(id: string, state: string, over: Partial<TaskView> = {}): TaskView {
  return {
    id, state, attempts: 1, branch: id.toLowerCase(), base: "main", worktree: null, depends_on: [],
    priority: 50, model: null, session_id: null, started: null, write_scope: null, ...over,
  };
}

function ev(seq: number, kind: string, over: Partial<DccEvent> = {}): DccEvent {
  const stamp = over.observed_at_utc ?? "2026-12-09T12:00:00Z";
  return {
    seq, event_id: `e${seq}`, kind, observed_at_utc: stamp, recorded_at_utc: stamp, project_id: "p1",
    mission_id: null, task_id: null, attempt: null, run_id: null, source: "supervisor", actor_role: "supervisor",
    actor_id: null, provider: null, model: null, session_id: null, provenance: "supervisor_measured",
    visibility: "project_local", payload: {}, raw_ref: null, has_content: false, ...over,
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

type View = "principal" | "plan" | "runs" | "activity" | "team" | "quality";

function renderMission(opts: { snapshot?: Snapshot; events?: DccEvent[] } = {}) {
  const onOpen = vi.fn<(view: View) => void>();
  const view = render(
    <MissionControl
      snapshot={opts.snapshot ?? snapshot()}
      events={opts.events ?? []}
      liveSeqs={new Set()}
      onOpen={onOpen}
    />,
  );
  return { ...view, onOpen };
}

const attention = () => screen.getByRole("region", { name: "Needs attention" });

function kpiValue(label: string): string | null | undefined {
  const card = screen.getByText(label, { selector: ".kpi-label" }).closest(".kpi");
  return card?.querySelector(".kpi-value")?.textContent;
}

function principalDoing(): string | null {
  return document.querySelector(".agent-card.role-principal .agent-doing")?.textContent ?? null;
}

beforeEach(() => {
  try { window.localStorage.clear(); } catch { /* no storage */ }
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  try { window.localStorage.clear(); } catch { /* no storage */ }
});

describe("Needs attention speaks plain English", () => {
  it("says a HOLD task is on hold, never the raw state word", () => {
    renderMission({ snapshot: snapshot({ tasks: [task("Q-AC", "HOLD")] }) });

    expect(within(attention()).getByText("Q-AC is on hold")).toBeTruthy();
    expect(within(attention()).queryByText("Q-AC is hold")).toBeNull();
  });

  it("says a PARKED task is paused", () => {
    renderMission({ snapshot: snapshot({ tasks: [task("Q-AC", "PARKED")] }) });

    expect(within(attention()).getByText("Q-AC is paused")).toBeTruthy();
    expect(within(attention()).queryByText(/Q-AC is parked/i)).toBeNull();
  });

  it("names the plan-approval reason when a task belongs to an open plan hold", () => {
    renderMission({
      snapshot: snapshot({ tasks: [task("Q-AC", "HOLD")] }),
      events: [
        ev(1, "legacy.plan_hold_opened", { payload: { message_id: "M1" } }),
        ev(2, "task.created", { task_id: "Q-AC", payload: { state: "HOLD" } }),
      ],
    });

    expect(within(attention()).getByText("Q-AC is held for plan approval")).toBeTruthy();
  });

  it("adds the recorded provider reason when one is known", () => {
    renderMission({
      snapshot: snapshot({ tasks: [task("Q-AC", "HOLD")] }),
      events: [
        ev(1, "provider_out_of_credit", {
          task_id: "Q-AC",
          payload: { message: "DeepSeek credit exhausted: top up to continue" },
        }),
      ],
    });

    expect(within(attention()).getByText("Q-AC is on hold — DeepSeek credit exhausted: top up to continue")).toBeTruthy();
  });

  it("keeps the failed-task sentence human and free of raw state names", () => {
    renderMission({ snapshot: snapshot({ tasks: [task("Q-AC", "WORKER_FAILED")] }) });

    expect(within(attention()).getByText("Q-AC failed — needs principal review")).toBeTruthy();
    expect(within(attention()).queryByText(/WORKER_FAILED/)).toBeNull();
  });

  it("says the principal cannot start instead of naming an auth hold", () => {
    renderMission({ snapshot: snapshot({ auth_hold: "route mismatch" }) });

    expect(within(attention()).getByText("The principal cannot start right now: route mismatch")).toBeTruthy();
    expect(within(attention()).queryByText(/Principal activations halted/)).toBeNull();
  });

  it("counts task-list differences instead of printing raw drift entries", () => {
    renderMission({ snapshot: snapshot({ drift: ["T1 state MERGED vs WORKER_DONE"] }) });

    expect(within(attention()).getByText("The task list and the event log disagree (1 difference)")).toBeTruthy();
    expect(within(attention()).queryByText(/State drift/)).toBeNull();
  });
});

describe("dismiss an old attention item here only", () => {
  it("offers Dismiss only for an item older than 24 hours", () => {
    renderMission({
      snapshot: snapshot({
        tasks: [
          task("Q-OLD", "HOLD", { started: isoAgo(2 * DAY) }),
          task("Q-NEW", "HOLD", { started: isoAgo(60_000) }),
        ],
      }),
    });

    const buttons = within(attention()).getAllByRole("button", { name: /^Dismiss/ });
    expect(buttons).toHaveLength(1);
    expect(buttons[0].getAttribute("aria-label")).toBe("Dismiss Q-OLD is on hold");
  });

  it("hides the item, remembers it in localStorage and changes no NEXUS state", () => {
    const started = isoAgo(2 * DAY);
    const { onOpen } = renderMission({
      snapshot: snapshot({ tasks: [task("Q-AC", "HOLD", { started })] }),
    });

    fireEvent.click(screen.getByRole("button", { name: "Dismiss Q-AC is on hold" }));

    expect(screen.queryByText("Q-AC is on hold")).toBeNull();
    expect(within(attention()).getByText(/1 older item hidden here/)).toBeTruthy();
    expect(onOpen).not.toHaveBeenCalled();
    // The underlying item is still counted: dismissing never makes the dashboard look resolved.
    expect(kpiValue("Attention items")).toBe("1");
    expect(JSON.parse(window.localStorage.getItem(DISMISS_KEY) ?? "[]")).toContain(`p1::Q-AC::${started}`);
  });

  it("remembers a dismissal from an earlier visit", () => {
    const started = isoAgo(2 * DAY);
    window.localStorage.setItem(DISMISS_KEY, JSON.stringify([`p1::Q-AC::${started}`]));
    renderMission({ snapshot: snapshot({ tasks: [task("Q-AC", "HOLD", { started })] }) });

    expect(screen.queryByText("Q-AC is on hold")).toBeNull();
    expect(within(attention()).getByText(/1 older item hidden here/)).toBeTruthy();
  });

  it("does not hide a newer problem on a task the owner dismissed before", () => {
    const oldStart = isoAgo(2 * DAY);
    const { unmount } = renderMission({
      snapshot: snapshot({ tasks: [task("Q-AC", "HOLD", { started: oldStart })] }),
    });
    fireEvent.click(screen.getByRole("button", { name: "Dismiss Q-AC is on hold" }));
    unmount();

    renderMission({ snapshot: snapshot({ tasks: [task("Q-AC", "HOLD", { started: isoAgo(60_000) })] }) });

    expect(within(attention()).getByText("Q-AC is on hold")).toBeTruthy();
  });

  it("still hides the item when localStorage refuses access", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("denied"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("denied"); });
    renderMission({ snapshot: snapshot({ tasks: [task("Q-AC", "HOLD", { started: isoAgo(2 * DAY) })] }) });

    fireEvent.click(screen.getByRole("button", { name: "Dismiss Q-AC is on hold" }));

    expect(screen.queryByText("Q-AC is on hold")).toBeNull();
    expect(within(attention()).getByText(/1 older item hidden here/)).toBeTruthy();
  });
});

describe("the mission hero says what happened", () => {
  it("reports integrated changes when no mission was delivered", () => {
    renderMission({ snapshot: snapshot({ tasks: [task("T1", "MERGED"), task("T2", "MERGED")] }) });

    expect(screen.getByRole("heading", { level: 2, name: "2 changes integrated; no mission from you yet" })).toBeTruthy();
    expect(screen.queryByText("No mission delivered yet")).toBeNull();
  });

  it("uses the singular for one integrated change", () => {
    renderMission({ snapshot: snapshot({ tasks: [task("T1", "MERGED")] }) });

    expect(screen.getByRole("heading", { level: 2, name: "1 change integrated; no mission from you yet" })).toBeTruthy();
  });

  it("keeps the empty wording when nothing was integrated", () => {
    renderMission({ snapshot: snapshot({ tasks: [] }) });

    expect(screen.getByRole("heading", { level: 2, name: "No mission delivered yet" })).toBeTruthy();
  });
});

describe("the principal card tells the truth about automatic activation", () => {
  it("explains that automatic activation is off for this project", () => {
    renderMission({ snapshot: snapshot() });

    expect(principalDoing()).toBe(
      "The principal only works when you ask it to here — automatic activation is off for this project (Settings → Runtime)",
    );
    expect(screen.queryByText("idle — woken by handbacks and owner messages")).toBeNull();
  });

  it("keeps the current text when automatic activation is on", () => {
    renderMission({
      snapshot: snapshot({
        configured: { ...snapshot().configured, auto_architect: true },
      }),
    });

    expect(principalDoing()).toBe("idle — woken by handbacks and owner messages");
  });

  it("says neither claim when the setting is unknown (null)", () => {
    renderMission({
      snapshot: snapshot({
        configured: { ...snapshot().configured, auto_architect: null },
      }),
    });

    expect(principalDoing()).toBe("idle");
    expect(screen.queryByText(/automatic activation is off/)).toBeNull();
    expect(screen.queryByText(/woken by handbacks/)).toBeNull();
  });

  it("treats a setting missing from the snapshot as unknown", () => {
    const configured = { ...snapshot().configured } as Record<string, unknown>;
    delete configured.auto_architect;
    renderMission({
      snapshot: snapshot({ configured: configured as unknown as Snapshot["configured"] }),
    });

    expect(principalDoing()).toBe("idle");
    expect(screen.queryByText(/automatic activation is off/)).toBeNull();
    expect(screen.queryByText(/woken by handbacks/)).toBeNull();
  });
});
