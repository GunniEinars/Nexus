// FINISH_PLAN item 2 (APP_VISION_GAP §4): the principal's console controls. Three plain-language actions, each
// asking for a one-line confirmation before it submits exactly one owner command through the supplied `submit`.
// Pause and resume are mutually exclusive based on the status cause; stop is enabled only while the principal works.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { HonestStatus } from "../api/bridge";
import type { CommandKind } from "../api/types";

export const CONSOLE_CONTROLS_UNAVAILABLE = "This NEXUS cannot show the principal's controls yet.";
export const CONSOLE_FEEDBACK_MS = 5000;

type ActionKind = "pause" | "resume" | "stop";

const ACTION_LABEL: Record<ActionKind, string> = {
  pause: "Pause the principal",
  resume: "Resume the principal",
  stop: "Stop the current activation",
};

const ACTION_CONFIRM: Record<ActionKind, string> = {
  pause: "Pause the principal? It will not start new work until you resume it.",
  resume: "Resume the principal? It can start new work again.",
  stop: "The principal stops what it is doing now; nothing is lost and it can be woken again.",
};

function commandFor(kind: ActionKind): { kind: CommandKind; args: Record<string, unknown> } {
  switch (kind) {
    case "pause":
      return {
        kind: "set_activation_allowance",
        args: { paused: true, reason: "owner paused from the console" },
      };
    case "resume":
      return {
        kind: "set_activation_allowance",
        args: { paused: false, reason: "owner resumed from the console" },
      };
    case "stop":
      return {
        kind: "cancel_principal",
        args: { reason: "owner stopped it from the console" },
      };
  }
}

function oneLine(err: unknown): string {
  const text = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
  const line = text.replace(/\s+/g, " ").trim();
  return (line || "Something went wrong.").slice(0, 300);
}

export function ConsoleControls({ status, submit }: {
  status: HonestStatus | null;
  submit(kind: CommandKind, args: Record<string, unknown>): Promise<unknown>;
}): JSX.Element {
  const [confirm, setConfirm] = useState<ActionKind | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);
  const mounted = useRef(true);
  const busyRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (timerRef.current !== null) clearTimeout(timerRef.current);
    };
  }, []);

  const paused = status?.resume?.target === "principal_paused";
  const working = Boolean(status?.who.principal && status.state === "working");

  useEffect(() => {
    if (confirm === "pause" && paused) setConfirm(null);
    if (confirm === "resume" && !paused) setConfirm(null);
    if (confirm === "stop" && !working) setConfirm(null);
  }, [confirm, paused, working]);

  if (!status) {
    return (
      <section className="console-controls" aria-label="Principal controls">
        <p role="status" className="muted">{CONSOLE_CONTROLS_UNAVAILABLE}</p>
      </section>
    );
  }

  async function act(kind: ActionKind) {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setConfirm(null);
    setFeedback(null);
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    let outcome: { ok: boolean; text: string };
    try {
      const cmd = commandFor(kind);
      await submit(cmd.kind, cmd.args);
      outcome = { ok: true, text: "Done" };
    } catch (err) {
      outcome = { ok: false, text: oneLine(err) };
    }
    busyRef.current = false;
    if (!mounted.current) return;
    setBusy(false);
    setFeedback(outcome);
    timerRef.current = setTimeout(() => {
      timerRef.current = null;
      if (mounted.current) setFeedback(null);
    }, CONSOLE_FEEDBACK_MS);
  }

  function button(kind: ActionKind, className: string, disabled = false): JSX.Element {
    return (
      <button
        type="button"
        className={className}
        onClick={() => setConfirm(kind)}
        disabled={disabled || busy}
      >
        {ACTION_LABEL[kind]}
      </button>
    );
  }

  const buttons: JSX.Element[] = [];
  if (!paused) buttons.push(button("pause", "btn"));
  if (paused) buttons.push(button("resume", "btn"));
  buttons.push(button("stop", "btn danger", !working));

  return (
    <section
      className="console-controls"
      aria-label="Principal controls"
      style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--s-2)" }}
    >
      {confirm === null && buttons}
      {confirm !== null && (
        <div className="confirm" role="alertdialog" aria-label={`Confirm ${ACTION_LABEL[confirm].toLowerCase()}`}>
          <p>{ACTION_CONFIRM[confirm]}</p>
          <button className="btn primary" autoFocus disabled={busy} onClick={() => void act(confirm)}>
            {busy ? "Submitting…" : "Confirm"}
          </button>
          <button className="btn ghost" disabled={busy} onClick={() => setConfirm(null)}>Cancel</button>
        </div>
      )}
      {feedback && (feedback.ok
        ? <p role="status" className="muted">{feedback.text}</p>
        : <p role="alert" className="error">{feedback.text}</p>)}
    </section>
  );
}
