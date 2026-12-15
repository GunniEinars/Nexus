// Principal workspace (UX mandate §6, Mission 03 §5, SIGNAL_2.md §6). Talks to the configured real principal through
// durable owner messages; renders only observed provider output. No simulated typing, no invented activity: the
// "working" indicator follows the activation lease, delivery states follow the inbox records.
import { Fragment, memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from "react";
import {
  ArrowDown, Check, CheckCheck, ChevronRight, CircleAlert, Clock, Copy, PanelRightClose, PanelRightOpen, Send, Wrench,
} from "lucide-react";
import type { Bridge } from "../api/bridge";
import type {
  CommandKind, ConversationItem, CriterionSpec, DccEvent, ConversationPage, Goal, OwnerMessage, Snapshot,
} from "../api/types";
import { AgentMark, Mono, Timestamp } from "../design/primitives";
import { principalWorking } from "../shell/status";
import { CopyButton, SafeMarkdown, copyText } from "../principal/markdown";
import { ContextPanel } from "../principal/ContextPanel";
import "./PrincipalWorkspace.css";
import { ExecutionControl } from "../principal/ExecutionControl";
import { GoalForm } from "../goals/GoalForm";
import { GoalInspector } from "../goals/GoalInspector";
import { missionTextForGoal, newGoalId, planApprovalText, type GoalDraft } from "../goals/model";
import { AttachImages, type AttachImagesHandle } from "./AttachImages";

export { SafeMarkdown };

export type Turn =
  | { type: "owner"; seq: number; at: string; messageId: string; text: string; mode: string }
  | { type: "principal"; seq: number; at: string; text: string; model: string | null }
  | { type: "tools"; seq: number; at: string; tools: { name: string; status: string | null }[] }
  | { type: "session"; seq: number; at: string; label: string; detail?: string };

/** Fold conversation events into turns: consecutive tool events of one activation collapse into one group. */
export function buildTurns(items: ConversationItem[]): Turn[] {
  const out: Turn[] = [];
  const byCall = new Map<string, { name: string; status: string | null }>();
  for (const it of items) {
    const p = (it.payload ?? {}) as Record<string, unknown>;
    if (it.kind === "owner.instruction" && it.content != null) {
      out.push({ type: "owner", seq: it.seq, at: it.observed_at_utc, messageId: String(p.message_id ?? ""),
                 text: it.content, mode: String(p.mode ?? "mission") });
    } else if (it.kind === "message.final" && it.actor_role === "principal" && it.content != null) {
      out.push({ type: "principal", seq: it.seq, at: it.observed_at_utc, text: it.content, model: it.model });
    } else if ((it.kind === "tool.started" || it.kind === "tool.completed") && it.actor_role === "principal") {
      const call = String(p.call_id ?? it.seq);
      const entry = byCall.get(call) ?? { name: String(p.tool ?? "tool"), status: null };
      if (it.kind === "tool.completed") entry.status = String(p.status ?? "completed");
      if (!byCall.has(call)) {
        byCall.set(call, entry);
        const last = out[out.length - 1];
        if (last && last.type === "tools") last.tools.push(entry);
        else out.push({ type: "tools", seq: it.seq, at: it.observed_at_utc, tools: [entry] });
      }
    } else if (it.kind === "session.started" && it.actor_role === "principal") {
      out.push({ type: "session", seq: it.seq, at: it.observed_at_utc, label: "Principal activation started",
                 detail: [it.model, it.session_id && `session ${it.session_id.slice(0, 8)}`].filter(Boolean).join(" · ") });
    } else if (it.kind === "session.ended" && it.actor_role === "principal") {
      out.push({ type: "session", seq: it.seq, at: it.observed_at_utc, label: "Activation ended",
                 detail: `${String(p.reason ?? "")}${p.num_turns != null ? ` · ${p.num_turns} turns` : ""}` });
    }
  }
  return out;
}

const DELIVERY_LABEL: Record<string, string> = {
  queued: "queued for the principal", delivered: "delivered · principal working", answered: "answered", failed: "not answered",
};

/** Turns rendered at once; older turns stay one click away so long histories remain smooth. */
export const TURN_PAGE = 60;

/** How often the conversation is polled for new items. */
export const CONVERSATION_POLL_MS = 2000;

/** R25A/D134: the newest page opened first, and the size of each "Show earlier" page. */
export const CONVERSATION_PAGE_SIZE = 500;

/** R25A/D134: when the newest page holds no session, page back for one, bounded to this many pages in total. */
export const SESSION_LOOKBACK_MAX_PAGES = 10;

/** A principal activation's `session.started` item carries the session facts shown beside the conversation. */
function isPrincipalSession(it: ConversationItem): boolean {
  return it.kind === "session.started" && it.actor_role === "principal";
}

function hasPrincipalSession(items: ConversationItem[]): boolean {
  return items.some(isPrincipalSession);
}

/**
 * Append only items not already held and keep ascending sequence order. A poll that brings nothing returns the same
 * array so the page identity check can skip a re-render.
 */
export function mergeConversation(prev: ConversationItem[], incoming: ConversationItem[]): ConversationItem[] {
  if (incoming.length === 0) return prev;
  const seen = new Set(prev.map((i) => i.seq));
  const added = incoming.filter((i) => !seen.has(i.seq));
  if (added.length === 0) return prev;
  return prev.concat(added).sort((a, b) => a.seq - b.seq);
}

/** R1F: refresh the parent-goal options while the create form is visible, matching the goals panel cadence. */
export const GOAL_FORM_POLL_MS = 10_000;

type Mode = "chat" | "plan" | "goal";
const MODE_LABELS: Record<Mode, string> = { chat: "Chat", plan: "Plan", goal: "Goal" };
const PLAN_HELP = "The principal proposes a plan (tasks, scopes, risks, verification) and does not start work until you approve it.";
const EXECUTE_DIRECT_HELP = "Skips the plan: the principal plans, dispatches and integrates right away.";
const GOAL_HELP = "Define a goal; completion is decided by the evidence gate.";
/** Shown when the last activation recorded no observed model; the text itself is the full hover value (D8). */
const OBSERVED_MODEL_PENDING = "model observed on next activation";
/** H2: honest wording when automatic activation is off; stored is not delivered. */
const AUTOMATIC_OFF_NOTICE = "Automatic activation is off for this project. Your message is saved, but the principal "
  + "will not act on it until activation is turned on (Settings → Runtime).";
const AUTOMATIC_OFF_HINT = "Stored durably. Automatic activation is off, so the principal will not act on it.";
const AUTOMATIC_OFF_SENT = "Stored in the inbox. Automatic activation is off, so the principal will not act on it yet.";
const NOT_RUN_TEXT = "The principal has not run for this project yet.";

const STARTERS: { title: string; text: string; mode: "chat" | "plan" }[] = [
  { title: "Status report", mode: "chat",
    text: "Give me a status report: what is in progress, what is blocked, and what needs my decision?" },
  { title: "Critical path", mode: "chat",
    text: "Review the current plan. What is the critical path, and what is the biggest risk to it?" },
  { title: "Quality check", mode: "chat",
    text: "Summarise the latest test results and review corrections. Which areas are failing or fragile?" },
  { title: "Plan a mission", mode: "plan",
    text: "Mission: " },
];

interface CreatedGoal {
  goal_id: string;
  title: string;
  outcome: string;
  criteria: CriterionSpec[];
}

const goalAcceptedText = (id: string) =>
  `Goal ${id} accepted by NEXUS — the principal was asked to work toward it; completion is decided by the evidence gate`;

const SIDE_MIN = 264, SIDE_MAX = 460, SIDE_DEFAULT = 320;
const store = {
  get(k: string): string | null { try { return window.localStorage.getItem(k); } catch { return null; } },
  set(k: string, v: string) { try { window.localStorage.setItem(k, v); } catch { /* per-viewer convenience only */ } },
};
const reducedMotion = () => {
  try {
    return document.documentElement.dataset.motion === "reduce"
      || (typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  } catch { return false; }
};
const pageKey = (p: ConversationPage) =>
  `${p.next_after}|${p.items.length}|${p.items[p.items.length - 1]?.seq ?? ""}|${p.messages.map((m) => `${m.message_id}:${m.state}`).join(",")}`;

const COPY_FEEDBACK_MS = 1800;

/**
 * Compact icon copy control for values that can be truncated (D8). It copies only on an explicit click and shows
 * brief text feedback; a refused clipboard shows "Copy failed" without disturbing the value or the rest of the view.
 */
export function InlineCopy({ text, label, className = "" }: { text: string; label: string; className?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  async function run() {
    const ok = await copyText(text);
    setState(ok ? "copied" : "failed");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), COPY_FEEDBACK_MS);
  }
  return (
    <span className={`pw-copy ${className}`}>
      <button type="button" className={`icon-btn pw-copy-btn ${state}`} aria-label={label}
              title={state === "failed" ? "Clipboard unavailable" : label} onClick={() => void run()}>
        {state === "copied" ? <Check size={12} aria-hidden /> : <Copy size={12} aria-hidden />}
      </button>
      {state !== "idle" && (
        <span className={`pw-copy-note ${state === "failed" ? "is-failed" : "is-copied"}`} role="status" aria-live="polite">
          {state === "copied" ? "Copied" : "Copy failed"}
        </span>
      )}
    </span>
  );
}

export function PrincipalWorkspace({ bridge, projectId, snapshot, liveTick, submit, events = [] }: {
  bridge: Bridge; projectId: string; snapshot: Snapshot | null; liveTick: number;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void; events?: DccEvent[];
}) {
  const [page, setPage] = useState<ConversationPage>({ items: [], next_after: 0, messages: [] });
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  // R25A/D134: whether older items exist on the server, and the state of a "Show earlier" page read.
  const [earlier, setEarlier] = useState(false);
  const [loadingEarlier, setLoadingEarlier] = useState(false);
  const [earlierError, setEarlierError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [attachmentIds, setAttachmentIds] = useState<string[]>([]);
  const [mode, setMode] = useState<Mode>("chat");
  const [executeDirect, setExecuteDirect] = useState(false);
  const [sendState, setSendState] = useState<{ kind: "idle" | "sending" | "sent" | "error"; detail?: string }>({ kind: "idle" });
  const [goalBusy, setGoalBusy] = useState(false);
  const [goalStatus, setGoalStatus] = useState<string | null>(null);
  // R1F: existing goals offered as parents by the create form. A failed read leaves the list empty, so the select
  // simply offers no parents rather than surfacing an error in the composer.
  const [formGoals, setFormGoals] = useState<Goal[]>([]);
  const [goalsRefresh, setGoalsRefresh] = useState(0);
  const [pendingMission, setPendingMission] = useState<{ goal: CreatedGoal; text: string } | null>(null);
  const [missionError, setMissionError] = useState<string | null>(null);
  const [approving, setApproving] = useState<string | null>(null);
  const [approvalSent, setApprovalSent] = useState<Set<string>>(() => new Set());
  const [approvalError, setApprovalError] = useState<{ messageId: string; message: string } | null>(null);
  const [limit, setLimit] = useState(TURN_PAGE);
  const [atBottom, setAtBottom] = useState(true);
  const [unseen, setUnseen] = useState(0);
  const [sideOpen, setSideOpen] = useState(() => store.get("dcc.principal.context") !== "closed");
  const [sideW, setSideW] = useState(() => {
    const n = Number(store.get("dcc.principal.contextWidth"));
    return Number.isFinite(n) && n >= SIDE_MIN && n <= SIDE_MAX ? n : SIDE_DEFAULT;
  });
  const [goalsOpen, setGoalsOpen] = useState(() => store.get("dcc-goals-panel") === "open");
  const scroller = useRef<HTMLDivElement>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const attachments = useRef<AttachImagesHandle>(null);
  const atBottomRef = useRef(true);
  const lastCount = useRef(0);
  const restore = useRef<{ h: number; top: number } | null>(null);
  const sentTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Older turns added by "Show earlier" are not new arrivals: they must not count toward the "N new" jump button.
  const olderTurns = useRef(0);

  // R25A/D134: open on the newest page instead of reading ~9,000 items from after=0, then poll only items after the
  // newest one already held. The poll must not depend on `liveTick`, or every streamed event would cancel an in-flight
  // read and restart it.
  useEffect(() => {
    let alive = true;
    let inFlight = false;
    let initialDone = false;
    let lastSeq = 0;
    setPage({ items: [], next_after: 0, messages: [] });
    setLoaded(false); setLimit(TURN_PAGE); setError(null);
    setEarlier(false); setLoadingEarlier(false); setEarlierError(null);
    lastCount.current = 0; atBottomRef.current = true; setAtBottom(true); setUnseen(0);
    olderTurns.current = 0;

    const apply = (items: ConversationItem[], messages: ConversationPage["messages"], replace: boolean) => {
      setPage((prev) => {
        const merged = replace ? items : mergeConversation(prev.items, items);
        const next: ConversationPage = {
          items: merged, next_after: merged.length ? merged[merged.length - 1].seq : 0, messages,
        };
        return pageKey(prev) === pageKey(next) ? prev : next;
      });
    };

    const load = async () => {
      if (!alive || inFlight) return;
      inFlight = true;
      try {
        if (!initialDone) {
          const latest = await bridge.conversationLatest(projectId, CONVERSATION_PAGE_SIZE);
          if (!alive) return;
          let items = latest.items;
          let more = latest.earlier ?? false;
          let pages = 1;
          // The session facts come from a `session.started` item. When the newest page does not hold one, page back
          // until it appears or no older items remain, bounded so a session-less project still renders quickly.
          while (!hasPrincipalSession(items) && more && pages < SESSION_LOOKBACK_MAX_PAGES) {
            const cursor = items.length ? items[0].seq : latest.first_seq;
            if (typeof cursor !== "number") { more = false; break; }
            const older = await bridge.conversationBefore(projectId, cursor, CONVERSATION_PAGE_SIZE);
            if (!alive) return;
            pages += 1;
            items = older.items.concat(items);
            more = older.earlier ?? false;
          }
          initialDone = true;
          lastSeq = Math.max(latest.next_after, items.length ? items[items.length - 1].seq : 0);
          apply(items, latest.messages, true);
          setEarlier(more);
          setError(null); setLoaded(true);
        } else {
          // Only items after the newest one held; the whole history is never re-read.
          const p = await bridge.conversation(projectId, lastSeq);
          if (!alive) return;
          lastSeq = Math.max(lastSeq, p.next_after);
          apply(p.items, p.messages, false);
        }
      } catch (e) {
        // Leave initialDone false so a failed newest-page read is retried as the newest page, never from after=0.
        if (alive) { setError(String(e)); setLoaded(true); }
      } finally {
        inFlight = false;
      }
    };

    void load();
    const t = setInterval(() => { void load(); }, CONVERSATION_POLL_MS);
    return () => { alive = false; clearInterval(t); };
  }, [bridge, projectId]);

  useEffect(() => () => { if (sentTimer.current) clearTimeout(sentTimer.current); }, []);

  // R1F: a project change must not leave another project's goals offered as parents. The load effect's `cancelled`
  // flag also drops a response that arrives for the previous project.
  useEffect(() => { setFormGoals([]); setAttachmentIds([]); }, [projectId]);

  // R1F: load the existing goals for the create form's parent select while the goal form is visible, then refresh
  // every 10 s (and after each successful goal_create via `goalsRefresh`). Read errors are ignored: the select just
  // offers no parents. Clearing on a poll error would discard usable options, so the last good list is kept.
  useEffect(() => {
    if (mode !== "goal") return;
    let cancelled = false;
    const load = () => bridge.goals(projectId)
      .then((info) => {
        if (cancelled) return;
        setFormGoals(Array.isArray(info?.goals) ? info.goals : []);
      })
      .catch(() => { /* ignore: no parents are offered until a read succeeds */ });
    load();
    const t = setInterval(load, GOAL_FORM_POLL_MS);
    return () => { cancelled = true; clearInterval(t); };
  }, [bridge, projectId, mode, goalsRefresh]);

  // Relative times in memoised turns refresh once a minute.
  const [minute, setMinute] = useState(0);
  useEffect(() => { const t = setInterval(() => setMinute((m) => m + 1), 60_000); return () => clearInterval(t); }, []);

  const turns = useMemo(() => buildTurns(page.items), [page.items]);
  const delivery = useMemo(() => new Map<string, OwnerMessage>(page.messages.map((m) => [m.message_id, m])), [page.messages]);
  const lastSession = useMemo(() => {
    for (let i = page.items.length - 1; i >= 0; i--) {
      const it = page.items[i];
      if (it.kind === "session.started" && it.actor_role === "principal") return it;
    }
    return undefined;
  }, [page.items]);
  const working = principalWorking(snapshot);
  // H2: a missing snapshot value is "unknown", never "off": only an explicit false disables the promise of action.
  const autoPrincipalOff = snapshot?.configured?.auto_architect === false;
  // Zero activations means no principal turn of any kind (session, tools or answer), not merely no recorded session.
  const hasPrincipalActivity = turns.some((t) => t.type !== "owner");
  const visible = turns.length > limit ? turns.slice(turns.length - limit) : turns;
  const hidden = turns.length - visible.length;

  const ownerTexts = useMemo(() => {
    const texts = new Set<string>();
    for (const turn of turns) if (turn.type === "owner") texts.add(turn.text);
    return texts;
  }, [turns]);

  // The last principal answer after a plan turn and before the next owner turn is the answer to approve.
  const planByPrincipalSeq = useMemo(() => {
    type PlanTurn = Extract<Turn, { type: "owner" }>;
    const map = new Map<number, PlanTurn>();
    let pending: PlanTurn | null = null;
    let answer: Turn | null = null;
    const commit = () => {
      if (pending && answer && pending.messageId) map.set(answer.seq, pending);
      pending = null;
      answer = null;
    };
    for (const turn of turns) {
      if (turn.type === "owner") {
        commit();
        if (turn.mode === "plan") pending = turn;
      } else if (turn.type === "principal" && pending) {
        answer = turn;
      }
    }
    commit();
    return map;
  }, [turns]);

  const scrollToBottom = useCallback((smooth: boolean) => {
    const el = scroller.current;
    if (el && typeof el.scrollTo === "function") el.scrollTo({ top: el.scrollHeight, behavior: smooth && !reducedMotion() ? "smooth" : "auto" });
    atBottomRef.current = true; setAtBottom(true); setUnseen(0);
  }, []);

  // Follow new turns only while the owner is reading the latest; otherwise count them for the jump button. Turns
  // prepended by "Show earlier" are older, not new, so they never count toward the unseen badge.
  useLayoutEffect(() => {
    let added = turns.length - lastCount.current;
    if (added > 0 && olderTurns.current > 0) {
      const older = Math.min(added, olderTurns.current);
      olderTurns.current -= older;
      added -= older;
    }
    if (added > 0) {
      if (atBottomRef.current || lastCount.current === 0) scrollToBottom(lastCount.current !== 0);
      else setUnseen((u) => u + added);
    }
    lastCount.current = turns.length;
  }, [turns.length, scrollToBottom]);

  useLayoutEffect(() => { if (working && atBottomRef.current) scrollToBottom(false); }, [working, scrollToBottom]);

  // Keep the reading position when earlier turns are revealed above it (local reveal or a prepended server page).
  useLayoutEffect(() => {
    const el = scroller.current, r = restore.current;
    if (el && r) { el.scrollTop = el.scrollHeight - r.h + r.top; restore.current = null; }
  }, [limit, page.items.length]);

  function onScroll() {
    const el = scroller.current;
    if (!el) return;
    const bottom = el.scrollHeight - el.scrollTop - el.clientHeight < 96;
    if (bottom !== atBottomRef.current) { atBottomRef.current = bottom; setAtBottom(bottom); }
    if (bottom) setUnseen(0);
  }

  async function showEarlier() {
    const el = scroller.current;
    if (el) restore.current = { h: el.scrollHeight, top: el.scrollTop };
    // Turns already held are revealed first (they are one click away); only then is the previous server page read.
    if (hidden > 0) {
      setLimit((l) => l + TURN_PAGE);
      return;
    }
    const cursor = page.items[0]?.seq;
    if (!earlier || loadingEarlier || typeof cursor !== "number") {
      restore.current = null;
      return;
    }
    setLoadingEarlier(true);
    setEarlierError(null);
    try {
      const p = await bridge.conversationBefore(projectId, cursor, CONVERSATION_PAGE_SIZE);
      const added = buildTurns(p.items).length;
      olderTurns.current += added;
      setPage((prev) => {
        const items = mergeConversation(prev.items, p.items);
        const next: ConversationPage = {
          items, next_after: items.length ? items[items.length - 1].seq : prev.next_after, messages: prev.messages,
        };
        return pageKey(prev) === pageKey(next) ? prev : next;
      });
      setEarlier(p.earlier ?? false);
      if (added > 0) setLimit((l) => l + added);
      if (p.items.length === 0) restore.current = null;
    } catch (e) {
      restore.current = null;
      setEarlierError(String(e));
    } finally {
      setLoadingEarlier(false);
    }
  }

  // Autosize the composer to its content (bounded; CSS sets the minimum).
  useLayoutEffect(() => {
    const ta = textarea.current;
    if (!ta) return;
    ta.style.height = "auto";
    if (ta.scrollHeight > 0) ta.style.height = `${Math.min(ta.scrollHeight, 280)}px`;
  }, [text]);

  async function send() {
    const body = text.trim();
    if (!body || mode === "goal" || sendState.kind === "sending") return;
    const sendMode = mode === "plan" ? (executeDirect ? "mission" : "plan") : "message";
    setSendState({ kind: "sending" });
    atBottomRef.current = true;
    try {
      const args: Record<string, unknown> = { text: body, mode: sendMode };
      if (attachmentIds.length > 0) args.attachments = attachmentIds;
      await submit("owner_message", args);
      setText("");
      attachments.current?.clear();
      setSendState({ kind: "sent" });
      if (sentTimer.current) clearTimeout(sentTimer.current);
      sentTimer.current = setTimeout(() => setSendState({ kind: "idle" }), 5000);
    } catch (e) {
      setSendState({ kind: "error", detail: String(e) });
    }
  }

  async function createGoal(draft: GoalDraft) {
    const goalId = newGoalId(new Date(), Math.random);
    const goal: CreatedGoal = { goal_id: goalId, title: draft.title, outcome: draft.outcome, criteria: draft.criteria };
    const mission = missionTextForGoal(goal);
    setGoalBusy(true); setGoalStatus(null); setPendingMission(null); setMissionError(null);
    try {
      const args: Record<string, unknown> = {
        goal_id: goalId, title: draft.title, outcome: draft.outcome, level: draft.level, criteria: draft.criteria,
      };
      if (draft.priority !== undefined) args.priority = draft.priority;
      if (draft.depends_on !== undefined) args.depends_on = draft.depends_on;
      // R1F: the command contract names this `parent`; the supervisor maps it to `parent_id`. Never send `parent_id`.
      if (draft.parent !== undefined) args.parent = draft.parent;
      // GL7/D87: forward the optional linked mandate; an unlinked goal omits the key entirely.
      if (draft.mandate !== undefined) args.mandate = draft.mandate;
      // R4H/R4I: forward the optional validated limits; a goal with no entered limit omits the key entirely.
      if (draft.limits !== undefined) args.limits = draft.limits;
      await submit("goal_create", args);
      // The new goal can itself become a parent, so reload the options for the next draft.
      setGoalsRefresh((n) => n + 1);
    } catch (e) {
      setGoalBusy(false);
      throw e; // GoalForm shows the error and keeps every input for a retry.
    }
    try {
      await submit("owner_message", { mode: "mission", text: mission });
      setGoalStatus(goalAcceptedText(goalId));
    } catch (e) {
      setPendingMission({ goal, text: mission });
      setMissionError(String(e));
    } finally {
      setGoalBusy(false);
    }
  }

  async function retryMission() {
    if (!pendingMission) return;
    setGoalBusy(true); setMissionError(null);
    try {
      await submit("owner_message", { mode: "mission", text: pendingMission.text });
      setGoalStatus(goalAcceptedText(pendingMission.goal.goal_id));
      setPendingMission(null);
    } catch (e) {
      setMissionError(String(e));
    } finally {
      setGoalBusy(false);
    }
  }

  async function approvePlan(plan: Extract<Turn, { type: "owner" }>) {
    const id = plan.messageId;
    if (!id || approving !== null || approvalSent.has(id)) return;
    setApproving(id); setApprovalError(null);
    try {
      // D66: the approval command releases the work the supervisor held for this plan; the mission tells the
      // principal to execute it.
      await submit("approve", { scope: `plan:${id}`, detail: "plan approved in the Principal workspace" });
      await submit("owner_message", { mode: "mission", text: planApprovalText(id) });
      setApprovalSent((prev) => {
        const next = new Set(prev);
        next.add(id);
        return next;
      });
    } catch (e) {
      setApprovalError({ messageId: id, message: String(e) });
    } finally {
      setApproving(null);
    }
  }

  function applyStarter(s: (typeof STARTERS)[number]) {
    setMode(s.mode); setExecuteDirect(false); setText(s.text); setSendState({ kind: "idle" });
    requestAnimationFrame?.(() => {
      const ta = textarea.current;
      if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
    });
  }

  function toggleSide() {
    setSideOpen((o) => { store.set("dcc.principal.context", o ? "closed" : "open"); return !o; });
  }

  function toggleGoals() {
    setGoalsOpen((o) => { store.set("dcc-goals-panel", o ? "closed" : "open"); return !o; });
  }

  const drag = useRef<{ x: number; w: number } | null>(null);
  function setWidth(w: number) {
    const v = Math.max(SIDE_MIN, Math.min(SIDE_MAX, Math.round(w)));
    setSideW(v); store.set("dcc.principal.contextWidth", String(v));
  }
  function onResizeDown(e: ReactPointerEvent<HTMLDivElement>) {
    drag.current = { x: e.clientX, w: sideW };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }
  function onResizeMove(e: ReactPointerEvent<HTMLDivElement>) {
    if (drag.current) setWidth(drag.current.w - (e.clientX - drag.current.x));
  }
  function onResizeKey(e: ReactKeyboardEvent<HTMLDivElement>) {
    if (e.key === "ArrowLeft") { e.preventDefault(); setWidth(sideW + 16); }
    else if (e.key === "ArrowRight") { e.preventDefault(); setWidth(sideW - 16); }
  }

  const supervisorRunning = !!snapshot?.supervisor.running;
  const modeHint = autoPrincipalOff
    ? AUTOMATIC_OFF_HINT
    : mode === "plan"
      ? (executeDirect ? EXECUTE_DIRECT_HELP : PLAN_HELP)
      : "Stored durably and delivered at the principal's next activation.";
  const hint = sendState.kind === "sent"
    ? (autoPrincipalOff ? AUTOMATIC_OFF_SENT : "Stored in the inbox. The supervisor delivers it at the principal's next activation.")
    : sendState.kind === "error" ? `Not sent: ${sendState.detail}`
    : autoPrincipalOff ? AUTOMATIC_OFF_HINT
    : !supervisorRunning ? "Supervisor not running: the message waits in the inbox until it starts."
    : modeHint;

  return (
    <div className={`principal pw ${sideOpen ? "" : "pw-side-closed"}`} style={{ "--pw-side": `${sideW}px` } as CSSProperties}>
      <section className="conversation pw-conv" aria-label="Conversation with the principal">
        <div className="pw-bar">
          <div className="pw-bar-meta">
            <span className="pw-bar-title">Conversation</span>
            {turns.length > 0 && <span className="pw-bar-sub">{page.messages.length} owner message{page.messages.length === 1 ? "" : "s"}
              {lastSession ? (
                <>
                  {lastSession.session_id ? (
                    <> · session <Mono title={lastSession.session_id}>{lastSession.session_id.slice(0, 8)}</Mono>
                      <InlineCopy text={lastSession.session_id} label="Copy session id" /></>
                  ) : null}
                  <> · model <Mono title={lastSession.model ?? OBSERVED_MODEL_PENDING}>{lastSession.model ?? OBSERVED_MODEL_PENDING}</Mono>
                    {lastSession.model && <InlineCopy text={lastSession.model} label="Copy model id" />}</>
                </>
              ) : hasPrincipalActivity ? (
                <> · model <Mono title={OBSERVED_MODEL_PENDING}>{OBSERVED_MODEL_PENDING}</Mono></>
              ) : (
                <> · {NOT_RUN_TEXT}</>
              )}</span>}
          </div>
          {working && <span className="state-chip tone-violet live pw-bar-chip">Principal working</span>}
          <button type="button" className="icon-btn" onClick={toggleSide} aria-expanded={sideOpen} aria-controls="pw-context"
                  aria-label={sideOpen ? "Hide context panel" : "Show context panel"} title={sideOpen ? "Hide context panel" : "Show context panel"}>
            {sideOpen ? <PanelRightClose size={16} aria-hidden /> : <PanelRightOpen size={16} aria-hidden />}
          </button>
        </div>

        <div className="conv-scroll pw-scroll" ref={scroller} onScroll={onScroll}>
          <div className="pw-thread">
            {error && <p role="alert" className="error pw-error">{error}</p>}
            {!turns.length && !error && loaded && (
              <div className="pw-empty" role="status">
                <div className="pw-empty-mark"><AgentMark role="principal" size={52} /></div>
                <h2 className="pw-empty-title">Talk to your principal engineer</h2>
                <p className="pw-empty-detail">{autoPrincipalOff
                  ? "Messages you send are stored durably. Automatic activation is off, so the principal will not act on them until it is turned on in Settings → Runtime."
                  : "Messages you send are stored durably and delivered to the principal at its next activation. Answers appear here as the principal writes them."}</p>
                <div className="pw-starters" aria-label="Suggested prompts">
                  {STARTERS.map((s) => (
                    <button type="button" key={s.title} className="pw-starter" onClick={() => applyStarter(s)}>
                      <span className="pw-starter-title">{s.title}<span className="pw-starter-mode">{s.mode}</span></span>
                      <span className="pw-starter-text">{s.mode === "plan" ? "Describe a development mission for the team…" : s.text}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {(hidden > 0 || earlier) && (
              <div className="pw-earlier">
                <button type="button" className="btn ghost" onClick={() => void showEarlier()} disabled={loadingEarlier}>
                  {hidden > 0
                    ? `Show earlier (${hidden} older ${hidden === 1 ? "entry" : "entries"})`
                    : loadingEarlier ? "Loading earlier…" : "Show earlier"}
                </button>
                {earlierError && <span role="alert" className="pw-earlier-error">{earlierError}</span>}
              </div>
            )}
            {visible.map((t) => {
              const plan = t.type === "principal" ? planByPrincipalSeq.get(t.seq) : undefined;
              return (
                <Fragment key={`${t.type}-${t.seq}`}>
                  <TurnView t={t} minute={minute}
                            delivery={t.type === "owner" ? delivery.get(t.messageId)?.state ?? null : null} />
                  {plan && (
                    <div className="pw-plan-approve">
                      {ownerTexts.has(planApprovalText(plan.messageId)) ? (
                        <span className="pw-plan-approved">Plan approved</span>
                      ) : approvalSent.has(plan.messageId) ? (
                        <span className="pw-plan-approved">Approval sent — accepted by NEXUS</span>
                      ) : (
                        <button type="button" className="btn" disabled={approving === plan.messageId}
                                onClick={() => void approvePlan(plan)}>
                          {approving === plan.messageId ? "Approving…" : "Approve plan"}
                        </button>
                      )}
                      {approvalError?.messageId === plan.messageId && (
                        <span role="alert" className="pw-plan-error">{approvalError.message}</span>
                      )}
                    </div>
                  )}
                </Fragment>
              );
            })}
            {working && (
              <div className="pw-working" role="status">
                <AgentMark role="principal" size={22} />
                <span className="pw-working-label">Principal is working</span>
                <span className="pw-working-detail">activation lease held{snapshot?.lease?.acquired ? <> since <Timestamp iso={snapshot.lease.acquired} /></> : null}</span>
                <span className="pw-working-bar" aria-hidden><span /></span>
              </div>
            )}
            {snapshot?.auth_hold && !working && (
              <p className="pw-hold-inline" role="alert">Principal activations are halted: {snapshot.auth_hold}</p>
            )}
          </div>
        </div>

        <div className="pw-dock">
          {!atBottom && (
            <button type="button" className="pw-jump" onClick={() => scrollToBottom(true)} aria-label="Jump to latest">
              <ArrowDown size={14} aria-hidden /> {unseen > 0 ? `${unseen} new` : "Latest"}
            </button>
          )}
          <div className="pw-mode-toolbar">
            <div className="pw-seg" role="group" aria-label="Send as">
              {(["chat", "plan", "goal"] as const).map((m) => (
                <button type="button" key={m} aria-pressed={mode === m}
                        className={`pw-seg-btn ${mode === m ? "on" : ""}`} onClick={() => setMode(m)}>
                  {MODE_LABELS[m]}
                </button>
              ))}
            </div>
            {mode === "plan" && (
              <label className="pw-exec-direct">
                <input type="checkbox" checked={executeDirect}
                       onChange={(e) => setExecuteDirect(e.currentTarget.checked)} />
                Execute directly
              </label>
            )}
            {mode === "goal" && (
              <span className="pw-mode-note" title={GOAL_HELP}>{GOAL_HELP}</span>
            )}
          </div>

          {autoPrincipalOff && (
            <div className="pw-mode-toolbar">
              <p className="pw-hold-inline" role="status">{AUTOMATIC_OFF_NOTICE}</p>
            </div>
          )}

          {mode === "goal" ? (
            <div className="pw-goal-dock">
              <GoalForm tasks={snapshot?.tasks ?? []} goals={formGoals} onSubmit={createGoal} busy={goalBusy} />
              {pendingMission && (
                <div className="pw-goal-mission" role="alert">
                  <p>Goal {pendingMission.goal.goal_id} was accepted, but the mission was not sent: {missionError}</p>
                  <button type="button" className="btn" disabled={goalBusy} onClick={() => void retryMission()}>
                    Send the goal mission again
                  </button>
                </div>
              )}
              {goalStatus && <p className="pw-goal-status" role="status">{goalStatus}</p>}
            </div>
          ) : (
            <form className="composer pw-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
              <textarea ref={textarea} aria-label="Message to the principal" value={text} rows={1}
                        placeholder={mode === "plan" ? "Describe what the principal should plan…" : "Write to the principal…"}
                        onChange={(e) => { setText(e.target.value); if (sendState.kind !== "sending" && sendState.kind !== "idle") setSendState({ kind: "idle" }); }}
                        onPaste={(e) => attachments.current?.onPaste(e)}
                        onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void send(); } }} />
              <AttachImages key={projectId} ref={attachments} bridge={bridge} projectId={projectId}
                            onChange={setAttachmentIds} />
              <div className="composer-actions pw-composer-row">
                <ExecutionControl bridge={bridge} projectId={projectId} role="principal" submit={submit} refreshKey={liveTick} />
                <span className={`pw-hint ${sendState.kind === "error" ? "is-error" : sendState.kind === "sent" ? "is-sent" : ""}`}
                      title={hint} aria-live="polite">{hint}</span>
                <span className="pw-kbd" aria-hidden><kbd className="kbd">Ctrl</kbd><kbd className="kbd">Enter</kbd></span>
                <button className={`btn primary pw-send ${sendState.kind === "sent" ? "is-sent" : ""}`} type="submit"
                        disabled={!text.trim() || sendState.kind === "sending"}>
                  {sendState.kind === "sent" && !text.trim() ? <Check size={14} aria-hidden /> : <Send size={14} aria-hidden />}
                  {sendState.kind === "sending" ? "Sending…" : "Send"}
                </button>
              </div>
            </form>
          )}
        </div>
      </section>

      {sideOpen && (
        <>
          <div className="pw-resize" role="separator" aria-orientation="vertical" aria-label="Resize context panel" tabIndex={0}
               aria-valuemin={SIDE_MIN} aria-valuemax={SIDE_MAX} aria-valuenow={sideW}
               onPointerDown={onResizeDown} onPointerMove={onResizeMove} onPointerUp={() => { drag.current = null; }}
               onPointerCancel={() => { drag.current = null; }} onKeyDown={onResizeKey} />
          <aside className="principal-side pw-side" id="pw-context" aria-label="Principal status">
            <ContextPanel snapshot={snapshot} events={events} working={working} lastSession={lastSession} submit={submit} />
            <section className="pw-goals" aria-label="Goals panel">
              <button type="button" className="pw-goals-toggle" aria-expanded={goalsOpen} aria-controls="pw-goals"
                      onClick={toggleGoals}>
                <ChevronRight size={14} className={`pw-goals-chev ${goalsOpen ? "rot" : ""}`} aria-hidden />
                Goals
              </button>
              {goalsOpen && (
                <div className="pw-goals-body" id="pw-goals">
                  <GoalInspector bridge={bridge} projectId={projectId} submit={submit} tasks={snapshot?.tasks ?? []}
                                 autoPrincipal={snapshot?.configured?.auto_architect ?? null} />
                </div>
              )}
            </section>
          </aside>
        </>
      )}
    </div>
  );
}

const DELIVERY_ICON: Record<string, typeof Clock> = { queued: Clock, delivered: Send, answered: CheckCheck, failed: CircleAlert };

const TurnView = memo(function TurnView({ t, delivery }: { t: Turn; delivery: OwnerMessage["state"] | null; minute: number }) {
  const [open, setOpen] = useState(false);
  if (t.type === "owner") {
    const Icon = delivery ? DELIVERY_ICON[delivery] ?? Clock : null;
    const modeKey = t.mode === "message" ? "message" : t.mode === "plan" ? "plan" : "mission";
    const modeLabel = t.mode === "message" ? "chat" : t.mode === "plan" ? "plan" : "mission";
    return (
      <div className="turn turn-owner pw-owner">
        <div className="pw-owner-card">
          <div className="pw-owner-meta">
            <span className={`pw-mode pw-mode-${modeKey}`}>{modeLabel}</span>
            <Timestamp iso={t.at} />
          </div>
          <div className="plain pw-owner-text">{t.text}</div>
        </div>
        <div className={`delivery pw-delivery delivery-${delivery ?? "unknown"}`}>
          {Icon && <Icon size={12} aria-hidden />}
          {delivery ? DELIVERY_LABEL[delivery] ?? delivery : "delivery state unknown"}
        </div>
      </div>
    );
  }
  if (t.type === "principal") {
    return (
      <article className="turn turn-principal pw-answer" aria-label="Principal answer">
        <header className="pw-answer-head">
          <AgentMark role="principal" size={26} />
          <span className="pw-answer-name">Principal</span>
          {t.model && <span className="pw-answer-model"><Mono title={t.model}>{t.model}</Mono></span>}
          <span className="pw-answer-time"><Timestamp iso={t.at} /></span>
          <CopyButton text={t.text} label="Copy answer" className="pw-answer-copy" />
        </header>
        <div className="pw-answer-body"><SafeMarkdown text={t.text} /></div>
      </article>
    );
  }
  if (t.type === "tools") {
    const failed = t.tools.filter((x) => x.status && x.status !== "completed").length;
    const pending = t.tools.filter((x) => !x.status).length;
    const names = Array.from(new Set(t.tools.map((x) => x.name)));
    return (
      <div className="turn turn-tools pw-tools">
        <button type="button" className="tools-toggle pw-tools-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Wrench size={13} aria-hidden />
          <span className="pw-tools-count">{t.tools.length} tool call{t.tools.length === 1 ? "" : "s"}</span>
          <span className="pw-tools-names">
            {names.slice(0, 4).map((n) => <span key={n} className="pw-tool-chip">{n}</span>)}
            {names.length > 4 && <span className="pw-tool-more">+{names.length - 4}</span>}
          </span>
          {failed > 0 && <span className="badge tone-rose">{failed} error</span>}
          {pending > 0 && <span className="pw-tools-pending">{pending} not reported</span>}
          <ChevronRight size={14} className={`pw-tools-chev ${open ? "rot" : ""}`} aria-hidden />
        </button>
        {open && (
          <ul className="tools-list pw-tools-list">
            {t.tools.map((x, i) => (
              <li key={i} className={x.status ? (x.status === "completed" ? "ok" : "bad") : "pending"}>
                <span className="pw-tool-dot" aria-hidden /><Mono>{x.name}</Mono>
                <span className="muted">{x.status ?? "running or not reported"}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  return (
    <div className={`turn turn-session pw-sep ${t.label === "Activation ended" ? "is-end" : "is-start"}`}>
      <span className="pw-sep-label"><span>{t.label}</span>{t.detail && <span className="pw-sep-detail"> · {t.detail}</span>}
        <span className="pw-sep-detail"> · <Timestamp iso={t.at} /></span></span>
    </div>
  );
}, (a, b) => a.minute === b.minute && a.delivery === b.delivery &&a.t.type === b.t.type && a.t.seq === b.t.seq && turnSig(a.t) === turnSig(b.t));

function turnSig(t: Turn): string {
  switch (t.type) {
    case "owner": return t.text + t.mode + t.at;
    case "principal": return t.text + (t.model ?? "") + t.at;
    case "tools": return t.tools.map((x) => `${x.name}:${x.status ?? ""}`).join("|");
    default: return t.label + (t.detail ?? "") + t.at;
  }
}
