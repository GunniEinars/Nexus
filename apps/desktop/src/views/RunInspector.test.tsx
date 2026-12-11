import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RunInspector, toolTimeline } from "./RunInspector";
import { FakeBridge } from "../api/bridge";
import type { CommandKind, DccEvent, EventContent, RunView, TaskDiff, TaskTree } from "../api/types";
// Vite inlines the component source as a string; tsconfig lists only vitest globals, so no vite/client types.
// @ts-ignore
import runInspectorSource from "./RunInspector.tsx?raw";

const PROJECT = "p1";
const RUN_A = "run-a";
const RUN_B = "run-b";

const run: RunView = {
  run_id: RUN_A, task_id: "T1", attempt: 1, role: "worker", provider: "deepseek", model: "deepseek/deepseek-flash",
  session_id: "session-1", started_utc: "2026-12-04T00:00:00.000Z", ended_utc: null, exit_code: 0, last_seq: 900,
};

let eventCounter = 0;

function ev(seq: number, kind: string, payload: Record<string, unknown> = {}, overrides: Partial<DccEvent> = {}): DccEvent {
  eventCounter += 1;
  return {
    seq,
    event_id: `event-${seq}-${eventCounter}`,
    kind,
    observed_at_utc: `2026-12-04T00:00:${String(seq % 60).padStart(2, "0")}.000Z`,
    recorded_at_utc: "2026-12-04T00:00:00.000Z",
    project_id: PROJECT,
    mission_id: null,
    task_id: "T1",
    attempt: 1,
    run_id: RUN_A,
    source: "supervisor",
    actor_role: "supervisor",
    actor_id: null,
    provider: null,
    model: null,
    session_id: null,
    provenance: "supervisor_measured",
    visibility: "project_local",
    payload,
    raw_ref: null,
    has_content: false,
    ...overrides,
  };
}

function bridgeWith(events: DccEvent[], content?: Record<string, EventContent>): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: { [PROJECT]: events }, content });
}

afterEach(() => cleanup());

describe("toolTimeline", () => {
  it("groups started, progress and completed into one row in seq order", () => {
    const events = [
      ev(4, "tool.completed", { tool: "bash", call_id: "call-1", status: "completed", duration_ms: 9000 }),
      ev(1, "tool.started", { tool: "bash", call_id: "call-1" }, { observed_at_utc: "2026-12-04T00:00:01.000Z" }),
      ev(3, "tool.progress", { tool: "bash", call_id: "call-1", elapsed_s: 7 }),
      ev(2, "tool.progress", { tool: "bash", call_id: "call-1", elapsed_s: 3 }),
    ];
    expect(toolTimeline(events)).toEqual([
      {
        callId: "call-1", tool: "bash", startedSeq: 1, startedAt: "2026-12-04T00:00:01.000Z", progressCount: 2,
        lastElapsedS: 7, status: "completed", durationMs: 9000, completedSeq: 4,
      },
    ]);
  });

  it("reports a call with no completion as such", () => {
    const rows = toolTimeline([ev(1, "tool.started", { tool: "read", call_id: "call-2" })]);
    expect(rows).toHaveLength(1);
    expect(rows[0].status).toBe("no completion observed");
    expect(rows[0].durationMs).toBeNull();
    expect(rows[0].completedSeq).toBeNull();
  });

  it("keeps a completion-only call as a row with no start", () => {
    const rows = toolTimeline([
      ev(5, "tool.completed", { tool: "grep", call_id: "call-3", status: "error", duration_ms: 12 }),
    ]);
    expect(rows).toEqual([
      {
        callId: "call-3", tool: "grep", startedSeq: null, startedAt: null, progressCount: 0, lastElapsedS: null,
        status: "error", durationMs: 12, completedSeq: 5,
      },
    ]);
  });

  it("treats a string duration as absent instead of coercing it", () => {
    const rows = toolTimeline([
      ev(1, "tool.started", { tool: "bash", call_id: "call-4" }),
      ev(2, "tool.progress", { tool: "bash", call_id: "call-4", elapsed_s: "4" }),
      ev(3, "tool.completed", { tool: "bash", call_id: "call-4", status: "completed", duration_ms: "500" }),
    ]);
    expect(rows[0].durationMs).toBeNull();
    expect(rows[0].lastElapsedS).toBeNull();
  });

  it("keeps two interleaved calls separate", () => {
    const rows = toolTimeline([
      ev(1, "tool.started", { tool: "bash", call_id: "a" }),
      ev(2, "tool.started", { tool: "read", call_id: "b" }),
      ev(3, "tool.progress", { tool: "bash", call_id: "a", elapsed_s: 1 }),
      ev(4, "tool.completed", { tool: "read", call_id: "b", status: "completed", duration_ms: 20 }),
      ev(5, "tool.progress", { tool: "read", call_id: "b", elapsed_s: 2 }),
      ev(6, "tool.completed", { tool: "bash", call_id: "a", status: "completed", duration_ms: 30 }),
    ]);
    expect(rows.map((r) => r.callId)).toEqual(["a", "b"]);
    expect(rows[0]).toMatchObject({ tool: "bash", progressCount: 1, lastElapsedS: 1, status: "completed", durationMs: 30 });
    expect(rows[1]).toMatchObject({ tool: "read", progressCount: 1, lastElapsedS: 2, status: "completed", durationMs: 20 });
  });
});

