// R25A/D134: the principal conversation opens on the newest page and never re-reads the whole history. These tests
// pin the four behaviours the task requires: one request for a 9,000-item history (session facts included), polling
// only after the newest held seq, "Show earlier" prepending and disappearing at the beginning, and the bounded
// session lookback when the newest page holds no session.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ConversationItem, ConversationPage, DccEvent, Snapshot } from "../api/types";
import {
  CONVERSATION_PAGE_SIZE, CONVERSATION_POLL_MS, PrincipalWorkspace, SESSION_LOOKBACK_MAX_PAGES, TURN_PAGE,
} from "../views/PrincipalWorkspace";

const NOW = "2026-12-08T12:00:00.000Z";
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

const answer = (seq: number, text = `answer ${seq}`): ConversationItem =>
  item(seq, "message.final", "principal", { content: text, model: MODEL });

const session = (seq: number): ConversationItem =>
  item(seq, "session.started", "principal", { model: MODEL, session_id: SESSION });

const page = (items: ConversationItem[], extra: Partial<ConversationPage> = {}): ConversationPage => ({
  items, next_after: items.length ? items[items.length - 1].seq : 0, messages: [], ...extra,
});

const baseSnap: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: NOW,
  supervisor: { running: true, pid: 42, last_tick: NOW, paused: false, stop_requested: false, runtime: "abc" },
  tasks_source: "sqlite", tasks: [], runs: [], head_seq: ITEM_COUNT, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: null, architect_model: MODEL, max_workers: null, auto_architect: false, source: "test" },
};

/** A 9,000-item history whose newest page (the last 500 items) holds the session and the newest answer. */
function history(): ConversationItem[] {
  const items: ConversationItem[] = [];
  for (let seq = 1; seq <= ITEM_COUNT; seq++) {
    if (seq === ITEM_COUNT - 40) items.push(session(seq));
    else items.push(answer(seq, seq === ITEM_COUNT ? "the newest answer" : `answer ${seq}`));
  }
  return items;
}

function emptyBridge(): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {} });
}

function recording(bridge: FakeBridge) {
  const latest: number[] = [];
  const before: number[] = [];
  const after: number[] = [];
  const realLatest = bridge.conversationLatest.bind(bridge);
  const realBefore = bridge.conversationBefore.bind(bridge);
  const realAfter = bridge.conversation.bind(bridge);
  vi.spyOn(bridge, "conversationLatest").mockImplementation(async (p, limit = 500) => {
    latest.push(limit);
    return realLatest(p, limit);
  });
  vi.spyOn(bridge, "conversationBefore").mockImplementation(async (p, cursor, limit = 500) => {
    // conversationLatest delegates to conversationBefore with the largest safe integer; count only older-page reads.
    if (cursor !== Number.MAX_SAFE_INTEGER) before.push(cursor);
    return realBefore(p, cursor, limit);
  });
  vi.spyOn(bridge, "conversation").mockImplementation(async (p, cursor) => {
    after.push(cursor);
    return realAfter(p, cursor);
  });
  return { latest, before, after };
}

const submit = async () => {};

function element(bridge: FakeBridge, liveTick = 0, snapshot: Snapshot = baseSnap) {
  return <PrincipalWorkspace bridge={bridge} projectId="p1" snapshot={snapshot} liveTick={liveTick} submit={submit} />;
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });

