import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App, fmt } from "./App";
import { FakeBridge } from "./api/bridge";
import type { ConversationItem, DccEvent, Snapshot } from "./api/types";
import { stateVisual, UI_STATES } from "./design/states";
import { stateCounts } from "./views/MissionControl";
import { buildTurns, SafeMarkdown } from "./views/PrincipalWorkspace";

const sup = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: "abc" };
const snap: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: sup, tasks_source: "sqlite (authoritative)",
  tasks: [
    { id: "T1", state: "RUNNING", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [], priority: 50, model: null, session_id: null, started: null, write_scope: null },
    { id: "T2", state: "READY", attempts: 0, branch: "t2", base: "main", worktree: null, depends_on: ["T1", "X"], priority: 50, model: null, session_id: null, started: null, write_scope: null },
    { id: "T3", state: "WORKER_FAILED", attempts: 2, branch: "t3", base: "main", worktree: null, depends_on: [], priority: 50, model: null, session_id: null, started: null, write_scope: null },
  ],
  runs: [], head_seq: 1, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: "deepseek/deepseek-flash", architect_model: "opus", max_workers: 3, auto_architect: true, source: "configuration, not an observation" },
};
const ev = (seq: number, kind: string, extra: Partial<DccEvent> = {}): DccEvent => ({
  seq, event_id: `e${seq}`, kind, observed_at_utc: new Date().toISOString(), recorded_at_utc: "t", project_id: "p1", mission_id: null,
  task_id: "T1", attempt: 1, run_id: null, source: "supervisor", actor_role: "supervisor", actor_id: null,
  provider: null, model: null, session_id: null, provenance: "supervisor_measured", visibility: "project_local",
  payload: {}, raw_ref: null, has_content: false, ...extra,
});
const project = { id: "p1", name: "Project One", repo: null, base_branch: "main", supervisor: sup, event_store: true, head_seq: 1 };

function bridgeWith(overrides: Partial<Snapshot> = {}) {
  return new FakeBridge({ projects: [project], snapshots: { p1: { ...snap, ...overrides } }, events: { p1: [ev(1, "task.created")] } });
}

afterEach(() => {
  cleanup();
  try { localStorage.clear(); } catch { /* no storage */ }
});

