import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CommandKind, ConversationItem, ConversationPage, DccEvent, Goal, GoalsInfo, Snapshot } from "../api/types";
import { PrincipalWorkspace, SafeMarkdown, TURN_PAGE } from "./PrincipalWorkspace";
import { recentIntegrations, teamNow } from "../principal/ContextPanel";
import { missionTextForGoal, planApprovalText } from "../goals/model";

const sup = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: "abc" };
const baseSnap: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: sup, tasks_source: "sqlite",
  tasks: [
    { id: "T1", state: "RUNNING", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [], priority: 50, model: null, session_id: null, started: null, write_scope: null },
    { id: "T2", state: "MERGED", attempts: 1, branch: "t2", base: "main", worktree: null, depends_on: [], priority: 50, model: null, session_id: null, started: null, write_scope: null },
  ],
  runs: [{ run_id: "r1", task_id: "T1", attempt: 1, role: "worker", provider: "kilo", model: "deepseek/flash", session_id: null,
           started_utc: null, ended_utc: null, exit_code: null, last_seq: 3 }],
  head_seq: 3, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: "w", architect_model: "opus", max_workers: 3, auto_architect: true, source: "configuration" },
};
const now = new Date().toISOString();
const ev = (seq: number, kind: string, extra: Partial<DccEvent> = {}): DccEvent => ({
  seq, event_id: `e${seq}`, kind, observed_at_utc: now, recorded_at_utc: now, project_id: "p1", mission_id: null,
  task_id: null, attempt: 1, run_id: null, source: "supervisor", actor_role: "supervisor", actor_id: null,
  provider: null, model: null, session_id: null, provenance: "supervisor_measured", visibility: "project_local",
  payload: {}, raw_ref: null, has_content: false, ...extra,
});
const item = (seq: number, kind: string, role: string, extra: Partial<ConversationItem> = {}): ConversationItem => ({
  ...ev(seq, kind, { actor_role: role }), content: null, trust: null, ...extra,
} as ConversationItem);

function makeGoal(over: Partial<Goal> & Pick<Goal, "goal_id" | "level" | "title">): Goal {
  return {
    parent_id: null, outcome: "Outcome", state: "active", priority: 50, responsible: "owner", spec: {}, limits: {},
    created_by: "owner", created_utc: "2026-12-05T10:00:00Z", updated_utc: "2026-12-05T10:00:00Z",
    completed_utc: null, blocked_reason: null, version: 1, criteria: [], depends_on: [], ...over,
  };
}

function setup(opts: {
  snap?: Partial<Snapshot>; conversation?: ConversationPage; events?: DccEvent[]; goals?: GoalsInfo;
} = {}) {
  const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {},
                                  conversation: opts.conversation ? { p1: opts.conversation } : undefined,
                                  goals: opts.goals ? { p1: opts.goals } : undefined });
  const calls: { kind: CommandKind; args?: Record<string, unknown> }[] = [];
  const submit = vi.fn(async (kind: CommandKind, args?: Record<string, unknown>) => { calls.push({ kind, args }); });
  const utils = render(<PrincipalWorkspace bridge={bridge} projectId="p1" snapshot={{ ...baseSnap, ...opts.snap }} liveTick={0}
                                           submit={submit} events={opts.events ?? []} />);
  return { ...utils, calls, submit, bridge };
}

function pngFile(name = "shot.png") {
  return new File(["IMAGEDATA"], name, { type: "image/png" });
}

function fillGoalForm(title = "Ship it", outcome = "It ships") {
  fireEvent.click(screen.getByRole("button", { name: "Goal" }));
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: title } });
  fireEvent.change(screen.getByLabelText("Outcome"), { target: { value: outcome } });
  fireEvent.click(screen.getByRole("button", { name: "Add criterion" }));
  fireEvent.change(screen.getByLabelText("Criterion 1 task"), { target: { value: "T1" } });
}

function renderWithSubmit(submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void) {
  const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
  return render(<PrincipalWorkspace bridge={bridge} projectId="p1" snapshot={baseSnap} liveTick={0} submit={submit} />);
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); try { window.localStorage.clear(); } catch { /* ignore */ } });