describe("principal workspace latest-first conversation (R25A/D134)", () => {
  it("needs one request for a 9,000-item history and shows the last turns and the session facts", async () => {
    vi.useFakeTimers();
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, conversation: { p1: page(history()) } });
    const calls = recording(bridge);

    render(element(bridge));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });

    expect(calls.latest).toEqual([CONVERSATION_PAGE_SIZE]);
    expect(calls.before).toEqual([]);
    expect(calls.after).toEqual([]);                         // no full read, no poll yet
    expect(screen.getByText("the newest answer")).toBeTruthy();
    expect(screen.getAllByTitle(SESSION).length).toBeGreaterThan(0);
    expect(screen.getAllByTitle(MODEL).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Show earlier/ })).toBeTruthy();
    expect(TURN_PAGE).toBeLessThan(CONVERSATION_PAGE_SIZE);
  });

  it("polls only after the newest held seq", async () => {
    vi.useFakeTimers();
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, conversation: { p1: page(history()) } });
    const calls = recording(bridge);

    render(element(bridge));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(CONVERSATION_POLL_MS); });
    await act(async () => { await vi.advanceTimersByTimeAsync(CONVERSATION_POLL_MS); });

    expect(calls.latest).toHaveLength(1);
    expect(calls.before).toEqual([]);
    expect(calls.after.length).toBeGreaterThanOrEqual(2);
    expect(calls.after.every((seq) => seq === ITEM_COUNT)).toBe(true);
  });

  it("prepends the previous page on Show earlier and hides the control at the beginning", async () => {
    const bridge = emptyBridge();
    vi.spyOn(bridge, "conversationLatest").mockResolvedValue(
      page([session(4), answer(5)], { earlier: true, first_seq: 4 }));
    const before = vi.spyOn(bridge, "conversationBefore").mockResolvedValue(
      page([answer(1), answer(2), answer(3)], { earlier: false, first_seq: 1 }));
    vi.spyOn(bridge, "conversation").mockResolvedValue(page([]));

    const { container } = render(element(bridge));
    expect(await screen.findByText("answer 5")).toBeTruthy();
    expect(screen.queryByText("answer 1")).toBeNull();

    const button = screen.getByRole("button", { name: "Show earlier" });
    await act(async () => { fireEvent.click(button); });

    expect(before).toHaveBeenCalledWith("p1", 4, CONVERSATION_PAGE_SIZE);
    expect(await screen.findByText("answer 1")).toBeTruthy();
    const order = Array.from(container.querySelectorAll(".pw-answer-body"))
      .map((el) => el.textContent ?? "");
    expect(order).toEqual(["answer 1", "answer 2", "answer 3", "answer 5"]);
    expect(screen.queryByRole("button", { name: /Show earlier/ })).toBeNull();
  });

  it("finds the session by paging back when the newest page holds none", async () => {
    vi.useFakeTimers();
    const bridge = emptyBridge();
    vi.spyOn(bridge, "conversationLatest").mockResolvedValue(
      page([answer(998), answer(999), answer(1000)], { earlier: true, first_seq: 998 }));
    const before = vi.spyOn(bridge, "conversationBefore").mockResolvedValue(
      page([answer(940), session(950), answer(990)], { earlier: true, first_seq: 940 }));
    vi.spyOn(bridge, "conversation").mockResolvedValue(page([]));

    render(element(bridge));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });

    expect(before).toHaveBeenCalledTimes(1);
    expect(before).toHaveBeenCalledWith("p1", 998, CONVERSATION_PAGE_SIZE);
    expect(screen.getAllByTitle(SESSION).length).toBeGreaterThan(0);
    expect(screen.getByText("answer 1000")).toBeTruthy();
    expect(screen.getByText("answer 940")).toBeTruthy();     // the page walked back for the session is kept
  });

  it("bounds the session lookback when no session is ever found", async () => {
    vi.useFakeTimers();
    const bridge = emptyBridge();
    vi.spyOn(bridge, "conversationLatest").mockResolvedValue(
      page([answer(998), answer(999), answer(1000)], { earlier: true, first_seq: 998 }));
    const before = vi.spyOn(bridge, "conversationBefore").mockImplementation(async (_p, cursor) =>
      page([answer(cursor - 3), answer(cursor - 2), answer(cursor - 1)], { earlier: true, first_seq: cursor - 3 }));
    vi.spyOn(bridge, "conversation").mockResolvedValue(page([]));

    render(element(bridge));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });

    expect(before).toHaveBeenCalledTimes(SESSION_LOOKBACK_MAX_PAGES - 1);   // the newest page counts as the first
    expect(screen.queryByTitle(SESSION)).toBeNull();
    expect(screen.getByText("answer 1000")).toBeTruthy();
  });

  it("does not restart the initial read when liveTick changes while it is in flight", async () => {
    const reads: { resolve: (value: ConversationPage) => void }[] = [];
    const bridge = emptyBridge();
    vi.spyOn(bridge, "conversationLatest").mockImplementation(() =>
      new Promise<ConversationPage>((resolve) => { reads.push({ resolve }); }));
    vi.spyOn(bridge, "conversationBefore").mockResolvedValue(page([]));
    vi.spyOn(bridge, "conversation").mockResolvedValue(page([]));

    const utils = render(element(bridge, 0));
    // A streamed event bumps liveTick: the in-flight read must continue, not be cancelled and restarted.
    utils.rerender(element(bridge, 1));
    expect(reads).toHaveLength(1);

    await act(async () => { reads[0].resolve(page([answer(1, "the newest answer")])); await Promise.resolve(); });
    expect(screen.getByText("the newest answer")).toBeTruthy();
  });
});
