// RPB1 (FINISH_PLAN plan item 9, D190): the owner's friction channel. A small ghost button opens a dialog with a
// plain-English question; Send submits the trimmed text as one `report_problem` command (the dialog's Send is the
// confirmation). Success thanks the owner and closes after 3 s; failure keeps the text and shows the error in one line.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { CommandKind } from "../api/types";

export const REPORT_PROBLEM_MAX = 4000;
export const REPORT_PROBLEM_SENT = "Thank you. The principal will look at it, and it will be in the Handback report.";
export const REPORT_PROBLEM_CLOSE_MS = 3000;

type Submit = (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;

function oneLine(err: unknown): string {
  const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
  const line = message.split(/\r?\n/).find((part) => part.trim() !== "") ?? "";
  return line.trim() || "Could not send the report. Please try again.";
}

export function ReportProblem({ submit }: { submit: Submit }): JSX.Element {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busyRef = useRef(false);
  const closeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (closeTimer.current !== null) clearTimeout(closeTimer.current);
  }, []);

  const trimmed = text.trim();
  const valid = trimmed.length >= 1 && trimmed.length <= REPORT_PROBLEM_MAX;

  function openDialog() {
    setText("");
    setError(null);
    setSent(false);
    setSending(false);
    busyRef.current = false;
    setOpen(true);
  }

  function closeDialog() {
    if (closeTimer.current !== null) {
      clearTimeout(closeTimer.current);
      closeTimer.current = null;
    }
    busyRef.current = false;
    setOpen(false);
    setSending(false);
    setSent(false);
    setError(null);
    setText("");
  }

  async function send() {
    if (!valid || busyRef.current) return;
    busyRef.current = true;
    setSending(true);
    setError(null);
    try {
      await submit("report_problem", { text: trimmed });
      setSent(true);
      setSending(false);
      closeTimer.current = setTimeout(() => {
        closeTimer.current = null;
        busyRef.current = false;
        setOpen(false);
        setSent(false);
        setText("");
      }, REPORT_PROBLEM_CLOSE_MS);
    } catch (err) {
      busyRef.current = false;
      setSending(false);
      setError(oneLine(err));
    }
  }

  return (
    <>
      <button type="button" className="btn ghost" onClick={openDialog}>Report a problem</button>
      {open && (
        <div
          className="report-problem-backdrop"
          style={{
            position: "fixed", inset: 0, zIndex: 20, display: "grid", placeItems: "center",
            background: "color-mix(in srgb, var(--bg, #000) 55%, transparent)",
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Report a problem"
            style={{
              width: "min(480px, calc(100vw - 32px))", display: "flex", flexDirection: "column",
              gap: "var(--s-3)", padding: "var(--s-4)", borderRadius: "var(--r-md)",
              background: "var(--bg-elevated, var(--bg))", color: "var(--fg)",
              border: "1px solid var(--border)",
            }}
          >
            <h3 style={{ margin: 0, fontSize: "var(--t-heading)", color: "var(--fg-strong)" }}>Report a problem</h3>
            {sent ? (
              <p role="status" style={{ margin: 0 }}>{REPORT_PROBLEM_SENT}</p>
            ) : (
              <>
                <label style={{ display: "flex", flexDirection: "column", gap: "var(--s-1)" }}>
                  <span className="small muted">What went wrong, and what did you expect?</span>
                  <textarea
                    aria-label="What went wrong, and what did you expect?"
                    rows={5}
                    value={text}
                    disabled={sending}
                    onChange={(event) => setText(event.currentTarget.value)}
                  />
                </label>
                <div className="small muted" aria-live="polite" style={{ textAlign: "right" }}>
                  {`${text.length} / ${REPORT_PROBLEM_MAX}`}
                </div>
                {error !== null && (
                  <p role="alert" style={{ margin: 0, color: "var(--rose)" }}>{error}</p>
                )}
              </>
            )}
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "var(--s-2)" }}>
              {!sent && (
                <button
                  type="button"
                  className="btn primary"
                  disabled={!valid || sending}
                  onClick={() => { void send(); }}
                >
                  Send
                </button>
              )}
              <button type="button" className="btn ghost" onClick={closeDialog}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
