// N23 (audit 4.1): a compact strip above the Send button that answers "Will this actually run?". It reads the
// facts the app already has (the project snapshot plus the activation allowance, the autonomy switch and owner
// alerts) and shows every blocker with the fix the owner can take. Read-only: the owner makes the fixes in Settings,
// so the strip has no buttons and asks for no confirmation. A null answer means an older NEXUS without that check:
// the strip says so calmly instead of treating it as a failure.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { AlertsInfo, AutonomyInfo, Bridge } from "../../api/bridge";
import type { ActivationInfo, Snapshot } from "../../api/types";
import { readiness } from "./readiness";
import type { ReadinessFacts } from "./readiness";
import "./MissionReadiness.css";

export const READINESS_POLL_MS = 10000;
/** Shown when one of the checks has no route (an older NEXUS): a calm note, never an error. */
export const READINESS_UNAVAILABLE = "A newer NEXUS is needed for the full readiness check.";
/** The exact calm line when nothing blocks the mission. */
export const READINESS_READY = "The principal will pick this up";

export function MissionReadiness({ bridge, projectId, snapshot }: {
  bridge: Bridge;
  projectId: string;
  snapshot: Snapshot;
}): JSX.Element {
  const [activations, setActivations] = useState<ActivationInfo | null>(null);
  const [autonomy, setAutonomy] = useState<AutonomyInfo | null>(null);
  const [alerts, setAlerts] = useState<AlertsInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [nextActivations, nextAutonomy, nextAlerts] = await Promise.all([
        bridge.activations(projectId), bridge.autonomy(), bridge.alerts(),
      ]);
      if (!mounted.current) return;
      setActivations(nextActivations);
      setAutonomy(nextAutonomy);
      setAlerts(nextAlerts);
    } catch {
      // A transient read failure keeps the last known state; the next poll tries again.
    } finally {
      if (mounted.current) setLoaded(true);
    }
  }, [bridge, projectId]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    const t = setInterval(() => void refresh(), READINESS_POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);

  const missing = loaded && (activations === null || autonomy === null || alerts === null);
  const result = readiness(factsFrom(snapshot, activations, autonomy, alerts));
  const tone = !loaded ? "is-checking" : result.ready ? (missing ? "is-unknown" : "is-ready") : "is-blocked";

  return (
    <section className={`readiness ${tone}`} role="status" aria-label="Mission readiness">
      {!loaded && <p className="readiness-checking">Checking whether this can run…</p>}

      {loaded && result.ready && !missing && <p className="readiness-ready">{READINESS_READY}</p>}

      {loaded && !result.ready && (
        <>
          <p className="readiness-heading">This mission will wait</p>
          <ul className="readiness-blockers">
            {result.blockers.map((b) => (
              <li key={b.reason}>
                <span className="readiness-reason">{b.reason}</span>{" "}
                <span className="readiness-fix">{b.fix}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {missing && <p className="readiness-note">{READINESS_UNAVAILABLE}</p>}
    </section>
  );
}

/** Build the pure function's facts from the snapshot and the three read-only reports. */
function factsFrom(snapshot: Snapshot, activations: ActivationInfo | null,
                   autonomy: AutonomyInfo | null, alerts: AlertsInfo | null): ReadinessFacts {
  return {
    autoPrincipal: snapshot.configured?.auto_architect ?? null,
    activationPaused: activations?.paused ?? false,
    activationsRemaining: activations ? activations.remaining : null,
    autonomyPaused: autonomy?.paused ?? false,
    supervisorRunning: snapshot.supervisor.running,
    projectPaused: snapshot.supervisor.paused,
    claudeLimitAlert: (alerts?.alerts ?? []).some((alert) => alert.id.startsWith("claude-limit-")),
    authHold: snapshot.auth_hold ?? null,
  };
}