describe("RunInspector", () => {
  it("shows only the selected run's events", async () => {
    const bridge = bridgeWith([
      ev(1, "error.provider", { category: "run-a-error" }),
      ev(2, "error.provider", { category: "run-b-error" }, { run_id: RUN_B }),
    ]);
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    const errors = await screen.findByLabelText("Errors");
    expect(within(errors).getByText(/run-a-error/)).toBeTruthy();
    expect(within(errors).queryByText(/run-b-error/)).toBeNull();

    // Raw events live in their own tab (Signal 2 run inspector).
    fireEvent.click(screen.getByRole("tab", { name: /^Raw events/ }));
    const all = screen.getByLabelText("Run events");
    expect(within(all).getByText("#1")).toBeTruthy();
    expect(within(all).queryByText("#2")).toBeNull();
  });

  it("pages until all events for the run are loaded", async () => {
    const many = Array.from({ length: 750 }, (_, i) => ev(i + 1, "step.completed", { reason: "ok" }));
    const bridge = bridgeWith(many);
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    fireEvent.click(await screen.findByRole("tab", { name: /^Raw events/ }));
    const all = screen.getByLabelText("Run events");
    expect(within(all).getAllByRole("listitem")).toHaveLength(750);
    expect(screen.queryByText(/more exist/)).toBeNull();
  });

  it("says so when the 20-page cap leaves more events unread", async () => {
    const bridge = bridgeWith([]);
    const requested: number[] = [];
    vi.spyOn(bridge, "events").mockImplementation(async (_projectId, after, limit = 500) => {
      requested.push(after);
      const page = Array.from({ length: limit }, (_, i) => ev(after + i + 1, "step.completed", { reason: "ok" }));
      return { events: page, next_after: after + limit };
    });
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    const notice = await screen.findByText(/showing first 10000 events; more exist/, undefined, { timeout: 15000 });
    expect(notice).toBeTruthy();
    expect(requested).toHaveLength(20);
  });

  it("shows usage rows in plain words and never adds different cost bases together", async () => {
    const bridge = bridgeWith([
      ev(1, "usage.observed", {
        cost_basis: "provider_reported", input_tokens: 10, output_tokens: 20, reasoning_tokens: 0,
        cache_read_tokens: 3, cache_write_tokens: 4, cost: 0.01234567, currency: "USD",
      }),
      ev(2, "usage.observed", { cost_basis: "estimated_subscription", input_tokens: 100, output_tokens: 200 }),
    ]);
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    fireEvent.click(await screen.findByRole("tab", { name: /^Usage/ }));
    const usage = screen.getByLabelText("Usage");
    expect(within(usage).queryByText("provider_reported")).toBeNull();
    expect(within(usage).queryByText("estimated_subscription")).toBeNull();
    expect(within(usage).getByText("$0.0123 · reported by the provider")).toBeTruthy();
    expect(within(usage).getByText("estimated (subscription)")).toBeTruthy();
    expect(within(usage).getByText("USD")).toBeTruthy();
    // Four fields are absent from the second row: reasoning, both cache token counts and currency.
    expect(within(usage).getAllByText("unknown")).toHaveLength(4);
    expect(within(usage).queryByText(/total/i)).toBeNull();
  });

  it("fetches provider text only on request and renders it as escaped text", async () => {
    const providerText = "<img src=x onerror=alert(1)>";
    const bridge = bridgeWith(
      [
        ev(7, "message.final", { role: "assistant", chars: providerText.length }, { has_content: true }),
        ev(8, "message.final", { role: "assistant", chars: 0 }, { has_content: true }),
      ],
      { [`${PROJECT}:7`]: { seq: 7, kind: "message.final", text: providerText, trust: "untrusted" } },
    );
    const contentSpy = vi.spyOn(bridge, "content");
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    const messages = await screen.findByLabelText("Messages");
    expect(contentSpy).not.toHaveBeenCalled();

    fireEvent.click(within(messages).getByRole("button", { name: /event 7/ }));
    await within(messages).findByText("untrusted provider output");
    const pre = messages.querySelector("pre");
    expect(pre?.textContent).toBe(providerText);
    expect(document.querySelector("img")).toBeNull();
    expect(contentSpy).toHaveBeenCalledWith(PROJECT, 7);

    fireEvent.click(within(messages).getByRole("button", { name: /event 8/ }));
    await within(messages).findByText("content unavailable");
    expect(contentSpy).toHaveBeenCalledTimes(2);
  });

  it("contains no HTML injection APIs", () => {
    expect(runInspectorSource).not.toContain("dangerouslySetInnerHTML");
    expect(runInspectorSource).not.toContain("innerHTML");
  });
});

