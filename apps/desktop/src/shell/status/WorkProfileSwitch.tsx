// WP1 (FINISH_PLAN item 4, D190): the "While I'm working" switch. Off shows "I'm working" with an hours choice
// (1-12, default 8) and a confirmation that explains the temporary settings; on shows when the profile ends (local
// time) plus the server's plain-language description and "I'm done working". Each action confirms first and submits
// exactly one owner command; after submit "Done" or the error shows in one line for five seconds.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { HonestStatus } from "../../api/bridge";
import type { CommandKind } from "../../api/types";

export const WORK_PROFILE_UNAVAILABLE = "This NEXUS cannot switch the work profile yet.";
export const WORK_PROFILE_FEEDBACK_MS = 5000;
export const WORK_PROFILE_MIN_HOURS = 1;
export const WORK_PROFILE_MAX_HOURS = 12;
export const WORK_PROFILE_DEFAULT_HOURS = 8;

const HOURS_OPTIONS = Array.from(
  { length: WORK_PROFILE_MAX_HOURS - WORK_PROFILE_MIN_HOURS + 1 },
  (_, i) => WORK_PROFILE_MIN_HOURS + i,
);

type ActionKind = "working" | "away";

function oneLine(err: unknown): string {
  const text = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
  const line = text.replace(/\s+/g, " ").trim();
  return (line || "Something went wrong.").slice(0, 300);
}

function localTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function workingConfirmText(hours: number): string {
  return `For the next ${hours} hours: one worker at a time, and the principal stops at 70% of your weekly allowance. It switches back by itself.`;
}

export function WorkProfileSwitch({ status, submit }: {
  status: HonestStatus | null;
  submit(kind: CommandKind, args: Record<string, unknown>): Promise<unknown>;
}): JSX.Element {
  const [hours, setHours] = useState(WORK_PROFILE_DEFAULT_HOURS);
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

  if (!status) {
    return (
      <section className="work-profile-switch" aria-label="While I'm working">
        <p role="status" className="muted">{WORK_PROFILE_UNAVAILABLE}</p>
      </section>
    );
  }

  const profile = status.work_profile ?? null;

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
      if (kind === "working") {
        await submit("set_work_profile", { profile: "working", hours });
      } else {
        await submit("set_work_profile", { profile: "away" });
      }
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
    }, WORK_PROFILE_FEEDBACK_MS);
  }

  return (
    <section
      className="work-profile-switch"
      aria-label="While I'm working"
      style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--s-2)" }}
    >
      {confirm === null && profile === null && (
        <>
          <label htmlFor="work-profile-hours" className="small muted">Hours</label>
          <select
            id="work-profile-hours"
            className="btn"
            value={String(hours)}
            onChange={(e) => setHours(Number(e.target.value))}
            disabled={busy}
          >
            {HOURS_OPTIONS.map((n) => (
              <option key={n} value={String(n)}>{n === 1 ? "1 hour" : `${n} hours`}</option>
            ))}
          </select>
          <button type="button" className="btn primary" onClick={() => setConfirm("working")} disabled={busy}>
            I'm working
          </button>
        </>
      )}
      {confirm === null && profile !== null && (
        <>
          <div className="work-profile-active" style={{ minWidth: 0 }}>
            <p style={{ margin: 0, fontWeight: 600 }}>
              While you work, until {localTime(profile.until_utc)}
            </p>
            <p className="muted small" style={{ margin: 0 }}>{profile.describe}</p>
          </div>
          <button type="button" className="btn" onClick={() => setConfirm("away")} disabled={busy}>
            I'm done working
          </button>
        </>
      )}
      {confirm === "working" && (
        <div className="confirm" role="alertdialog" aria-label="Confirm I'm working">
          <p>{workingConfirmText(hours)}</p>
          <button className="btn primary" autoFocus disabled={busy} onClick={() => void act("working")}>
            {busy ? "Submitting…" : "Confirm"}
          </button>
          <button className="btn ghost" disabled={busy} onClick={() => setConfirm(null)}>Cancel</button>
        </div>
      )}
      {confirm === "away" && (
        <div className="confirm" role="alertdialog" aria-label="Confirm I'm done working">
          <p>Switch back to your normal worker limit and allowance now?</p>
          <button className="btn primary" autoFocus disabled={busy} onClick={() => void act("away")}>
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
