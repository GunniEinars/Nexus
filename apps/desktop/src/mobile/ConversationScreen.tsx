// Conversation (mission R2, task R2-B; freshness fixed in R5B/D6): the durable owner/principal thread from
// `conversation?after&limit`, rendered through the desktop's sanitised `SafeMarkdown`. Sending is a standard-tier
// command: the composer opens a short confirmation and only the confirm tap submits `owner_message` with
// `confirmed: true`. "accepted" is never "done".
//
// D6: the thread shows the LATEST messages (newest last), not the first page of history. The endpoint only pages
// forward, so `collectConversationTail` opens a bounded window before snapshot.head_seq and walks to the newest item.
// Every message carries a relative time (absolute ISO in `title` and revealed by a long press), the thread scrolls to
// the bottom on open and after a refresh, and the composer stays pinned above the bottom navigation.
import { useEffect, useMemo, useRef, useState } from "react";
import { RefreshCw, Send } from "lucide-react";
import type { ConversationItem, ConversationPage, Snapshot } from "../api/types";
import { SafeMarkdown } from "../principal/markdown";
import {
  BottomNav, ConfirmSheet, EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  projectPath, type MobileClientLike, type NavTarget,
} from "./shared";
import { collectConversationTail } from "./client";

export const MAX_OWNER_TEXT = 20000;
export const CONVERSATION_PAGE = 1000;       // the gateway caps a conversation page at 1000
export const CONVERSATION_MAX_PAGES = 48;    // probe + binary-search bound; the newest item is always reached
export const LONG_PRESS_MS = 500;

type Mode = "message" | "mission";

interface Turn {
  seq: number;
  owner: boolean;
  content: string;
  at: string;
}

/** Ascending by sequence, so the newest turn is rendered last (bottom of the thread). */
function toTurns(items: ConversationItem[]): Turn[] {
  return items
    .filter((item): item is ConversationItem & { content: string } => typeof item.content === "string" && item.content.trim() !== "")
    .sort((a, b) => a.seq - b.seq)
    .map((item) => ({ seq: item.seq, owner: item.actor_role === "owner", content: item.content, at: item.observed_at_utc }));
}

/** Compact age for a timestamp; the absolute ISO value stays available in `title` and on long press. */
export function relativeTime(iso: string, now: number = Date.now()): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return iso;
  const seconds = Math.round((now - t) / 1000);
  if (seconds < 0) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

/**
 * The message time. A long press (or context menu) swaps the compact age for the exact ISO timestamp, so the phone
 * reveals server time without a tooltip; `title` carries it for pointer devices.
 */