describe("RunInspector Signal 2 header and timeline", () => {
  it("shows identity, observed model, recorded status and duration from the run record", () => {
    const ended: RunView = { ...run, ended_utc: "2026-12-04T00:02:05.000Z", exit_code: 2 };
    render(<RunInspector bridge={bridgeWith([])} projectId={PROJECT} run={ended} />);
    const header = screen.getByLabelText("Run");
    expect(within(header).getByRole("heading", { name: "Worker T1" })).toBeTruthy();
    expect(within(header).getByText("observed")).toBeTruthy();
    expect(within(header).getByText("Ended · exit 2")).toBeTruthy();
    expect(within(header).getByText("2m 05s")).toBeTruthy();
    expect(within(header).getAllByText("session-1").length).toBeGreaterThan(0);
  });

  it("never claims a running or successful state without a recorded end", () => {
    render(<RunInspector bridge={bridgeWith([])} projectId={PROJECT} run={{ ...run, ended_utc: null, exit_code: null }} />);
    const header = screen.getByLabelText("Run");
    expect(within(header).getByText("No end recorded")).toBeTruthy();
    expect(within(header).queryByText(/succeeded|running/i)).toBeNull();
  });

  it("describes events in human language and keeps the raw evidence one click away", async () => {
    const bridge = bridgeWith([
      ev(1, "error.provider", { category: "rate_limited" }),
      ev(2, "step.completed", {}, { actor_role: "worker" }),
      ev(3, "step.completed", {}, { actor_role: "worker" }),
    ]);
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);
    const panel = await screen.findByRole("tabpanel");
    expect(within(panel).getByText("Provider error: rate_limited")).toBeTruthy();
    expect(within(panel).getByText("Worker T1 worked through 2 steps")).toBeTruthy();
    expect(within(panel).queryByText("step.completed")).toBeNull();
    const summary = within(panel).getByText("Evidence · 2 events");
    const details = summary.closest("details") as HTMLDetailsElement;
    details.open = true;
    fireEvent(details, new Event("toggle"));
    expect(within(details).getAllByText("step.completed")).toHaveLength(2);
  });

  it("switches tabs with the arrow keys", async () => {
    render(<RunInspector bridge={bridgeWith([ev(1, "step.completed")])} projectId={PROJECT} run={run} />);
    const first = await screen.findByRole("tab", { name: /^Timeline/ });
    expect(first.getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(first, { key: "ArrowLeft" });
    expect(screen.getByRole("tab", { name: /^Raw events/ }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByLabelText("Run events")).toBeTruthy();
  });
});

describe("RunInspector humanized values", () => {
  it("humanizes ISO timestamps, long model ids and cost bases", async () => {
    const now = new Date();
    const started = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 9, 5, 0);
    const startedIso = started.toISOString();
    const longModel = "a1b2c3d4".repeat(8);
    const humanRun: RunView = { ...run, model: longModel, started_utc: startedIso, ended_utc: null };
    const bridge = bridgeWith([
      ev(1, "usage.observed", {
        cost_basis: "provider_reported", input_tokens: 1, cost: 0.01234567, currency: "USD",
      }, { observed_at_utc: startedIso }),
    ]);
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={humanRun} />);

    const header = screen.getByLabelText("Run");
    expect(within(header).getAllByText("a1b2c3d4…").length).toBeGreaterThan(0);
    expect(within(header).queryByText(longModel)).toBeNull();
    expect(within(header).getByText(/09:05$/)).toBeTruthy();
    expect(within(header).queryByText(startedIso)).toBeNull();

    fireEvent.click(await screen.findByRole("tab", { name: /^Raw events/ }));
    const raw = screen.getByLabelText("Run events");
    const shown = raw.querySelector("time");
    expect(shown?.getAttribute("dateTime")).toBe(startedIso);
    expect(shown?.textContent).toMatch(/09:05$/);
    expect(within(raw).queryByText(startedIso)).toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: /^Usage/ }));
    const usage = screen.getByLabelText("Usage");
    expect(within(usage).getByText("$0.0123 · reported by the provider")).toBeTruthy();
    expect(within(usage).queryByText("provider_reported")).toBeNull();
  });
});

