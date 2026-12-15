// S6 (FINISH_PLAN plan item 2, D175): one honest status in the app. This bar renders exactly the `HonestStatus`
// contract through the bridge: one plain-English headline with a colour per state, who is working, up to three
// blockers ("who must act: detail"), and a confirmed Resume when the project is parked or stuck. It polls every 15 s
// and stops on unmount. A null answer means an older NEXUS without the route and is shown as a calm one-line notice.
import { useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, HonestState, HonestStatus, ResumeTarget } from "../../api/bridge";

export const HONEST_STATUS_POLL_MS = 15_000;
/** Shown when the API has no `/v1/projects/{id}/status` route (an older NEXUS). */
export const HONEST_STATUS_UNAVAILABLE = "Project status needs a newer NEXUS";
/** Shown when the first read fails and no answer has arrived yet; the next poll tries again. */
export const HONEST_STATUS_READ_FAILED = "Could not check the status just now; trying again shortly";

/** Tone classes per state: working calm/blue, waiting neutral, parked amber, stuck red, idle grey. */
export const HONEST_STATE_TONE: Record<HonestState, string> = {
  working: "tone-blue",
  waiting: "tone-slate",
  parked: "tone-amber",
  stuck: "tone-rose",
  idle: "tone-faint tone-slate",
};

function toneOf(state: HonestState): string {
  return HONEST_STATE_TONE[state] ?? "tone-slate";
}

function asQuestion(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return "Start the mission anyway?";
  return trimmed.endsWith("?") ? trimmed : `${trimmed}?`;
}

/** What the Start-a-mission control says, and whether starting first needs a confirmation question. */
export function startMissionNotice(status: HonestStatus | null): { label: string; confirm: string | null } {
  if (!status) return { label: "Start a mission", confirm: null };
  switch (status.start_mission.state) {
    case "queue":
      return { label: "Queue the mission", confirm: null };
    case "warn":
      return { label: "Start a mission", confirm: asQuestion(status.start_mission.text) };
    case "ok":
    default:
      return { label: "Start a mission", confirm: null };
  }
}

export function HonestStatusBar({ bridge, projectId, onResume }: {
  bridge: Bridge;
  projectId: string;
  /** D178: called with the cause to resume (status.resume.target), never a fixed action. */
  onResume?: (target: ResumeTarget) => void;
}): JSX.Element {
  const [status, setStatus] = useState<HonestStatus | null>(null);
  const [answered, setAnswered] = useState(false);
  const [failed, setFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    let alive = true;
    setStatus(null);
    setAnswered(false);
    setFailed(false);
    setConfirming(false);
    const load = () => {
      bridge.honestStatus(projectId)
        .then((next) => {
          if (!alive) return;
          setStatus(next);
          setAnswered(true);
          setFailed(false);
        })
        .catch(() => {
          // Keep the last known answer; the next poll tries again.
          if (alive) setFailed(true);
        });
    };
    load();
    const timer = setInterval(load, HONEST_STATUS_POLL_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [bridge, projectId]);

  useEffect(() => {
    if (status && status.state !== "parked" && status.state !== "stuck") setConfirming(false);
  }, [status]);

  if (!answered) {
    return (
      <section className="honest-status" aria-label="Project status">
        <p role="status" className="muted">
          {failed ? HONEST_STATUS_READ_FAILED : "Checking the status…"}
        </p>
      </section>
    );
  }

  if (status === null) {
    return (
      <section className="honest-status" aria-label="Project status">
        <p role="status" className="muted">{HONEST_STATUS_UNAVAILABLE}</p>
      </section>
    );
  }

  const tone = toneOf(status.state);
  const principal = status.who.principal;
  const workerCount = status.who.workers.length;
  const blockers = status.blockers.slice(0, 3);
  const resume = status.resume ?? null;
  const canResume = resume !== null;

  return (
    <section
      className={`honest-status ${tone}`}
      data-state={status.state}
      aria-label="Project status"
      style={{
        display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--s-3)",
        padding: "var(--s-2) var(--s-4)", borderRadius: "var(--r-md)",
        border: "1px solid color-mix(in srgb, var(--tone) 40%, transparent)",
        background: "var(--tone-soft)",
      }}
    >
      <div className="honest-status-main" style={{ flex: 1, minWidth: 0 }}>
        <p className={`honest-status-headline ${tone}`} style={{ margin: 0, fontWeight: 600, color: "var(--tone)" }}>
          {status.headline}
        </p>
        {(principal || workerCount > 0) && (
          <div className="honest-status-who muted small">
            {principal && (
              <span className="honest-status-principal">
                Principal: {principal.model} · {principal.kind}
                {principal.account ? ` · ${principal.account}` : ""}
              </span>
            )}
            {principal ? " · " : ""}
            <span className="honest-status-workers">{workerCount} worker(s)</span>
          </div>
        )}
        {blockers.length > 0 && (
          <ul className="honest-status-blockers" aria-label="Blockers" style={{ margin: "var(--s-1) 0 0", paddingLeft: "var(--s-4)" }}>
            {blockers.map((blocker, index) => (
              <li key={`${blocker.task ?? "blocker"}-${index}`}>
                {`${blocker.who_must_act}: ${blocker.detail}`}
              </li>
            ))}
          </ul>
        )}
      </div>
      {canResume && !confirming && (
        <button className="btn primary" onClick={() => setConfirming(true)}>{resume.label}</button>
      )}
      {canResume && confirming && (
        <div className="confirm" role="alertdialog" aria-label="Confirm resume">
          <p>{resume.label}?</p>
          <button
            className="btn primary"
            autoFocus
            onClick={() => { setConfirming(false); onResume?.(resume.target); }}
          >
            Confirm resume
          </button>
          <button className="btn ghost" onClick={() => setConfirming(false)}>Cancel</button>
        </div>
      )}
    </section>
  );
}
