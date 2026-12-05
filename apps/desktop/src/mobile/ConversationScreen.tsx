// Conversation (mission R2, task R2-B): the durable owner/principal thread from `conversation?after&limit`, rendered
// through the desktop's sanitised `SafeMarkdown`. Sending is a standard-tier command: the composer opens a short
// confirmation and only the confirm tap submits `owner_message` with `confirmed: true`. "accepted" is never "done".
import { useEffect, useMemo, useState } from "react";
import { Send } from "lucide-react";
import type { ConversationItem, ConversationPage } from "../api/types";
import { SafeMarkdown } from "../principal/markdown";
import {
  BottomNav, ConfirmSheet, EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  projectPath, type MobileClientLike, type NavTarget,
} from "./shared";

export const MAX_OWNER_TEXT = 20000;
const PAGE = 500;
const MAX_PAGES = 20;

type Mode = "message" | "mission";

interface Turn {
  seq: number;
  owner: boolean;
  content: string;
}

function toTurns(items: ConversationItem[]): Turn[] {
  return items
    .filter((item): item is ConversationItem & { content: string } => typeof item.content === "string" && item.content.trim() !== "")
    .sort((a, b) => a.seq - b.seq)
    .map((item) => ({ seq: item.seq, owner: item.actor_role === "owner", content: item.content }));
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
        const items: ConversationItem[] = [];
        let after = 0;
        for (let page = 0; page < MAX_PAGES; page++) {
          const chunk = await client.get<ConversationPage>(
            projectPath(projectId, `/conversation?after=${after}&limit=${PAGE}`),
          );
          const batch = Array.isArray(chunk.items) ? chunk.items : [];
          items.push(...batch);
          const next = typeof chunk.next_after === "number" ? chunk.next_after : after;
          if (batch.length < PAGE || next <= after) break;
          after = next;
        }
        if (alive) setTurns(toTurns(items));
      } catch (e) {
        if (alive) setLoadError(e);
      }
    })();
    return () => { alive = false; };
  }, [client, projectId, reload]);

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
    <MobileSurface>
      <ScreenHeader title="Conversation" subtitle="You and the principal" />

      <div className="mt-main">
        {loadError != null ? (
          <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : turns === null ? (
          <Loading label="Loading the conversation…" />
        ) : turnsView.length === 0 ? (
          <EmptyState title="No messages yet" detail="Send a message or a mission to the principal below." />
        ) : (
          <div className="mt-thread" aria-label="Conversation">
            {turnsView.map((turn) => (
              <article key={turn.seq} className={`mt-turn ${turn.owner ? "is-owner" : "is-principal"}`}>
                <div className="mt-turn-who">{turn.owner ? "You" : "Principal"}</div>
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
