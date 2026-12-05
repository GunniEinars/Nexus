// Principal workspace (UX mandate §6, Mission 03 §5, SIGNAL_2.md §6). Talks to the configured real principal through
// durable owner messages; renders only observed provider output. No simulated typing, no invented activity: the
// "working" indicator follows the activation lease, delivery states follow the inbox records.
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from "react";
import {
  ArrowDown, Check, CheckCheck, ChevronRight, CircleAlert, Clock, PanelRightClose, PanelRightOpen, Send, Wrench,
} from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, ConversationItem, DccEvent, ConversationPage, OwnerMessage, Snapshot } from "../api/types";
import { AgentMark, Mono, Timestamp } from "../design/primitives";
import { principalWorking } from "../shell/status";
import { CopyButton, SafeMarkdown } from "../principal/markdown";
import { ContextPanel } from "../principal/ContextPanel";
import "./PrincipalWorkspace.css";
import { ExecutionControl } from "../principal/ExecutionControl";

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
    const p = it.payload as Record<string, unknown>;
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

const STARTERS: { title: string; text: string; mode: "message" | "mission" }[] = [
  { title: "Status report", mode: "message",
    text: "Give me a status report: what is in progress, what is blocked, and what needs my decision?" },
  { title: "Critical path", mode: "message",
    text: "Review the current plan. What is the critical path, and what is the biggest risk to it?" },
  { title: "Quality check", mode: "message",
    text: "Summarise the latest test results and review corrections. Which areas are failing or fragile?" },
  { title: "Plan a mission", mode: "mission",
    text: "Mission: " },
];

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