describe("principal workspace (Signal 2)", () => {
  it("empty state offers starter prompts that fill the composer and never send", async () => {
    const { calls } = setup();
    const starter = await screen.findByRole("button", { name: /Status report/ });
    fireEvent.click(starter);
    const ta = screen.getByLabelText("Message to the principal") as HTMLTextAreaElement;
    expect(ta.value).toMatch(/status report/i);
    expect(calls).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: /Plan a mission/ }));
    expect(screen.getByRole("button", { name: "Plan" }).getAttribute("aria-pressed")).toBe("true");
    expect(calls).toEqual([]);
  });

  it("sends with Ctrl+Enter in the selected mode and reports it as stored, not answered", async () => {
    const { calls } = setup();
    const ta = screen.getByLabelText("Message to the principal");
    fireEvent.click(screen.getByRole("button", { name: "Plan" }));
    fireEvent.change(ta, { target: { value: "  Build the parser  " } });
    await act(async () => { fireEvent.keyDown(ta, { key: "Enter", ctrlKey: true }); });
    expect(calls).toEqual([{ kind: "owner_message", args: { text: "Build the parser", mode: "plan" } }]);
    expect(screen.getByText(/Stored in the inbox/)).toBeTruthy();
    expect((ta as HTMLTextAreaElement).value).toBe("");
  });

  it("sends chat by default, plan with its helper, and a direct mission with Execute directly", async () => {
    const first = setup();
    let ta = screen.getByLabelText("Message to the principal");
    fireEvent.change(ta, { target: { value: "hello" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send" })); });
    expect(first.calls).toEqual([{ kind: "owner_message", args: { text: "hello", mode: "message" } }]);
    cleanup();

    const second = setup();
    fireEvent.click(screen.getByRole("button", { name: "Plan" }));
    expect(screen.getByText(
      "The principal proposes a plan (tasks, scopes, risks, verification) and does not start work until you approve it.",
    )).toBeTruthy();
    ta = screen.getByLabelText("Message to the principal");
    fireEvent.change(ta, { target: { value: "plan it" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send" })); });
    expect(second.calls).toEqual([{ kind: "owner_message", args: { text: "plan it", mode: "plan" } }]);
    cleanup();

    const third = setup();
    fireEvent.click(screen.getByRole("button", { name: "Plan" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Execute directly" }));
    expect(screen.getByText("Skips the plan: the principal plans, dispatches and integrates right away.")).toBeTruthy();
    ta = screen.getByLabelText("Message to the principal");
    fireEvent.change(ta, { target: { value: "go now" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send" })); });
    expect(third.calls).toEqual([{ kind: "owner_message", args: { text: "go now", mode: "mission" } }]);
  });

  it("labels owner turns by mode: message as chat, plan and mission as themselves", async () => {
    setup({ conversation: { next_after: 3, messages: [], items: [
      item(1, "owner.instruction", "owner", { content: "a", payload: { message_id: "M1", mode: "message" } }),
      item(2, "owner.instruction", "owner", { content: "b", payload: { message_id: "M2", mode: "plan" } }),
      item(3, "owner.instruction", "owner", { content: "c", payload: { message_id: "M3", mode: "mission" } }),
    ] } });
    expect(await screen.findByText("chat")).toBeTruthy();
    expect(screen.getByText("plan")).toBeTruthy();
    expect(screen.getByText("mission")).toBeTruthy();
  });

  it("offers Approve plan only on the answer to a plan turn and sends one mission", async () => {
    const { calls } = setup({ conversation: {
      next_after: 4,
      messages: [],
      items: [
        item(1, "owner.instruction", "owner", { content: "plan it", payload: { message_id: "M1", mode: "plan" } }),
        item(2, "message.final", "principal", { content: "the plan", model: "m" }),
        item(3, "owner.instruction", "owner", { content: "chat", payload: { message_id: "M2", mode: "message" } }),
        item(4, "message.final", "principal", { content: "the chat answer", model: "m" }),
      ],
    } });
    const buttons = await screen.findAllByRole("button", { name: "Approve plan" });
    expect(buttons).toHaveLength(1);
    await act(async () => { fireEvent.click(buttons[0]); });
    expect(calls).toEqual([   // D66: the approval releases the supervisor-held work, then the mission executes it
      { kind: "approve", args: { scope: "plan:M1", detail: "plan approved in the Principal workspace" } },
      { kind: "owner_message", args: { mode: "mission", text: planApprovalText("M1") } },
    ]);
    expect(screen.getByText("Approval sent — accepted by NEXUS")).toBeTruthy();
  });

  it("shows Plan approved when the approval is already in the conversation", async () => {
    setup({ conversation: {
      next_after: 3,
      messages: [],
      items: [
        item(1, "owner.instruction", "owner", { content: "plan it", payload: { message_id: "M9", mode: "plan" } }),
        item(2, "message.final", "principal", { content: "the plan", model: "m" }),
        item(3, "owner.instruction", "owner", {
          content: planApprovalText("M9"), payload: { message_id: "M10", mode: "mission" },
        }),
      ],
    } });
    expect(await screen.findByText("Plan approved")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Approve plan" })).toBeNull();
  });

  it("offers no Approve plan for a plan turn without a message id", async () => {
    setup({ conversation: { next_after: 2, messages: [], items: [
      item(1, "owner.instruction", "owner", { content: "plan it", payload: { message_id: "", mode: "plan" } }),
      item(2, "message.final", "principal", { content: "the plan", model: "m" }),
    ] } });
    expect(await screen.findByText("the plan")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Approve plan" })).toBeNull();
  });

  it("creates a goal then asks the principal to work toward it, in that order", async () => {
    const { calls } = setup();
    fillGoalForm();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(calls.map((c) => c.kind)).toEqual(["goal_create", "owner_message"]);
    const created = calls[0].args ?? {};
    const goalId = String(created.goal_id);
    expect(goalId).toMatch(/^[A-Za-z0-9_.-]{2,64}$/);
    expect(created).toMatchObject({
      title: "Ship it", outcome: "It ships", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }],
    });
    expect("priority" in created).toBe(false);
    expect("depends_on" in created).toBe(false);
    expect(calls[1].args).toEqual({
      mode: "mission",
      text: missionTextForGoal({
        goal_id: goalId, title: "Ship it", outcome: "It ships",
        criteria: [{ kind: "task_merged", spec: { task: "T1" } }],
      }),
    });
    expect(screen.getByText(/accepted by NEXUS/)).toBeTruthy();
  });

  it("offers the project's higher-level goals as parent options in the goal form", async () => {
    const project = makeGoal({ goal_id: "G-PROJ", level: "project", title: "Ship the program" });
    const mission = makeGoal({ goal_id: "G-MSN", level: "mission", title: "Ship auth" });
    setup({ goals: { schema: "v4", goals: [project, mission] } });
    fireEvent.click(screen.getByRole("button", { name: "Goal" }));

    // The form defaults to level "mission", so only the project goal is strictly higher and may be a parent.
    expect(await screen.findByRole("option", { name: /Ship the program/ })).toBeTruthy();
    expect(screen.queryByRole("option", { name: /Ship auth/ })).toBeNull();
    expect((screen.getByLabelText("Parent goal") as HTMLSelectElement).disabled).toBe(false);
  });

  it("sends the chosen parent with goal_create and omits the parent key when none is chosen", async () => {
    const project = makeGoal({ goal_id: "G-PROJ", level: "project", title: "Ship the program" });

    const first = setup({ goals: { schema: "v4", goals: [project] } });
    fillGoalForm();
    await screen.findByRole("option", { name: /Ship the program/ });
    fireEvent.change(screen.getByLabelText("Parent goal"), { target: { value: "G-PROJ" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(first.calls[0].kind).toBe("goal_create");
    expect(first.calls[0].args).toMatchObject({ parent: "G-PROJ" });
    expect("parent_id" in (first.calls[0].args ?? {})).toBe(false);   // the wire contract uses `parent`
    cleanup();

    const second = setup({ goals: { schema: "v4", goals: [project] } });
    fillGoalForm();
    await screen.findByRole("option", { name: /Ship the program/ });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(second.calls[0].kind).toBe("goal_create");
    expect("parent" in (second.calls[0].args ?? {})).toBe(false);
  });

  it("forwards the entered mandate with goal_create and omits the key when the input is empty", async () => {
    const first = setup();
    fillGoalForm();
    fireEvent.change(screen.getByLabelText("Mandate"), { target: { value: "PERSIST" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(first.calls[0].kind).toBe("goal_create");
    expect(first.calls[0].args).toMatchObject({ mandate: "PERSIST" });
    expect(first.calls[1].kind).toBe("owner_message");   // the mandate must not disturb the mission handoff
    cleanup();

    const second = setup();
    fillGoalForm();
    expect((screen.getByLabelText("Mandate") as HTMLInputElement).value).toBe("");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(second.calls[0].kind).toBe("goal_create");
    expect("mandate" in (second.calls[0].args ?? {})).toBe(false);   // an unlinked goal omits the key
  });

  it("keeps Create goal disabled and sends no command for an invalid mandate (D26 refused path)", async () => {
    const { calls } = setup();
    fillGoalForm();
    fireEvent.change(screen.getByLabelText("Mandate"), { target: { value: "persist" } });

    const create = screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement;
    expect(create.disabled).toBe(true);
    fireEvent.click(create);
    expect(calls).toEqual([]);
  });

  it("forwards the entered limits with goal_create and omits the key when no limit is entered", async () => {
    const deadline = "2999-12-31T23:59:59Z";

    const first = setup();
    fillGoalForm();
    fireEvent.change(screen.getByLabelText("Max continuations"), { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText("Deadline (UTC)"), { target: { value: deadline } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(first.calls[0].kind).toBe("goal_create");
    expect(first.calls[0].args?.limits).toEqual({ max_continuations: 5, deadline_utc: deadline });   // exactly the entered limits
    expect(first.calls[1].kind).toBe("owner_message");   // limits must not disturb the mission handoff
    cleanup();

    const second = setup();
    fillGoalForm();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(second.calls[0].kind).toBe("goal_create");
    expect("limits" in (second.calls[0].args ?? {})).toBe(false);   // no limit entered omits the key, never {}
  });

  it("keeps Create goal disabled and sends no command for an invalid limit (D26 refused path)", async () => {
    const { calls } = setup();
    fillGoalForm();
    fireEvent.change(screen.getByLabelText("Max continuations"), { target: { value: "0" } });

    const create = screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement;
    expect(create.disabled).toBe(true);
    fireEvent.click(create);
    expect(calls).toEqual([]);
  });

  it("sends no mission when goal_create is rejected", async () => {
    const submit = vi.fn(async (kind: CommandKind, _args?: Record<string, unknown>) => {
      if (kind === "goal_create") throw new Error("goal denied");
    });
    renderWithSubmit(submit);
    fillGoalForm();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit.mock.calls[0][0]).toBe("goal_create");
    expect(screen.getByText(/goal denied/)).toBeTruthy();
  });

  it("shows a retry when the goal mission fails and the retry sends only the mission", async () => {
    const submit = vi.fn(async (kind: CommandKind, _args?: Record<string, unknown>) => {
      if (kind === "goal_create") return;
      throw new Error("mission unavailable");
    });
    renderWithSubmit(submit);
    fillGoalForm();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Create goal" })); });

    expect(submit.mock.calls.map((c) => c[0])).toEqual(["goal_create", "owner_message"]);
    const missionArgs = submit.mock.calls[1][1];
    submit.mockClear();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send the goal mission again" })); });
    expect(submit.mock.calls.map((c) => c[0])).toEqual(["owner_message"]);
    expect(submit.mock.calls[0][1]).toEqual(missionArgs);
  });

  it("sends no attachments key when no image is attached", async () => {
    const { calls } = setup();
    const ta = screen.getByLabelText("Message to the principal");
    fireEvent.change(ta, { target: { value: "plain message" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send" })); });
    expect(calls).toEqual([{ kind: "owner_message", args: { text: "plain message", mode: "message" } }]);
    expect("attachments" in (calls[0].args ?? {})).toBe(false);
  });

  it("attaches images to an owner message and clears them after a successful send", async () => {
    const { calls, bridge } = setup();
    const input = screen.getByLabelText("Choose image files") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [pngFile()] } });
    expect(await screen.findByRole("img", { name: "Attached image preview" })).toBeTruthy();
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(1));
    const id = `${String(0).padStart(32, "0")}.png`;

    // Plan mode carries images too.
    fireEvent.click(screen.getByRole("button", { name: "Plan" }));
    const ta = screen.getByLabelText("Message to the principal");
    fireEvent.change(ta, { target: { value: "look at this" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send" })); });
    expect(calls).toEqual([{ kind: "owner_message", args: { text: "look at this", mode: "plan", attachments: [id] } }]);
    expect(screen.queryByRole("img", { name: "Attached image preview" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove" })).toBeNull();
  });

  it("keeps attached images and the text after a failed send", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    const submit = vi.fn(async () => { throw new Error("API unreachable"); });
    render(<PrincipalWorkspace bridge={bridge} projectId="p1" snapshot={baseSnap} liveTick={0} submit={submit} />);
    const input = screen.getByLabelText("Choose image files") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [pngFile("keep.png")] } });
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(1));
    const ta = screen.getByLabelText("Message to the principal") as HTMLTextAreaElement;
    fireEvent.change(ta, { target: { value: "try again" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Send/ })); });
    expect(screen.getByText(/Not sent: .*API unreachable/)).toBeTruthy();
    expect(screen.getByRole("img", { name: "Attached image preview" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove" })).toBeTruthy();
    expect(ta.value).toBe("try again");
  });

  it("offers no image attachment control in goal mode", () => {
    setup();
    expect(screen.getByRole("button", { name: "Attach image" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Goal" }));
    expect(screen.queryByRole("button", { name: "Attach image" })).toBeNull();
  });

  it("keeps the text and says so when sending fails", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    const submit = vi.fn(async () => { throw new Error("API unreachable"); });
    render(<PrincipalWorkspace bridge={bridge} projectId="p1" snapshot={baseSnap} liveTick={0} submit={submit} />);
    const ta = screen.getByLabelText("Message to the principal") as HTMLTextAreaElement;
    fireEvent.change(ta, { target: { value: "hello" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Send/ })); });
    expect(ta.value).toBe("hello");
    expect(screen.getByText(/Not sent: .*API unreachable/)).toBeTruthy();
  });

  it("shows delivery truth, answers as documents, tools as a quiet expandable group and activation separators", async () => {
    setup({ conversation: {
      next_after: 6,
      messages: [{ message_id: "M1", created_utc: now, path: null, state: "answered", command_id: null, activation: null, session_id: null },
                 { message_id: "M2", created_utc: now, path: null, state: "queued", command_id: null, activation: null, session_id: null }],
      items: [
        item(1, "owner.instruction", "owner", { content: "hi", payload: { message_id: "M1", mode: "message" } }),
        item(2, "session.started", "principal", { model: "claude-opus-5-5", session_id: "abcdef1234567890" }),
        item(3, "tool.started", "principal", { payload: { tool: "Bash", call_id: "c1" } }),
        item(4, "tool.completed", "principal", { payload: { tool: "Bash", call_id: "c1", status: "error" } }),
        item(5, "message.final", "principal", { content: "Done:\n\n```py\nreturn None\n```", model: "claude-opus-5-5" }),
        item(6, "owner.instruction", "owner", { content: "next", payload: { message_id: "M2", mode: "mission" } }),
      ] } });
    expect(await screen.findByText("answered")).toBeTruthy();
    expect(screen.getByText("queued for the principal")).toBeTruthy();
    expect(screen.getByText("Principal activation started")).toBeTruthy();
    const answer = screen.getByRole("article", { name: "Principal answer" });
    expect(within(answer).getByText("Python")).toBeTruthy();
    expect(within(answer).getByRole("button", { name: "Copy code" })).toBeTruthy();
    const toggle = screen.getByRole("button", { name: /1 tool call/ });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(within(toggle).getByText("1 error")).toBeTruthy();
    fireEvent.click(toggle);
    expect(screen.getByText("error", { selector: ".muted" })).toBeTruthy();
    expect(screen.queryByText("Principal is working")).toBeNull();          // no lease → no working indicator
  });

  it("shows the working indicator and Stop principal only while the lease says so", async () => {
    const { calls } = setup({ snap: { lease: { holder: "headless-runner-1", pid: 9, mode: "x", acquired: now } } });
    expect(screen.getByText("Principal is working")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Stop principal/ })); });
    expect(calls).toEqual([{ kind: "cancel_principal", args: { reason: "owner stop from workspace" } }]);
    cleanup();
    setup();
    expect(screen.queryByText("Principal is working")).toBeNull();
    expect(screen.queryByRole("button", { name: /Stop principal/ })).toBeNull();
  });

  it("starts a new principal session only after explicit confirmation", async () => {
    const { calls } = setup();
    fireEvent.click(screen.getByRole("button", { name: /New session/ }));
    expect(calls).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: /New session/ }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Start new session" })); });
    expect(calls).toEqual([{ kind: "new_principal_session", args: { reason: "owner request" } }]);
  });

  it("context panel shows the running team with human activity and recent integrations; it can be collapsed", async () => {
    const events = [
      ev(1, "task.dispatched", { task_id: "T1", actor_role: "worker" }),
      ev(2, "task.transition", { task_id: "T2", payload: { from_state: "ACCEPTED", to_state: "MERGED" } }),
    ];
    setup({ events });
    const team = screen.getByRole("region", { name: "Team now" });
    expect(within(team).getByText(/Worker T1/)).toBeTruthy();
    expect(within(team).getByText("Assignment T1 dispatched to a worker")).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Recent integrations" })).getByText("T2 integrated")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Hide context panel" }));
    expect(screen.queryByRole("region", { name: "Team now" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show context panel" }));
    expect(screen.getByRole("region", { name: "Team now" })).toBeTruthy();
  });

  it("toggles the Goals panel and renders the inspector", async () => {
    const goal: Goal = {
      goal_id: "G-1", parent_id: null, level: "mission", title: "Ship the thing", outcome: "It ships",
      state: "active", priority: 50, responsible: "owner", spec: {}, limits: {}, created_by: "owner",
      created_utc: "2026-12-05T10:00:00Z", updated_utc: "2026-12-05T10:00:00Z", completed_utc: null,
      blocked_reason: null, version: 1, criteria: [], depends_on: [],
    };
    setup({ goals: { schema: "v4", goals: [goal] } });
    const toggle = screen.getByRole("button", { name: "Goals" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByText("Ship the thing")).toBeNull();
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(await screen.findByText("Ship the thing")).toBeTruthy();
  });

  it("renders only the latest turns of a long history, with a control to show earlier ones", async () => {
    const items = Array.from({ length: TURN_PAGE + 5 }, (_, i) =>
      item(i + 1, "message.final", "principal", { content: `answer ${i + 1}`, model: "m" }));
    setup({ conversation: { items, next_after: items.length, messages: [] } });
    expect(await screen.findByText(`answer ${TURN_PAGE + 5}`)).toBeTruthy();
    expect(screen.queryByText("answer 1")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Show earlier \(5 older entries\)/ }));
    expect(screen.getByText("answer 1")).toBeTruthy();
  });

  it("keeps the full model, session and observed-model text and the composer hint in title (D8)", async () => {
    const fullSession = "92eae73a-7f26-4b3a-9c11-abcdef123456";
    setup({ conversation: {
      next_after: 3,
      messages: [],
      items: [
        item(1, "owner.instruction", "owner", { content: "go", payload: { message_id: "M1", mode: "message" } }),
        item(2, "session.started", "principal", { model: "claude-opus-5-5", session_id: fullSession }),
        item(3, "message.final", "principal", { content: "done", model: "claude-opus-5-5" }),
      ],
    } });
    await screen.findByRole("article", { name: "Principal answer" });

    const bar = screen.getByText("Conversation").closest(".pw-bar") as HTMLElement;
    expect(within(bar).getByTitle(fullSession).textContent).toBe(fullSession.slice(0, 8));
    expect(within(bar).getAllByTitle("claude-opus-5-5").length).toBeGreaterThan(0);

    const answer = screen.getByRole("article", { name: "Principal answer" });
    expect(within(answer).getByTitle("claude-opus-5-5").textContent).toBe("claude-opus-5-5");

    const hint = "Stored durably and delivered at the principal's next activation.";
    expect(screen.getByText(hint).getAttribute("title")).toBe(hint);
  });

  it("gives the pending observed-model text its full value as title (D8)", async () => {
    setup({ conversation: { next_after: 1, messages: [], items: [
      item(2, "session.started", "principal", { model: null, session_id: "abcdef1234567890" }),
    ] } });
    const observed = await screen.findByTitle("model observed on next activation");
    expect(observed.textContent).toBe("model observed on next activation");
  });

  it("copies the full session and model ids only on an explicit click and reports refusal (D8, D26)", async () => {
    const fullSession = "92eae73a-7f26-4b3a-9c11-abcdef123456";
    const writeText = vi.fn(async (_text: string) => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    setup({ conversation: { next_after: 2, messages: [], items: [
      item(2, "session.started", "principal", { model: "claude-opus-5-5", session_id: fullSession }),
      item(3, "message.final", "principal", { content: "done", model: "claude-opus-5-5" }),
    ] } });
    await screen.findByRole("article", { name: "Principal answer" });

    const sessionBtn = screen.getByRole("button", { name: "Copy session id" });
    const modelBtn = screen.getByRole("button", { name: "Copy model id" });
    expect(writeText).not.toHaveBeenCalled();                       // never copied on render
    fireEvent.mouseOver(sessionBtn); fireEvent.focus(sessionBtn);
    expect(writeText).not.toHaveBeenCalled();                       // never copied on hover or focus

    await act(async () => { fireEvent.click(sessionBtn); });        // legitimate path
    expect(writeText).toHaveBeenCalledWith(fullSession);
    expect(screen.getByText("Copied")).toBeTruthy();

    await act(async () => { fireEvent.click(modelBtn); });
    expect(writeText).toHaveBeenLastCalledWith("claude-opus-5-5");

    writeText.mockImplementation(async () => { throw new Error("denied"); });   // refused path
    await act(async () => { fireEvent.click(sessionBtn); });
    expect(await screen.findByText("Copy failed")).toBeTruthy();
    expect(screen.getByLabelText("Message to the principal")).toBeTruthy();     // nothing else breaks
  });

  it("warns when automatic activation is off, keeps sending, and never promises delivery", async () => {
    const { calls } = setup({ snap: { configured: { ...baseSnap.configured, auto_architect: false } } });
    const notice = "Automatic activation is off for this project. Your message is saved, but the principal "
      + "will not act on it until activation is turned on (Settings → Runtime).";
    expect(screen.getByText(notice)).toBeTruthy();
    expect(screen.getByText("Stored durably. Automatic activation is off, so the principal will not act on it.")).toBeTruthy();
    expect(screen.queryByText(/delivered at the principal's next activation/)).toBeNull();

    const ta = screen.getByLabelText("Message to the principal");
    fireEvent.change(ta, { target: { value: "still saved please" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Send/ })); });
    expect(calls).toEqual([{ kind: "owner_message", args: { text: "still saved please", mode: "message" } }]);
    expect(screen.getByText("Stored in the inbox. Automatic activation is off, so the principal will not act on it yet.")).toBeTruthy();
  });

  it("shows no automatic-activation notice when the setting is unknown", () => {
    setup({ snap: { configured: { ...baseSnap.configured, auto_architect: null } } });
    expect(screen.queryByText(/Automatic activation is off for this project/)).toBeNull();
    expect(screen.getByText("Stored durably and delivered at the principal's next activation.")).toBeTruthy();
  });

  it("says the principal has not run yet instead of guessing model or session with zero activations", async () => {
    setup({ conversation: {
      next_after: 1,
      messages: [{ message_id: "M1", created_utc: now, path: null, state: "queued", command_id: null, activation: null, session_id: null }],
      items: [item(1, "owner.instruction", "owner", { content: "hello", payload: { message_id: "M1", mode: "message" } })],
    } });
    expect(await screen.findByText(/The principal has not run for this project yet\./)).toBeTruthy();
    expect(screen.queryByText("model observed on next activation")).toBeNull();
  });

  it("passes the automatic-activation setting into Goals", async () => {
    const goal = makeGoal({ goal_id: "G-OFF", level: "mission", title: "Ship it later" });
    setup({
      snap: { configured: { ...baseSnap.configured, auto_architect: false } },
      goals: { schema: "v4", goals: [goal] },
    });
    fireEvent.click(screen.getByRole("button", { name: "Goals" }));
    expect(await screen.findByText("Ship it later")).toBeTruthy();
    expect(screen.getByText("Goals are saved but will not be worked on automatically while continuation is off "
      + "(Settings → Runtime).")).toBeTruthy();
  });

  it("lays the thread above the composer and goal form, never under them (D10)", async () => {
    const { container } = setup();
    const conv = container.querySelector(".pw-conv") as HTMLElement;
    const scroll = conv.querySelector(".pw-scroll") as HTMLElement;
    const dock = conv.querySelector(".pw-dock") as HTMLElement;
    expect(scroll.querySelector(".pw-thread")).toBeTruthy();        // the thread lives in the scroll region
    expect(scroll.contains(dock)).toBe(false);                      // the dock is not inside the scroller
    expect(dock.parentElement).toBe(conv);
    expect(dock.previousElementSibling).toBe(scroll);

    expect(scroll.querySelector(".pw-composer")).toBeNull();        // chat: composer is a sibling region
    expect(dock.querySelector(".pw-composer")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Plan" }));   // plan: same structure
    expect(dock.querySelector(".pw-composer")).toBeTruthy();
    expect(scroll.querySelector(".pw-composer")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Goal" }));   // goal: the form is a sibling, not an overlay
    const goalForm = dock.querySelector(".pw-goal-dock .gf");
    expect(goalForm).toBeTruthy();
    expect(scroll.querySelector(".gf")).toBeNull();
    expect(scroll.contains(goalForm)).toBe(false);
    expect(dock.previousElementSibling).toBe(scroll);
  });

  it("helpers derive team and integrations from real records only", () => {
    expect(teamNow(null, [])).toEqual([]);
    const t = teamNow(baseSnap, [ev(1, "tool.started", { task_id: "T1", actor_role: "worker" })]);
    expect(t.map((m) => [m.task.id, m.model, m.latest?.seq])).toEqual([["T1", "deepseek/flash", 1]]);
    const merges = recentIntegrations([ev(1, "task.transition", { payload: { to_state: "MERGED" } }),
                                       ev(2, "task.transition", { payload: { to_state: "REVIEWING" } }),
                                       ev(3, "task.transition", { payload: { to_state: "MERGED" } })]);
    expect(merges.map((e) => e.seq)).toEqual([3, 1]);
  });
});

describe("SafeMarkdown (Signal 2 rendering)", () => {
  it("renders code blocks as text tokens with a language label and a working Copy code button", async () => {
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const { container } = render(<SafeMarkdown text={"```ts\nconst a = \"<img src=x onerror=alert(1)>\";\n```"} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector(".tk-kw")?.textContent).toBe("const");
    expect(screen.getByText("TypeScript")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Copy code" })); });
    expect(writeText).toHaveBeenCalledWith("const a = \"<img src=x onerror=alert(1)>\";");
    expect(screen.getByText("Copied")).toBeTruthy();
  });

  it("demotes headings below the page title and keeps links, images and raw HTML neutralised", () => {
    const { container } = render(<SafeMarkdown text={"# Big\n\n> quoted\n\n[x](https://e.example) ![i](https://e.example/a.png) <i>raw</i>"} />);
    expect(container.querySelector("h1")).toBeNull();
    expect(container.querySelector("h3")?.textContent).toBe("Big");
    expect(container.querySelector("blockquote")).toBeTruthy();
    expect(container.querySelector("a")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("i")).toBeNull();
  });
});