describe("RunInspector Changes tab", () => {
  const diff: TaskDiff = {
    task: "T1",
    base: "main",
    branch: "w1c-diff-view",
    files: [{ path: "src/a.ts", additions: 1, deletions: 1 }],
    commits: [{ sha: "abcdef1234567890", subject: "Change a" }],
    patch: [
      "diff --git a/src/a.ts b/src/a.ts",
      "--- a/src/a.ts",
      "+++ b/src/a.ts",
      "@@ -1 +1 @@",
      "-old",
      "+new",
    ].join("\n") + "\n",
    truncated: false,
    trust: "untrusted",
  };

  function diffBridge(): FakeBridge {
    return new FakeBridge({
      projects: [], snapshots: {}, events: { [PROJECT]: [] },
      diffs: { [`${PROJECT}:T1`]: diff },
    });
  }

  it("renders the run task's diff and disables sending when no submit is available", async () => {
    render(<RunInspector bridge={diffBridge()} projectId={PROJECT} run={run} />);
    fireEvent.click(await screen.findByRole("tab", { name: /^Changes/ }));

    expect(await screen.findByRole("button", { name: "Add note to src/a.ts line 1 (old side)" })).toBeTruthy();
    expect(screen.getByText("Sending is unavailable here.")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Send 0 notes to the principal/ }).hasAttribute("disabled")).toBe(true);
  });

  it("passes submit through so notes can be sent from the Changes tab", async () => {
    const submit = vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => {});
    render(<RunInspector bridge={diffBridge()} projectId={PROJECT} run={run} submit={submit} />);
    fireEvent.click(await screen.findByRole("tab", { name: /^Changes/ }));

    fireEvent.click(await screen.findByRole("button", { name: "Add note to src/a.ts line 1 (new side)" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Note for src/a.ts line 1" }), {
      target: { value: "Check this." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.queryByText("Sending is unavailable here.")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /Send 1 note to the principal/ }));
    await waitFor(() =>
      expect(submit).toHaveBeenCalledWith("owner_message", expect.objectContaining({ mode: "message" })),
    );
  });

  it("says when the run has no task", async () => {
    render(<RunInspector bridge={bridgeWith([])} projectId={PROJECT} run={{ ...run, task_id: null }} />);
    fireEvent.click(await screen.findByRole("tab", { name: /^Changes/ }));
    expect(screen.getByText("This run has no task")).toBeTruthy();
  });
});

