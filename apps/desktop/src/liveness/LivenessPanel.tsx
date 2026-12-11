// G6 (FINISH_PLAN): who is working right now, in plain words. The panel renders exactly the
// `GET /v1/projects/{id}/liveness` contract through the bridge: one short row per worker or principal with a
// coloured state and the reason the back end gave. Raw run ids are never shown. It polls every 10 s and stops on
// unmount. A null answer means an older NEXUS without the route, shown as a calm notice rather than an error.
import { useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, LivenessInfo, LivenessRun } from "../api/bridge";
import { Panel } from "../design/primitives";

export const LIVENESS_POLL_MS = 10_000;
/** Shown when the API has no `/v1/projects/{id}/liveness` route (an older NEXUS). */
export const LIVENESS_UNAVAILABLE = "Activity details need a newer NEXUS";
/** Shown when the first read fails and no answer has arrived yet; the next poll tries again. */
export const LIVENESS_READ_FAILED = "Could not check who is active just now; trying again shortly";
/** Shown when the back end reports no running work for the project. */
export const LIVENESS_EMPTY = "No workers are running for this project right now.";

export interface LivenessState {
  tone: "emerald" | "slate" | "amber" | "violet" | "rose";
  label: string;
  live: boolean;
}

function untilText(resumeUtc: string | null): string {
  if (!resumeUtc) return "until the limit clears";
  const t = Date.parse(resumeUtc);
  return Number.isNaN(t) ? "until the limit clears" : `until ${new Date(t).toLocaleString()}`;
}

/** Plain label and tone for each harness state; anything unknown is slate, never shown as success. */
export function livenessState(run: LivenessRun): LivenessState {
  switch (run.state) {
    case "working": return { tone: "emerald", label: "working", live: true };
    case "quiet": return { tone: "slate", label: "quiet", live: false };
    case "waiting_lane": return { tone: "amber", label: "waiting for another job", live: false };
    case "parked_limit":
      return { tone: "violet", label: `paused for Claude limits ${untilText(run.resume_utc)}`, live: false };
    case "stalled": return { tone: "rose", label: "stalled", live: false };
    case "ended": return { tone: "slate", label: "finished", live: false };
    default: return { tone: "slate", label: "state not reported", live: false };
  }
}

/** "Worker" or "Principal" — never the raw run id. */
export function whoLabel(kind: LivenessRun["kind"]): string {
  switch (kind) {
    case "worker": return "Worker";
    case "principal": return "Principal";
    default: return "Run";
  }
}

export function LivenessPanel({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element {
  const [info, setInfo] = useState<LivenessInfo | null>(null);
  const [answered, setAnswered] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () => {
      bridge.liveness(projectId)
        .then((next) => {
          if (!alive) return;
          setInfo(next);
          setAnswered(true);
          setFailed(false);
        })
        .catch(() => {
          // Keep the last known answer; the next poll tries again.
          if (alive) setFailed(true);
        });
    };
    load();
    const timer = setInterval(load, LIVENESS_POLL_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [bridge, projectId]);

  if (!answered) {
    return (
      <Panel title="Who is active">
        {failed
          ? <p role="status" className="muted">{LIVENESS_READ_FAILED}</p>
          : <p role="status" className="muted">Checking who is active…</p>}
      </Panel>
    );
  }

  if (info === null) {
    return (
      <Panel title="Who is active">
        <p role="status" className="muted">{LIVENESS_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const runs = info.runs;

  return (
    <Panel title="Who is active">
      {runs.length === 0 ? (
        <p role="status" className="muted">{LIVENESS_EMPTY}</p>
      ) : (
        <ul aria-label="Active work" style={{
          listStyle: "none", margin: 0, padding: 0,
          display: "flex", flexDirection: "column", gap: "var(--s-2)",
        }}>
          {runs.map((run, index) => {
            const state = livenessState(run);
            return (
              <li key={`${run.kind}-${index}`} style={{
                display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--s-3)",
              }}>
                <span style={{ minWidth: 72, fontWeight: 600 }}>{whoLabel(run.kind)}</span>
                <span className={`state-chip tone-${state.tone}${state.live ? " live" : ""}`} data-state={run.state}>
                  {state.label}
                </span>
                <span style={{ color: "var(--fg-muted)" }}>
                  {run.reason ? run.reason : <span className="muted">no reason reported</span>}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
