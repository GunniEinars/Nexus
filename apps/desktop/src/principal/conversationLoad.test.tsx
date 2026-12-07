// R21A regression: the principal workspace must render a ~9,000-item conversation, show the newest turns and the
// session facts, and poll only items after the newest one already held. Loading the full history again on every poll
// (and restarting that read on every streamed event) left the view empty in the 2026-12-07 checkpoint.
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ConversationItem, ConversationPage, DccEvent, Snapshot } from "../api/types";
import {
  CONVERSATION_POLL_MS, CONVERSATION_TAIL_WINDOW, PrincipalWorkspace, TURN_PAGE,
} from "../views/PrincipalWorkspace";

const NOW = "2026-12-07T12:00:00.000Z";
const MODEL = "claude-opus-5-5";
const SESSION = "92eae73a-7f26-4b3a-9c11-abcdef123456";
const ITEM_COUNT = 9000;

const ev = (seq: number, kind: string, extra: Partial<DccEvent> = {}): DccEvent => ({
  seq, event_id: `e${seq}`, kind, observed_at_utc: NOW, recorded_at_utc: NOW, project_id: "p1", mission_id: null,
  task_id: null, attempt: 1, run_id: null, source: "supervisor", actor_role: "supervisor", actor_id: null,
  provider: null, model: null, session_id: null, provenance: "supervisor_measured", visibility: "project_local",
  payload: {}, raw_ref: null, has_content: false, ...extra,
});

const item = (seq: number, kind: string, role: string, extra: Partial<ConversationItem> = {}): ConversationItem => ({
  ...ev(seq, kind, { actor_role: role }), content: null, trust: null, ...extra,
} as ConversationItem);

const baseSnap: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: NOW,
  supervisor: { running: true, pid: 42, last_tick: NOW, paused: false, stop_requested: false, runtime: "abc" },
  tasks_source: "sqlite", tasks: [], runs: [], head_seq: 3, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: null, architect_model: MODEL, max_workers: null, auto_architect: false, source: "test" },
};

/** A full history with the principal's newest session and answer at the end. */
function history(): ConversationPage {
  const items: ConversationItem[] = [];
  for (let seq = 1; seq <= ITEM_COUNT - 10; seq++) {
    items.push(item(seq, "message.final", "principal", { content: `answer ${seq}`, model: MODEL }));
  }
  items.push(item(ITEM_COUNT - 9, "session.started", "principal", { model: MODEL, session_id: SESSION }));
  items.push(item(ITEM_COUNT - 8, "owner.instruction", "owner", {
    content: "status?", payload: { message_id: "M1", mode: "message" },
  }));
  items.push(item(ITEM_COUNT - 7, "tool.started", "principal", { payload: { tool: "Bash", call_id: "c1" } }));
  items.push(item(ITEM_COUNT - 6, "tool.completed", "principal", {
    payload: { tool: "Bash", call_id: "c1", status: "completed" },
  }));
  const newest = item(ITEM_COUNT, "message.final", "principal", { content: "the newest answer", model: MODEL });
  while (items.length < ITEM_COUNT - 1) items.push(item(items.length + 1, "message.final", "principal",
    { content: `filler ${items.length + 1}`, model: MODEL }));
  items.push(newest);
  return { items, next_after: ITEM_COUNT, messages: [] };
}

function recordingBridge(page: ConversationPage): { bridge: FakeBridge; calls: number[] } {
  const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, conversation: { p1: page } });
  const calls: number[] = [];
  const real = bridge.conversation.bind(bridge);
  vi.spyOn(bridge, "conversation").mockImplementation(async (pid: string, after: number) => {
    calls.push(after);
    return real(pid, after);
  });
  return { bridge, calls };
}

const submit = async () => {};

function element(bridge: FakeBridge, liveTick: number, snapshot: Snapshot) {
  return <PrincipalWorkspace bridge={bridge} projectId="p1" snapshot={snapshot} liveTick={liveTick} submit={submit} />;
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });

describe("principal workspace conversation loading (R21A)", () => {
  it("renders the newest turns and session facts from a 9,000-item history and polls only new items", async () => {
    vi.useFakeTimers();
    const page = history();
    const { bridge, calls } = recordingBridge(page);
    const snapshot = { ...baseSnap, head_seq: ITEM_COUNT };

    render(element(bridge, 0, snapshot));
    // Flush the tail read and the full-history backfill.
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });

    expect(screen.getByText("the newest answer")).toBeTruthy();
    expect(screen.getAllByTitle(SESSION).length).toBeGreaterThan(0);
    expect(screen.getAllByTitle(MODEL).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Show earlier/ })).toBeTruthy();
    expect(TURN_PAGE).toBeLessThan(ITEM_COUNT);

    // The first read is the newest window; the full history is read exactly once for "Show earlier".
    expect(calls[0]).toBe(ITEM_COUNT - CONVERSATION_TAIL_WINDOW);
    expect(calls.filter((after) => after === 0)).toHaveLength(1);

    // Subsequent polls ask for items after the newest seq instead of re-reading ~9,000 items.
    const before = calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(CONVERSATION_POLL_MS); });
    expect(calls.length).toBeGreaterThan(before);
    expect(calls[calls.length - 1]).toBe(ITEM_COUNT);
  });

  it("does not restart the initial read when liveTick changes while it is in flight", async () => {
    const page = history();
    const reads: { resolve: (value: ConversationPage) => void }[] = [];
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    vi.spyOn(bridge, "conversation").mockImplementation(() =>
      new Promise<ConversationPage>((resolve) => { reads.push({ resolve }); }));

    const utils = render(element(bridge, 0, baseSnap));
    // A streamed event bumps liveTick: the in-flight read must continue, not be cancelled and restarted.
    utils.rerender(element(bridge, 1, baseSnap));
    expect(reads).toHaveLength(1);

    await act(async () => { reads[0].resolve(page); await Promise.resolve(); });
    expect(screen.getByText("the newest answer")).toBeTruthy();
  });
});