export function PrincipalWorkspace({ bridge, projectId, snapshot, liveTick, submit, events = [] }: {
  bridge: Bridge; projectId: string; snapshot: Snapshot | null; liveTick: number;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void; events?: DccEvent[];
}) {
  const [page, setPage] = useState<ConversationPage>({ items: [], next_after: 0, messages: [] });
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [text, setText] = useState("");
  const [mode, setMode] = useState<"message" | "mission">("message");
  const [sendState, setSendState] = useState<{ kind: "idle" | "sending" | "sent" | "error"; detail?: string }>({ kind: "idle" });
  const [limit, setLimit] = useState(TURN_PAGE);
  const [atBottom, setAtBottom] = useState(true);
  const [unseen, setUnseen] = useState(0);
  const [sideOpen, setSideOpen] = useState(() => store.get("dcc.principal.context") !== "closed");
  const [sideW, setSideW] = useState(() => {
    const n = Number(store.get("dcc.principal.contextWidth"));
    return Number.isFinite(n) && n >= SIDE_MIN && n <= SIDE_MAX ? n : SIDE_DEFAULT;
  });
  const scroller = useRef<HTMLDivElement>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const atBottomRef = useRef(true);
  const lastCount = useRef(0);
  const restore = useRef<{ h: number; top: number } | null>(null);
  const sentTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    setPage({ items: [], next_after: 0, messages: [] }); setLoaded(false); setLimit(TURN_PAGE);
    lastCount.current = 0; atBottomRef.current = true; setAtBottom(true); setUnseen(0);
  }, [projectId]);

  useEffect(() => {
    let alive = true;
    const load = () => bridge.conversation(projectId, 0)
      .then((p) => {
        if (!alive) return;
        setPage((prev) => (pageKey(prev) === pageKey(p) ? prev : p)); setError(null); setLoaded(true);
      })
      .catch((e) => { if (alive) { setError(String(e)); setLoaded(true); } });
    load();
    const t = setInterval(load, 2000);
    return () => { alive = false; clearInterval(t); };
  }, [bridge, projectId, liveTick]);

  useEffect(() => () => { if (sentTimer.current) clearTimeout(sentTimer.current); }, []);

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
  const visible = turns.length > limit ? turns.slice(turns.length - limit) : turns;
  const hidden = turns.length - visible.length;

  const scrollToBottom = useCallback((smooth: boolean) => {
    const el = scroller.current;
    if (el && typeof el.scrollTo === "function") el.scrollTo({ top: el.scrollHeight, behavior: smooth && !reducedMotion() ? "smooth" : "auto" });
    atBottomRef.current = true; setAtBottom(true); setUnseen(0);
  }, []);

  // Follow new turns only while the owner is reading the latest; otherwise count them for the jump button.
  useLayoutEffect(() => {
    const added = turns.length - lastCount.current;
    if (added > 0) {
      if (atBottomRef.current || lastCount.current === 0) scrollToBottom(lastCount.current !== 0);
      else setUnseen((u) => u + added);
    }
    lastCount.current = turns.length;
  }, [turns.length, scrollToBottom]);

  useLayoutEffect(() => { if (working && atBottomRef.current) scrollToBottom(false); }, [working, scrollToBottom]);

  // Keep the reading position when earlier turns are revealed above it.
  useLayoutEffect(() => {
    const el = scroller.current, r = restore.current;
    if (el && r) { el.scrollTop = el.scrollHeight - r.h + r.top; restore.current = null; }
  }, [limit]);

  function onScroll() {
    const el = scroller.current;
    if (!el) return;
    const bottom = el.scrollHeight - el.scrollTop - el.clientHeight < 96;
    if (bottom !== atBottomRef.current) { atBottomRef.current = bottom; setAtBottom(bottom); }
    if (bottom) setUnseen(0);
  }

  function showEarlier() {
    const el = scroller.current;
    if (el) restore.current = { h: el.scrollHeight, top: el.scrollTop };
    setLimit((l) => l + TURN_PAGE);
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
    if (!body || sendState.kind === "sending") return;
    setSendState({ kind: "sending" });
    atBottomRef.current = true;
    try {
      await submit("owner_message", { text: body, mode });
      setText("");
      setSendState({ kind: "sent" });
      if (sentTimer.current) clearTimeout(sentTimer.current);
      sentTimer.current = setTimeout(() => setSendState({ kind: "idle" }), 5000);
    } catch (e) {
      setSendState({ kind: "error", detail: String(e) });
    }
  }

  function applyStarter(s: (typeof STARTERS)[number]) {
    setMode(s.mode); setText(s.text); setSendState({ kind: "idle" });
    requestAnimationFrame?.(() => {
      const ta = textarea.current;
      if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
    });
  }

  function toggleSide() {
    setSideOpen((o) => { store.set("dcc.principal.context", o ? "closed" : "open"); return !o; });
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
  const hint = sendState.kind === "sent" ? "Stored in the inbox. The supervisor delivers it at the principal's next activation."
    : sendState.kind === "error" ? `Not sent: ${sendState.detail}`
    : !supervisorRunning ? "Supervisor not running: the message waits in the inbox until it starts."
    : mode === "mission" ? "A mission asks the principal to plan, dispatch and integrate work."
    : "Stored durably and delivered at the principal's next activation.";

  return (
    <div className={`principal pw ${sideOpen ? "" : "pw-side-closed"}`} style={{ "--pw-side": `${sideW}px` } as CSSProperties}>
      <section className="conversation pw-conv" aria-label="Conversation with the principal">
        <div className="pw-bar">
          <div className="pw-bar-meta">
            <span className="pw-bar-title">Conversation</span>
            {turns.length > 0 && <span className="pw-bar-sub">{page.messages.length} owner message{page.messages.length === 1 ? "" : "s"}
              {lastSession?.session_id ? <> · session <Mono title={lastSession.session_id}>{lastSession.session_id.slice(0, 8)}</Mono></> : null}</span>}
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
                <p className="pw-empty-detail">Messages you send are stored durably and delivered to the principal at its next activation.
                  Answers appear here as the principal writes them.</p>
                <div className="pw-starters" aria-label="Suggested prompts">
                  {STARTERS.map((s) => (
                    <button type="button" key={s.title} className="pw-starter" onClick={() => applyStarter(s)}>
                      <span className="pw-starter-title">{s.title}<span className="pw-starter-mode">{s.mode}</span></span>
                      <span className="pw-starter-text">{s.mode === "mission" ? "Describe a development mission for the team…" : s.text}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {hidden > 0 && (
              <div className="pw-earlier">
                <button type="button" className="btn ghost" onClick={showEarlier}>
                  Show earlier ({hidden} older {hidden === 1 ? "entry" : "entries"})
                </button>
              </div>
            )}
            {visible.map((t) => (
              <TurnView key={`${t.type}-${t.seq}`} t={t} minute={minute}
                        delivery={t.type === "owner" ? delivery.get(t.messageId)?.state ?? null : null} />
            ))}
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
          <form className="composer pw-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <textarea ref={textarea} aria-label="Message to the principal" value={text} rows={1}
                      placeholder={mode === "mission" ? "Describe a development mission for the principal…" : "Write to the principal…"}
                      onChange={(e) => { setText(e.target.value); if (sendState.kind !== "sending" && sendState.kind !== "idle") setSendState({ kind: "idle" }); }}
                      onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void send(); } }} />
            <div className="composer-actions pw-composer-row">
              <div className="pw-seg" role="radiogroup" aria-label="Send as">
                {(["message", "mission"] as const).map((m) => (
                  <button type="button" key={m} role="radio" aria-checked={mode === m}
                          className={`pw-seg-btn ${mode === m ? "on" : ""}`} onClick={() => setMode(m)}>
                    {m === "message" ? "Message" : "Mission"}
                  </button>
                ))}
              </div>
              <ExecutionControl bridge={bridge} projectId={projectId} role="principal" submit={submit} refreshKey={liveTick} />
              <span className={`pw-hint ${sendState.kind === "error" ? "is-error" : sendState.kind === "sent" ? "is-sent" : ""}`}
                    aria-live="polite">{hint}</span>
              <span className="pw-kbd" aria-hidden><kbd className="kbd">Ctrl</kbd><kbd className="kbd">Enter</kbd></span>
              <button className={`btn primary pw-send ${sendState.kind === "sent" ? "is-sent" : ""}`} type="submit"
                      disabled={!text.trim() || sendState.kind === "sending"}>
                {sendState.kind === "sent" && !text.trim() ? <Check size={14} aria-hidden /> : <Send size={14} aria-hidden />}
                {sendState.kind === "sending" ? "Sending…" : "Send"}
              </button>
            </div>
          </form>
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
    return (
      <div className="turn turn-owner pw-owner">
        <div className="pw-owner-card">
          <div className="pw-owner-meta">
            <span className={`pw-mode pw-mode-${t.mode === "message" ? "message" : "mission"}`}>{t.mode}</span>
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
          {t.model && <span className="pw-answer-model"><Mono>{t.model}</Mono></span>}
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