describe("RunInspector Files tab", () => {
  const filesTree: TaskTree = {
    task: "T1",
    ref: "branch",
    ref_name: "w6a-file-browser",
    path: "",
    entries: [{ name: "src", path: "src", type: "dir", size: null }],
    truncated: false,
    note: "Only committed content of the task branch is shown; uncommitted worktree changes are not shown.",
  };

  function filesBridge(): FakeBridge {
    return new FakeBridge({
      projects: [], snapshots: {}, events: { [PROJECT]: [] },
      trees: { [`${PROJECT}:T1:branch:`]: filesTree },
    });
  }

  it("shows Files and Previews tabs after Changes for a run with a task_id", async () => {
    render(<RunInspector bridge={filesBridge()} projectId={PROJECT} run={run} />);
    const labels = (await screen.findAllByRole("tab")).map((el) => el.textContent ?? "");
    expect(labels.map((label) => label.replace(/\d+$/, ""))).toEqual([
      "Timeline", "Tool calls", "Usage", "Raw events", "Changes", "Files", "Previews",
    ]);

    fireEvent.click(screen.getByRole("tab", { name: /^Files/ }));
    const panel = screen.getByLabelText("Files");
    expect(await within(panel).findByText(/Only committed content of the task branch/)).toBeTruthy();
    expect(await within(panel).findByRole("button", { name: "src" })).toBeTruthy();
  });

  it("has no Files or Previews tab for a principal run without a task_id", async () => {
    const principal: RunView = { ...run, task_id: null, role: "principal" };
    render(<RunInspector bridge={filesBridge()} projectId={PROJECT} run={principal} />);
    await screen.findByRole("tab", { name: /^Timeline/ });
    expect(screen.queryByRole("tab", { name: /^Files/ })).toBeNull();
    expect(screen.queryByRole("tab", { name: /^Previews/ })).toBeNull();
    // The existing tabs are untouched.
    expect(screen.getByRole("tab", { name: /^Changes/ })).toBeTruthy();
    expect(screen.getByRole("tab", { name: /^Raw events/ })).toBeTruthy();
  });

  it("moves ArrowRight from Changes to Files to Previews and wraps from Previews to Timeline", async () => {
    render(<RunInspector bridge={filesBridge()} projectId={PROJECT} run={run} />);
    const changes = await screen.findByRole("tab", { name: /^Changes/ });
    fireEvent.click(changes);
    fireEvent.keyDown(changes, { key: "ArrowRight" });
    const files = screen.getByRole("tab", { name: /^Files/ });
    expect(files.getAttribute("aria-selected")).toBe("true");

    fireEvent.keyDown(files, { key: "ArrowRight" });
    const previews = screen.getByRole("tab", { name: /^Previews/ });
    expect(previews.getAttribute("aria-selected")).toBe("true");

    fireEvent.keyDown(previews, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: /^Timeline/ }).getAttribute("aria-selected")).toBe("true");
  });

  it("keeps the established wrap: ArrowLeft on Timeline still reaches Raw events", async () => {
    render(<RunInspector bridge={filesBridge()} projectId={PROJECT} run={run} />);
    const timeline = await screen.findByRole("tab", { name: /^Timeline/ });
    fireEvent.keyDown(timeline, { key: "ArrowLeft" });
    expect(screen.getByRole("tab", { name: /^Raw events/ }).getAttribute("aria-selected")).toBe("true");
  });
});

describe("RunInspector Previews tab", () => {
  function previewsBridge(): FakeBridge {
    return new FakeBridge({
      projects: [], snapshots: {}, events: { [PROJECT]: [] },
      previews: { [`${PROJECT}:T1`]: { configured: ["web"], previews: [], launcher: "unbound" } },
    });
  }

  it("mounts the Previews panel for the run's task", async () => {
    render(<RunInspector bridge={previewsBridge()} projectId={PROJECT} run={run} />);
    fireEvent.click(await screen.findByRole("tab", { name: /^Previews/ }));
    const panel = screen.getByRole("tabpanel", { name: "Previews" });
    expect(await within(panel).findByText("web")).toBeTruthy();
    expect(within(panel).getByRole("status").textContent).toMatch(/preview launcher is not configured/);
  });
});
