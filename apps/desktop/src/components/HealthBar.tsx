// Compact status bar shown on every screen (DECISIONS D23/D25). Pure presentational component: the parent owns
// polling and re-renders it, so there are no timers here. All provider/model/drift/auth-hold strings are
// untrusted display data: React renders them as text, never as HTML.
import type { JSX } from "react";
import type { StreamStatus } from "../api/bridge";
import type { Snapshot } from "../api/types";

export interface HealthBarProps {
  apiReachable: boolean | null; // null = not yet known
  apiError?: string | null;
  stream: StreamStatus | null; // null = no project selected / no stream
  snapshot: Snapshot | null;
  lastEventObservedAt: string | null; // observed_at_utc of the newest event seen, or null
  newestSeq?: number | null; // newest event seq actually retained; null/undefined = not known
  now?: number; // ms epoch, for tests; default Date.now()
  /** Optional restart control shown inside the stale-runtime warning (SECDEC §7). Omitted: text only. */
  onRestartApi?: () => void;
  restarting?: boolean; // disables the button and shows "Restarting…" while a restart runs
}

const UNKNOWN = "unknown";

/**
 * Age of an event as a short relative string: "<n>s ago" under 120 s, "<n>m ago" under 120 min, else "<n>h ago".
 * Future timestamps clamp to "0s ago"; null or unparseable input is "unknown".
 */
export function formatAge(fromIso: string | null, nowMs: number): string {
  if (fromIso === null) return UNKNOWN;
  const then = Date.parse(fromIso);
  if (Number.isNaN(then)) return UNKNOWN;
  const elapsed = Math.max(0, nowMs - then);
  if (elapsed < 120_000) return `${Math.floor(elapsed / 1_000)}s ago`;
  if (elapsed < 7_200_000) return `${Math.floor(elapsed / 60_000)}m ago`;
  return `${Math.floor(elapsed / 3_600_000)}h ago`;
}

function apiText(apiReachable: boolean | null): string {
  if (apiReachable === null) return UNKNOWN;
  return apiReachable ? "reachable" : "unreachable";
}

function driftText(drift: string[] | null): string {
  if (drift === null) return UNKNOWN;
  if (drift.length === 0) return "none";
  return drift.join(", ");
}

export function HealthBar({
  apiReachable,
  apiError = null,
  stream,
  snapshot,
  lastEventObservedAt,
  newestSeq = null,
  now = Date.now(),
  onRestartApi,
  restarting = false,
}: HealthBarProps): JSX.Element {
  const drift = snapshot?.drift ?? null;
  const authHold = snapshot ? snapshot.auth_hold : null;

  // T7C: the API process can outlive a runtime promotion (T7B's `api_runtime`). Older APIs omit the block, so
  // only an explicit `stale: true` warns. SECDEC §7 adds the optional restart control inside the warning.
  const apiRuntime = snapshot?.api_runtime ?? null;
  const staleApiRuntime = apiRuntime?.stale === true;
  const servingRuntime = apiRuntime?.serving ?? null;
  const promotedRuntime = apiRuntime?.promoted ?? null;
  // Ids are untrusted display data. They are only shown when both are known (stale is only true for two known,
  // differing ids); an empty string is treated as not known rather than rendered as a blank.
  const runtimeIdsKnown =
    servingRuntime !== null && servingRuntime !== "" && promotedRuntime !== null && promotedRuntime !== "";

  return (
    <div className="health-bar">
    <section role="status" aria-label="Health" className="health">
      <span className="health-item">
        <span className="health-label">API:</span>{" "}
        <span className={apiReachable === true ? "ok" : apiReachable === false ? "warn" : "muted"}>
          {apiText(apiReachable)}
        </span>
        {apiError ? <span className="error"> — {apiError}</span> : null}
      </span>

      <span className="health-item">
        <span className="health-label">Stream:</span>{" "}
        {stream ? (
          <>
            <span className={stream.state === "reconnecting" || stream.state === "closed" ? "warn" : "ok"}>
              {stream.state}
            </span>{" "}
            <span className="muted">last seq {newestSeq ?? UNKNOWN}</span>
            {stream.detail ? <span className="muted"> — {stream.detail}</span> : null}
          </>
        ) : (
          <span className="muted">{UNKNOWN}</span>
        )}
      </span>

      <span className="health-item">
        <span className="health-label">Last event:</span>{" "}
        <span>{formatAge(lastEventObservedAt, now)}</span>
      </span>

      <span className="health-item">
        <span className="health-label">Supervisor:</span>{" "}
        {snapshot ? (
          <>
            <span>
              {snapshot.supervisor.running
                ? `running (pid ${snapshot.supervisor.pid ?? UNKNOWN})`
                : "not running"}
            </span>
            {snapshot.supervisor.paused ? (
              <>
                <span> · </span>
                <span className="warn">dispatch paused</span>
              </>
            ) : null}
            {snapshot.supervisor.stop_requested ? (
              <>
                <span> · </span>
                <span className="warn">stop requested</span>
              </>
            ) : null}
          </>
        ) : (
          <span className="muted">{UNKNOWN}</span>
        )}
      </span>

      <span className="health-item">
        <span className="health-label">Drift:</span>{" "}
        <span className={drift !== null && drift.length > 0 ? "warn" : "muted"}>{driftText(drift)}</span>
      </span>

      <span className="health-item">
        <span className="health-label">Models:</span>{" "}
        <span>worker {snapshot?.configured.worker_model ?? UNKNOWN} (configured)</span>
        <span> · </span>
        <span>principal {snapshot?.configured.architect_model ?? UNKNOWN} (configured)</span>
      </span>
    </section>
    {/* Sibling of the Health status region, not nested: nested live regions are announced unreliably. */}
    {staleApiRuntime ? (
      <div role="status" className="health">
        <span className="health-item warn">
          <span>Local API serves an older runtime — restart the API</span>
          {runtimeIdsKnown ? (
            <>
              {" "}
              <span className="muted mono">
                serving {servingRuntime} · promoted {promotedRuntime}
              </span>
            </>
          ) : null}
        </span>
        {onRestartApi ? (
          <>
            {" "}
            <button className="btn ghost" onClick={onRestartApi} disabled={restarting}>
              {restarting ? "Restarting…" : "Restart API"}
            </button>
          </>
        ) : null}
      </div>
    ) : null}
    {/* Sibling of the status region (not nested): two live regions inside each other are announced unreliably. */}
    {authHold !== null ? (
      <div role="alert" className="error health-auth-hold">
        <strong>Auth hold — principal activations halted:</strong> <span>{authHold}</span>
      </div>
    ) : null}
    </div>
  );
}