describe("design system", () => {
  it("maps every harness state, and anything unknown never looks like success", () => {
    expect(stateVisual("MERGED").ui).toBe("integrated");
    expect(stateVisual("WORKER_DONE").ui).toBe("submitted");
    expect(stateVisual("SOMETHING_NEW").ui).toBe("unknown");
    expect(stateVisual(undefined).tone).toBe("faint");
    const labels = new Set(UI_STATES.map((s) => s));
    expect(labels.size).toBe(11);
  });

  it("V01: no colour literals outside tokens.css", () => {
    const files = import.meta.glob(["./**/*.{ts,tsx,css}", "!./**/*.test.tsx", "!./design/tokens.css"],
                                   { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    expect(Object.keys(files).length).toBeGreaterThan(10);
    const offenders = Object.entries(files)
      .filter(([, src]) => /#[0-9a-fA-F]{3,8}\b|rgba?\(/.test(src.replace(/\/\/.*$/gm, "")))
      .map(([p]) => p);
    expect(offenders).toEqual([]);
  });
});

describe("App shell", () => {
  it("shows mission control with real counts, team, attention and unknowns", async () => {
    render(<App bridge={bridgeWith()} />);
    expect(await screen.findByText("Needs attention")).toBeTruthy();
    expect(screen.getAllByText(/T3 failed/).length).toBeGreaterThan(0);
    expect(screen.getByText("Principal engineer")).toBeTruthy();
    expect(stateCounts(snap.tasks).map(([s]) => s)).toEqual(["failed", "active", "waiting"]);
    expect(fmt(null)).toBe("unknown");
  });

  it("navigates sections by rail and Alt+number and keeps the health bar", async () => {
    render(<App bridge={bridgeWith()} />);
    await screen.findByText("Needs attention");
    fireEvent.click(screen.getByRole("button", { name: "Activity" }));
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Activity");
    fireEvent.keyDown(window, { key: "2", altKey: true });
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Principal");
    expect(screen.getByLabelText("Message to the principal")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^Operations:/ }));
    expect(document.querySelector(".health")).toBeTruthy();
  });

  it("toggles the theme with Ctrl+Shift+L", async () => {
    render(<App bridge={bridgeWith()} />);
    await screen.findByText("Needs attention");
    const before = document.documentElement.dataset.theme;
    fireEvent.keyDown(window, { key: "L", ctrlKey: true, shiftKey: true });
    expect(document.documentElement.dataset.theme).not.toBe(before);
  });

  it("controls submit durable commands and report 'accepted', never 'executed'", async () => {
    const b = bridgeWith();
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.click(screen.getByRole("button", { name: /^Operations:/ }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Pause/ })); });
    expect(b.submitted.map((s) => s.kind)).toEqual(["pause"]);
    expect((await screen.findAllByText("accepted (not yet executed)")).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /Emergency stop/ }));
    expect(b.submitted.length).toBe(1);                                   // needs confirmation first
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Confirm" })); });
    expect(b.submitted.map((s) => s.kind)).toEqual(["pause", "emergency_stop"]);
  });

  it("sends an owner message from the principal workspace as a command", async () => {
    const b = bridgeWith();
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.keyDown(window, { key: "2", altKey: true });
    fireEvent.change(screen.getByLabelText("Message to the principal"), { target: { value: "Status please" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Send/ })); });
    expect(b.submitted[0]).toMatchObject({ kind: "owner_message", args: { text: "Status please", mode: "message" } });
  });

  it("shows the auth hold prominently", async () => {
    render(<App bridge={bridgeWith({ auth_hold: "claude: unexpected api key source" })} />);
    expect(await screen.findAllByText(/unexpected api key source/)).toBeTruthy();
  });

  it("offers to start the local API when it is unreachable", async () => {
    localStorage.setItem("dcc-api-autostart", "off"); // the automatic start has its own tests below
    const b = bridgeWith();
    b.projects = async () => { throw new Error("API unreachable"); };
    render(<App bridge={b} />);
    const btn = await screen.findByRole("button", { name: "Start local API" });
    expect(screen.queryByText("Needs attention")).toBeNull();               // no stale project view under the offline card
    await act(async () => { fireEvent.click(btn); });
    expect(b.controls).toEqual([{ action: "api_start", projectId: undefined }]);
  });
});