function TurnTimestamp({ iso }: { iso: string }) {
  const [revealed, setRevealed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clear = () => {
    if (timer.current !== null) {
      clearTimeout(timer.current);
      timer.current = null;
    }
  };
  useEffect(() => clear, []);

  const start = () => {
    clear();
    timer.current = setTimeout(() => {
      timer.current = null;
      setRevealed(true);
    }, LONG_PRESS_MS);
  };

  return (
    <time
      className="mt-turn-time"
      dateTime={iso}
      title={iso}
      onPointerDown={start}
      onPointerUp={clear}
      onPointerLeave={clear}
      onPointerCancel={clear}
      onContextMenu={(event) => {
        event.preventDefault();
        setRevealed(true);
      }}
    >
      {revealed ? iso : relativeTime(iso)}
    </time>
  );
}

export function ConversationScreen({ client, projectId, onNavigate, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  onNavigate?: (target: NavTarget) => void;
  onPairAgain?: () => void;
}) {
  const [turns, setTurns] = useState<Turn[] | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const [text, setText] = useState("");
  const [mode, setMode] = useState<Mode>("message");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<unknown>(null);
  const [accepted, setAccepted] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setTurns(null);
    setLoadError(null);
    (async () => {
      try {
        // The head sequence lets the tail walk start near the newest event instead of replaying the whole history.
        // A missing snapshot only loses that bound; the conversation request below surfaces a real auth/network error.
        let headSeq: number | null = null;
        try {
          const snapshot = await client.get<Snapshot>(projectPath(projectId, "/snapshot"));
          headSeq = typeof snapshot.head_seq === "number" ? snapshot.head_seq : null;
        } catch {
          headSeq = null;
        }
        const items = await collectConversationTail<ConversationItem>(
          (after, limit) => client.get<ConversationPage>(
            projectPath(projectId, `/conversation?after=${after}&limit=${limit}`),
          ),
          {
            headSeq,
            pageSize: CONVERSATION_PAGE,
            maxPages: CONVERSATION_MAX_PAGES,
          },
        );
        if (alive) setTurns(toTurns(items));
      } catch (e) {
        if (alive) setLoadError(e);
      }
    })();
    return () => { alive = false; };
  }, [client, projectId, reload]);

  // Auto-scroll to the newest turn on open and after every refresh. Guarded because some DOMs (jsdom) lack it.
  useEffect(() => {
    if (turns === null) return;
    const bottom = bottomRef.current;
    if (bottom && typeof bottom.scrollIntoView === "function") bottom.scrollIntoView({ block: "end" });
  }, [turns]);

  const overLimit = text.length > MAX_OWNER_TEXT;
  const canSend = text.trim() !== "" && !overLimit && !sending;

  const turnsView = useMemo(() => turns ?? [], [turns]);

  async function send() {
    if (!canSend) return;
    setSending(true);
    setSendError(null);
    setAccepted(null);
    try {
      const receipt = await client.command(
        projectId,
        "owner_message",
        { text: text.trim(), mode },
        { confirmed: true },
      );
      setConfirmOpen(false);
      setText("");
      setAccepted(receipt.state === "accepted"
        ? `Accepted — not yet answered (${mode})`
        : `Accepted — state ${receipt.state}`);
    } catch (e) {
      setSendError(e);
    } finally {
      setSending(false);
    }
  }

  return (
    <MobileSurface className="is-chat">
      <ScreenHeader
        title="Conversation"
        subtitle="You and the principal"
        right={(
          <button
            type="button"
            className="mt-icon-btn mt-touch"
            aria-label="Refresh conversation"
            onClick={() => setReload((n) => n + 1)}
          >
            <RefreshCw size={18} aria-hidden />
          </button>
        )}
      />

      <div className="mt-main">
        {loadError != null ? (
          <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : turns === null ? (
          <Loading label="Loading the conversation…" />
        ) : turnsView.length === 0 ? (
          <EmptyState title="No messages yet" detail="Send a message or a mission to the principal below." />
        ) : (
          <div className="mt-thread" aria-label="Conversation" aria-live="polite">
            {turnsView.map((turn) => (
              <article key={turn.seq} className={`mt-turn ${turn.owner ? "is-owner" : "is-principal"}`}>
                <div className="mt-turn-head">
                  <span className="mt-turn-who">{turn.owner ? "You" : "Principal"}</span>
                  <TurnTimestamp iso={turn.at} />
                </div>
                <SafeMarkdown text={turn.content} />
              </article>
            ))}
          </div>
        )}

        <section className="mt-card mt-composer" aria-label="Composer">
          <div className="mt-segment" role="group" aria-label="Send as">
            <button
              type="button"
              className={`mt-touch ${mode === "message" ? "is-active" : ""}`}
              aria-pressed={mode === "message"}
              onClick={() => setMode("message")}
            >
              Message
            </button>
            <button
              type="button"
              className={`mt-touch ${mode === "mission" ? "is-active" : ""}`}
              aria-pressed={mode === "mission"}
              onClick={() => setMode("mission")}
            >
              Mission
            </button>
          </div>
          <label className="mt-sr" htmlFor="mt-owner-text">Message to the principal</label>
          <textarea
            id="mt-owner-text"
            className="mt-textarea"
            aria-label="Message to the principal"
            value={text}
            onChange={(e) => { setText(e.currentTarget.value); setAccepted(null); }}
            placeholder={mode === "mission" ? "Describe the mission…" : "Write a message…"}
          />
          <div className="mt-composer-foot">
            <span className={`mt-count ${overLimit ? "is-over" : ""}`}>
              {text.length} / {MAX_OWNER_TEXT}
            </span>
            <button
              type="button"
              className="mt-btn mt-touch mt-primary"
              onClick={() => setConfirmOpen(true)}
              disabled={!canSend}
            >
              <Send size={16} aria-hidden /> Send
            </button>
          </div>
          {overLimit && (
            <p role="alert" className="mt-error mt-error-forbidden" style={{ marginTop: "var(--s-2)" }}>
              The message is longer than {MAX_OWNER_TEXT} characters.
            </p>
          )}
          {accepted && <p role="status" className="mt-accepted">{accepted}</p>}
          {sendError != null && <div style={{ marginTop: "var(--s-3)" }}><ErrorNotice error={sendError} onPairAgain={onPairAgain} /></div>}
        </section>

        {/* Last element in the scroll area: scrolling it into view lands on the newest turn, above the pinned
            composer. A no-op where scrollIntoView is unavailable (jsdom). */}
        <div ref={bottomRef} className="mt-thread-end" aria-hidden />
      </div>

      <ConfirmSheet
        open={confirmOpen}
        title="Send to the principal?"
        body={<>This sends your {mode === "mission" ? "mission" : "message"} to the workstation. It is accepted into the inbox; it is not executed yet.</>}
        confirmLabel="Send"
        busy={sending}
        onConfirm={() => void send()}
        onCancel={() => setConfirmOpen(false)}
      />

      <BottomNav active="chat" onNavigate={onNavigate ?? (() => undefined)} />
    </MobileSurface>
  );
}
