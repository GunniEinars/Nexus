// Principal workspace (UX mandate §6, Mission 03 §5). Talks to the configured real principal through durable owner
// messages; renders only observed provider output. No simulated typing, no invented activity.
import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { ChevronRight, CircleStop, Send, Wrench } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, ConversationItem, ConversationPage, OwnerMessage, Snapshot } from "../api/types";
import { AgentMark, Empty, Mono, Timestamp, Unknown } from "../design/primitives";

/** Markdown for untrusted model output: GFM, sanitized, raw HTML skipped, links and images neutralised. */
export function SafeMarkdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]} skipHtml
        components={{
          a: ({ children, href }) => <span className="md-link" title={href ?? undefined}>{children}</span>,
          img: ({ alt }) => <span className="md-img">[image: {alt ?? "no description"}]</span>,
        }}>
        {text}
      </ReactMarkdown>
    </div>
  );
}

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

export function PrincipalWorkspace({ bridge, projectId, snapshot, liveTick, submit }: {
  bridge: Bridge; projectId: string; snapshot: Snapshot | null; liveTick: number;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
}) {
  const [page, setPage] = useState<ConversationPage>({ items: [], next_after: 0, messages: [] });
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [mode, setMode] = useState<"message" | "mission">("message");
  const [sending, setSending] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    const load = () => bridge.conversation(projectId, 0)
      .then((p) => { if (alive) { setPage(p); setError(null); } })
      .catch((e) => { if (alive) setError(String(e)); });
    load();
    const t = setInterval(load, 2000);
    return () => { alive = false; clearInterval(t); };
  }, [bridge, projectId, liveTick]);

  const turns = useMemo(() => buildTurns(page.items), [page.items]);
  const delivery = useMemo(() => new Map<string, OwnerMessage>(page.messages.map((m) => [m.message_id, m])), [page.messages]);
  const lastSession = [...page.items].reverse().find((i) => i.kind === "session.started" && i.actor_role === "principal");
  const lease = snapshot?.lease;
  const working = !!lease && lease.holder.startsWith("headless-runner");

  useEffect(() => {
    const el = scroller.current;
    if (el && typeof el.scrollTo === "function") el.scrollTo({ top: el.scrollHeight });
  }, [turns.length]);

  async function send() {
    const body = text.trim();
    if (!body || sending) return;
    setSending(true);
    try { await submit("owner_message", { text: body, mode }); setText(""); } finally { setSending(false); }
  }

  return (
    <div className="principal">
      <section className="conversation" aria-label="Conversation with the principal">
        <div className="conv-scroll" ref={scroller}>
          {error && <p role="alert" className="error">{error}</p>}
          {!turns.length && !error && (
            <Empty title="No conversation yet"
                   detail="Messages you send are stored durably and delivered to the principal at its next activation." />
          )}
          {turns.map((t) => <TurnView key={`${t.type}-${t.seq}`} t={t} delivery={delivery} />)}
        </div>
        <form className="composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <div className="composer-mode" role="radiogroup" aria-label="Send as">
            {(["message", "mission"] as const).map((m) => (
              <button type="button" key={m} role="radio" aria-checked={mode === m}
                      className={`chip ${mode === m ? "on" : ""}`} onClick={() => setMode(m)}>
                {m === "message" ? "Message" : "Mission"}
              </button>
            ))}
          </div>
          <textarea aria-label="Message to the principal" value={text} rows={3}
                    placeholder={mode === "mission" ? "Describe a development mission for the principal…" : "Write to the principal…"}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void send(); } }} />
          <div className="composer-actions">
            <span className="muted">Ctrl+Enter to send · delivered through the supervisor</span>
            <button className="btn primary" type="submit" disabled={!text.trim() || sending}>
              <Send size={14} aria-hidden /> {sending ? "Sending…" : "Send"}
            </button>
          </div>
        </form>
      </section>
      <aside className="principal-side" aria-label="Principal status">
        <div className="pside-head">
          <AgentMark role="principal" size={34} />
          <div>
            <div className="pside-name">Principal engineer</div>
            <div className="muted">{lastSession?.model ? <Mono>{lastSession.model}</Mono>
              : <>model <Unknown what="observed model" /> · configured {snapshot?.configured?.architect_model ?? "unknown"}</>}</div>
          </div>
        </div>
        <dl className="kv">
          <dt>State</dt>
          <dd className="pside-state">{working ? <span className="badge tone-blue">Working</span>
            : snapshot?.supervisor.running ? (
              <>
                <span className="badge tone-slate">Idle</span>
                <span className="muted">woken by messages and handbacks</span>
              </>
            ) : <span className="badge tone-amber">Supervisor not running</span>}</dd>
          <dt>Session</dt><dd>{lastSession?.session_id ? <Mono title={lastSession.session_id}>{lastSession.session_id.slice(0, 13)}…</Mono> : <Unknown />}</dd>
          <dt>Last activation</dt><dd><Timestamp iso={lastSession?.observed_at_utc} /></dd>
          <dt>Advisor</dt><dd className="muted">off (not authorized)</dd>
        </dl>
        {working && (
          <button className="btn danger" onClick={() => submit("cancel_principal", { reason: "owner stop from workspace" })}>
            <CircleStop size={14} aria-hidden /> Stop principal
          </button>
        )}
      </aside>
    </div>
  );
}

function TurnView({ t, delivery }: { t: Turn; delivery: Map<string, OwnerMessage> }) {
  const [open, setOpen] = useState(false);
  if (t.type === "owner") {
    const d = delivery.get(t.messageId);
    return (
      <div className="turn turn-owner">
        <div className="turn-meta"><AgentMark role="owner" size={18} /> You · {t.mode} · <Timestamp iso={t.at} /></div>
        <div className="bubble owner-bubble"><div className="plain">{t.text}</div></div>
        <div className={`delivery delivery-${d?.state ?? "unknown"}`}>{d ? DELIVERY_LABEL[d.state] ?? d.state : "delivery state unknown"}</div>
      </div>
    );
  }
  if (t.type === "principal") {
    return (
      <div className="turn turn-principal">
        <div className="turn-meta"><AgentMark role="principal" size={18} /> Principal{t.model ? <> · <Mono>{t.model}</Mono></> : null} · <Timestamp iso={t.at} /></div>
        <div className="bubble principal-bubble"><SafeMarkdown text={t.text} /></div>
      </div>
    );
  }
  if (t.type === "tools") {
    const failed = t.tools.filter((x) => x.status && x.status !== "completed").length;
    return (
      <div className="turn turn-tools">
        <button className="tools-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          <ChevronRight size={14} className={open ? "rot" : ""} aria-hidden /><Wrench size={13} aria-hidden />
          {t.tools.length} tool call{t.tools.length === 1 ? "" : "s"}
          <span className="muted"> · {Array.from(new Set(t.tools.map((x) => x.name))).slice(0, 5).join(", ")}</span>
          {failed > 0 && <span className="badge tone-rose">{failed} error</span>}
        </button>
        {open && (
          <ul className="tools-list">
            {t.tools.map((x, i) => <li key={i}><Mono>{x.name}</Mono> <span className="muted">{x.status ?? "running or not reported"}</span></li>)}
          </ul>
        )}
      </div>
    );
  }
  return (
    <div className="turn turn-session"><span>{t.label}</span>{t.detail && <span className="muted"> · {t.detail}</span>} · <Timestamp iso={t.at} /></div>
  );
}