describe("desktop-owned API lifecycle (T8B)", () => {
  it("auto-starts the local API exactly once at launch when it is unreachable", async () => {
    const b = bridgeWith();
    b.projects = async () => { throw new Error("API unreachable"); };
    render(<App bridge={b} />);
    expect(await screen.findByText("Starting local API…")).toBeTruthy();
    expect(b.controls.filter((c) => c.action === "api_start")).toHaveLength(1);
  });

  it("never repeats the automatic start after a failure, across polls; the manual button still works", async () => {
    vi.useFakeTimers();
    try {
      const b = bridgeWith();
      b.projects = async () => { throw new Error("API unreachable"); };
      b.controlErrors = { api_start: "could not start the API" };
      render(<App bridge={b} />);
      await act(async () => { await vi.advanceTimersByTimeAsync(0); });
      expect(b.controls.filter((c) => c.action === "api_start")).toHaveLength(1);

      // Two more 5 s polls keep failing: the one-per-launch latch must hold.
      await act(async () => { await vi.advanceTimersByTimeAsync(11_000); });
      expect(b.controls.filter((c) => c.action === "api_start")).toHaveLength(1);

      const button = screen.getByRole("button", { name: "Start local API" });
      await act(async () => { fireEvent.click(button); });
      expect(b.controls.filter((c) => c.action === "api_start")).toHaveLength(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not auto-start when the setting is off", async () => {
    localStorage.setItem("dcc-api-autostart", "off");
    const b = bridgeWith();
    b.projects = async () => { throw new Error("API unreachable"); };
    render(<App bridge={b} />);
    await screen.findByRole("button", { name: "Start local API" });
    expect(b.controls.filter((c) => c.action === "api_start")).toHaveLength(0);
  });

  it("never auto-starts when the API is reachable at launch", async () => {
    const b = bridgeWith();
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    expect(b.controls.filter((c) => c.action === "api_start")).toHaveLength(0);
  });

  it("offers 'Restart local API' in the palette when reachable and issues api_restart", async () => {
    const b = bridgeWith();
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const option = await screen.findByRole("option", { name: /Restart local API/ });
    await act(async () => { fireEvent.click(option); });
    expect(b.controls.filter((c) => c.action === "api_restart")).toHaveLength(1);
  });

  it("toggles the automatic API start setting from the palette", async () => {
    const b = bridgeWith();
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const option = await screen.findByRole("option", { name: /Turn off automatic API start/ });
    await act(async () => { fireEvent.click(option); });
    expect(localStorage.getItem("dcc-api-autostart")).toBe("off");
  });

  it("restarts the API from the stale-runtime warning", async () => {
    const b = bridgeWith({ api_runtime: { serving: "rt-old", promoted: "rt-new", stale: true } });
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.click(screen.getByRole("button", { name: /^Operations:/ }));
    const button = await screen.findByRole("button", { name: "Restart API" });
    await act(async () => { fireEvent.click(button); });
    expect(b.controls.filter((c) => c.action === "api_restart")).toHaveLength(1);
  });
});

describe("principal workspace", () => {
  const item = (seq: number, kind: string, role: string, extra: Partial<ConversationItem> = {}): ConversationItem => ({
    ...ev(seq, kind, { actor_role: role }), content: null, trust: null, ...extra,
  } as ConversationItem);

  it("folds tool calls into one group between owner and principal turns", () => {
    const turns = buildTurns([
      item(1, "owner.instruction", "owner", { content: "hi", payload: { message_id: "M1", mode: "message" } }),
      item(2, "session.started", "principal", { model: "claude-opus-5-5" }),
      item(3, "tool.started", "principal", { payload: { tool: "Bash", call_id: "c1" } }),
      item(4, "tool.completed", "principal", { payload: { tool: "Bash", call_id: "c1", status: "completed" } }),
      item(5, "tool.started", "principal", { payload: { tool: "Read", call_id: "c2" } }),
      item(6, "message.final", "principal", { content: "**Done**", model: "claude-opus-5-5" }),
    ]);
    expect(turns.map((t) => t.type)).toEqual(["owner", "session", "tools", "principal"]);
    const tools = turns[2];
    expect(tools.type === "tools" && tools.tools.map((x) => [x.name, x.status])).toEqual([["Bash", "completed"], ["Read", null]]);
  });

  it("renders untrusted markdown without HTML, scripts or live links", () => {
    const { container } = render(<SafeMarkdown text={'# Title\n\n<script>alert(1)</script><b>raw</b>\n\n[click](https://evil.example) ![x](https://evil.example/a.png)\n\n| a | b |\n|---|---|\n| 1 | 2 |'} />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(within(container).getByText("Title")).toBeTruthy();
    expect(container.querySelector("table")).toBeTruthy();
  });
});

describe("R5 sections: Team, Quality, Settings", () => {
  // jsdom lacks the measurement APIs @xyflow/react touches; stub them only for this suite (as TeamView.test does).
  class ResizeObserverStub { observe(): void {} unobserve(): void {} disconnect(): void {} }
  class DOMMatrixReadOnlyStub { m22 = 1; }
  Object.defineProperty(globalThis, "ResizeObserver", { value: ResizeObserverStub, writable: true, configurable: true });
  Object.defineProperty(window, "DOMMatrixReadOnly", { value: DOMMatrixReadOnlyStub, writable: true, configurable: true });

  afterEach(() => {
    try { localStorage.clear(); } catch { /* no storage */ }
    delete document.documentElement.dataset.motion;
  });

  const run = { run_id: "T1-1", task_id: "T1", attempt: 1, role: "worker", provider: "kilo", model: "deepseek/deepseek-flash",
                session_id: null, started_utc: "2026-12-04T10:00:00Z", ended_utc: null, exit_code: null, last_seq: 1 };

  it("groups the sections in the sidebar and opens them with Alt+number", async () => {
    render(<App bridge={bridgeWith()} />);
    await screen.findByText("Needs attention");
    const rail = screen.getByRole("navigation", { name: "Sections" });
    for (const name of ["Team", "Quality", "Settings"]) expect(within(rail).getByRole("button", { name })).toBeTruthy();
    fireEvent.keyDown(window, { key: "3", altKey: true });
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Team");
    fireEvent.keyDown(window, { key: "8", altKey: true });
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Quality");
    fireEvent.keyDown(window, { key: "9", altKey: true });
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Projects");
    fireEvent.keyDown(window, { key: "0", altKey: true });                // no tenth section: stays put
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Projects");
  });

  it("Team: opening a task's latest run switches to Runs & review with that run selected", async () => {
    render(<App bridge={bridgeWith({ runs: [run] })} />);
    await screen.findByText("Needs attention");
    fireEvent.keyDown(window, { key: "3", altKey: true });
    const members = screen.getByRole("region", { name: "Team members" });
    fireEvent.click(within(members).getByRole("button", { name: /^T1, .*latest run T1-1/ }));
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Runs & review");
    const runs = screen.getByRole("list", { name: "Runs" });
    expect(within(runs).getByRole("button", { current: true }).textContent).toContain("T1-1");
  });

  it("Quality: figures come from the retained events and state their source, without percentages", async () => {
    const merged = ev(2, "task.transition", { payload: { from_state: "ACCEPTED", to_state: "MERGED", by: "principal" } });
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created"), merged] } });
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.keyDown(window, { key: "8", altKey: true });
    expect(await screen.findByText(/Source: 1 task\.transition event \(to MERGED\), seq 2/)).toBeTruthy();
    expect(screen.getByText("No corrections after review in the retained events")).toBeTruthy();
    expect(screen.getByRole("main").textContent).not.toContain("%");
  });

  it("Settings: theme and reduced motion apply to the document and persist; shortcuts come from the App", async () => {
    render(<App bridge={bridgeWith()} />);
    await screen.findByText("Needs attention");
    fireEvent.click(within(screen.getByRole("navigation", { name: "Sections" })).getByRole("button", { name: "Settings" }));
    fireEvent.click(screen.getByRole("radio", { name: "Light" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem("dcc-theme")).toBe("light");
    fireEvent.click(screen.getByRole("radio", { name: "Reduce motion" }));
    expect(document.documentElement.dataset.motion).toBe("reduce");
    expect(localStorage.getItem("dcc-motion")).toBe("reduce");
    fireEvent.click(screen.getByRole("radio", { name: "Follow system" }));
    expect(document.documentElement.dataset.motion).toBeUndefined();
    expect(screen.getByText("Open Team")).toBeTruthy();
    expect(screen.getByText("off — consultation not authorized by the owner (D14)")).toBeTruthy();
    expect(screen.getByText("deepseek/deepseek-flash")).toBeTruthy();
  });
});

// Night audit 2026-12-10: the usage report panel and the guide must be reachable in the running app, not only in their
// own tests (the panel shipped unmounted because App gave UsageView no bridge).
describe("wiring of night features", () => {
  it("shows the server usage report in Usage and the Getting started guide", async () => {
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      usageReportInfo: { p1: { totals: { steps: 1, input_tokens: 10, output_tokens: 5, reasoning_tokens: 0, cache_read_tokens: 0,
        cache_write_tokens: 0, tokens_label: "measured", cost: 0.0305, cost_label: "estimated (Kilo price table)" },
        by_role: {}, by_model: {}, by_task: {}, notes: [] } } });
    render(<App bridge={b} />);
    const rail = await screen.findByRole("navigation", { name: "Sections" });
    fireEvent.click(within(rail).getByRole("button", { name: "Usage" }));
    expect((await screen.findAllByText(/estimated \(Kilo price table\)/)).length).toBeGreaterThan(0);
    fireEvent.click(within(rail).getByRole("button", { name: "Getting started" }));
    expect(await screen.findByText(/Writing a good goal/i)).toBeTruthy();
  });

  // D187: Autopilot is reachable; Start (after an ok check and confirmation) sends one mission with the run limit.
  it("starts Autopilot with the owner command autopilot_start and the run limit (D188)", async () => {
    const ok = { ok: true, items: [{ key: "run_until", label: "Run limit", state: "ok" as const, detail: "Set." }] };
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      preflightInfo: { p1: ok } });
    render(<App bridge={b} />);
    const rail = await screen.findByRole("navigation", { name: "Sections" });
    fireEvent.click(within(rail).getByRole("button", { name: "Autopilot" }));
    fireEvent.change(await screen.findByLabelText("What should NEXUS work on?"), { target: { value: "Finish the console" } });
    fireEvent.click(screen.getByLabelText("A number of hours"));
    fireEvent.change(screen.getByLabelText("Hours"), { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: "Check before starting" }));
    await screen.findByRole("list", { name: "Checks before starting" });
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    fireEvent.click(within(screen.getByRole("alertdialog", { name: "Confirm Autopilot start" }))
      .getByRole("button", { name: "Confirm start" }));
    await waitFor(() => expect(b.submitted.filter((c) => c.kind === "autopilot_start")).toHaveLength(1));
    const sent = b.submitted.find((c) => c.kind === "autopilot_start")!;
    expect(sent.args).toEqual({ mission: "Finish the console", run_until: "hours", hours: 6 });
    expect(b.submitted.some((c) => c.kind === "owner_message")).toBe(false);
  });

  it("offers the work-profile switch on Mission Control and Report a problem in the header (D190)", async () => {
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      honestStatusInfo: { p1: { state: "idle", headline: "Idle",
        who: { principal: null, workers: [] }, start_mission: { state: "ok", text: "Ready" }, blockers: [] } } });
    render(<App bridge={b} />);
    expect((await screen.findAllByRole("button", { name: /I'm working/ })).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("button", { name: /Report a problem/ }).length).toBeGreaterThan(0);
  });

  it("offers the principal's console controls on the Principal page (D191, CC1)", async () => {
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      honestStatusInfo: { p1: { state: "working", headline: "Working",
        who: { principal: { model: "opus", kind: "headless", account: "team" }, workers: [] },
        start_mission: { state: "queue", text: "Queued" }, blockers: [] } } });
    render(<App bridge={b} />);
    const rail = await screen.findByRole("navigation", { name: "Sections" });
    fireEvent.click(within(rail).getByRole("button", { name: "Principal" }));
    expect((await screen.findAllByRole("button", { name: /Pause the principal/ })).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("button", { name: /Stop the current activation/ }).length).toBeGreaterThan(0);
  });

  it("shows an active Autopilot run and ends it with a confirmed I'm back (D188)", async () => {
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      honestStatusInfo: { p1: { state: "working", headline: "Working",
        who: { principal: { model: "opus", kind: "headless", account: "team" }, workers: [] },
        start_mission: { state: "queue", text: "Queued" }, blockers: [],
        autopilot: { active: true, kind: "hours", limit: "6 hours, until Tue 07:00 UTC", until_utc: "2026-12-15T07:00:00Z",
          started_utc: "2026-12-15T01:00:00Z", ended_utc: null, end_reason: null } } } });
    render(<App bridge={b} />);
    const rail = await screen.findByRole("navigation", { name: "Sections" });
    fireEvent.click(within(rail).getByRole("button", { name: "Autopilot" }));
    expect(await screen.findByText("Autopilot is running until 6 hours, until Tue 07:00 UTC.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "I'm back" }));
    expect(b.submitted.some((c) => c.kind === "autopilot_end")).toBe(false);          // asks first
    fireEvent.click(screen.getByRole("button", { name: "Confirm: I'm back" }));
    await waitFor(() => expect(b.submitted.filter((c) => c.kind === "autopilot_end")).toHaveLength(1));
  });

  // D184: the banner shows this project's and global alerts; Dismiss on an information alert sends the owner command.
  it("dismisses an information alert through the owner command and hides other projects' alerts (D184)", async () => {
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      alertsInfo: { alerts: [
        { id: "note-1", since: "2026-12-15T00:00:00Z", message: "A note for you\nDetails.", severity: "info", project: "p1" },
        { id: "other-1", since: "2026-12-15T00:00:00Z", message: "Another project's alert", severity: "action", project: "zz" },
      ] } });
    render(<App bridge={b} />);
    expect(await screen.findByText("A note for you")).toBeTruthy();
    await waitFor(() => expect(screen.queryByText("Another project's alert")).toBeNull());   // once p1 is selected
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => expect(b.submitted.some((c) => c.kind === "dismiss_alert" && c.args.id === "note-1")).toBe(true));
  });

  // D178: Resume acts on the cause of the state, labelled with what it resumes; one case per state.
  const RESUME_CASES: [string, "autonomy" | "project" | "principal_paused" | "principal_limit", string,
    (b: FakeBridge) => boolean][] = [
    ["Paused by you (update)", "autonomy", "Resume all autonomy", (b) => b.controls.some((c) => c.action === "autonomy_resume")],
    ["Paused by the project (x)", "project", "Resume this project", (b) => b.submitted.some((c) => c.kind === "resume")],
    ["Principal paused by you (x)", "principal_paused", "Resume the principal",
      (b) => b.submitted.some((c) => c.kind === "set_activation_allowance" && c.args.paused === false)],
    ["Parked until 09:00 UTC (the Claude weekly_reserve limit)", "principal_limit", "Lift the limit park now",
      (b) => b.submitted.some((c) => c.kind === "resume_principal")],
  ];
  for (const [headline, target, label, acted] of RESUME_CASES) {
    it(`Resume acts on its cause: ${target} (D178)`, async () => {
      const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
        honestStatusInfo: { p1: { state: "parked", headline,
          who: { principal: { model: "opus", kind: "headless", account: "team" }, workers: [] },
          start_mission: { state: "warn", text: "Paused: resume before starting a mission" },
          blockers: [], resume: { target, label } } } });
      render(<App bridge={b} />);
      expect((await screen.findAllByText(headline)).length).toBeGreaterThan(0);
      expect(screen.queryByText(/ready for the next mission/i)).toBeNull();
      fireEvent.click((await screen.findAllByRole("button", { name: label }))[0]);
      fireEvent.click(await screen.findByRole("button", { name: "Confirm resume" }));
      await waitFor(() => expect(acted(b)).toBe(true));
      const wrong = RESUME_CASES.filter(([, t]) => t !== target).map(([, , , f]) => f);
      expect(wrong.some((f) => f(b))).toBe(false);               // never a different cause's action
    });
  }

  it("shows the selected project's repository state on Projects (N05 mounted)", async () => {
    const b = new FakeBridge({ projects: [project], snapshots: { p1: snap }, events: { p1: [ev(1, "task.created")] },
      gitStateInfo: { p1: { branch: "main", head: "abc1234", dirty_files: 2, remote: { name: "origin", url: "https://example.invalid/r.git" },
        upstream: "origin/main", ahead: 0, behind: 0, main: { exists: true, ahead_of_integration: 0, behind_integration: 1 },
        integration: { exists: true, ahead: 1, behind: 0 }, last_fetch_utc: null, errors: [] } } });
    render(<App bridge={b} />);
    const rail = await screen.findByRole("navigation", { name: "Sections" });
    fireEvent.click(within(rail).getByRole("button", { name: "Projects" }));
    expect(await screen.findByText("Repository state")).toBeTruthy();
    expect((await screen.findAllByText("Merge to main")).length).toBeGreaterThan(0);  // N02 mounted
    expect((await screen.findAllByText("Set up a project")).length).toBeGreaterThan(0);  // N04 mounted (D172)
    expect((await screen.findAllByText("Where your work landed")).length).toBeGreaterThan(0);  // N29
    expect((await screen.findAllByLabelText("Integration review")).length).toBeGreaterThan(0);  // N01
    expect((await screen.findAllByLabelText("Your actions")).length).toBeGreaterThan(0);  // N47
    expect((await screen.findAllByLabelText("Today")).length).toBeGreaterThan(0);  // N24 in the header
    fireEvent.click(within(rail).getByRole("button", { name: "Principal" }));
    expect((await screen.findAllByLabelText("Mission readiness")).length).toBeGreaterThan(0);  // N23
    fireEvent.click(within(rail).getByRole("button", { name: "Handback" }));
    expect(await screen.findByText("Your morning check")).toBeTruthy();  // N61 with N25, N40, N17
    fireEvent.click(within(rail).getByRole("button", { name: "Team" }));
    expect((await screen.findAllByText("Who is active")).length).toBeGreaterThan(0);  // N15 mounted
    fireEvent.click(within(rail).getByRole("button", { name: "Connections" }));
    expect((await screen.findAllByText("Claude accounts")).length).toBeGreaterThan(0);  // N07 mounted
    expect((await screen.findAllByText("DeepSeek balance")).length).toBeGreaterThan(0);  // N08 mounted
  });
});
