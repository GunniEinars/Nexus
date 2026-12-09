// CP4 (owner mandates READY/SCHED/PRIORITY): the owner updates NEXUS from the app with one action and sees plain
// words only. This view renders exactly the `GET /v1/update` contract (labels and messages, never ids): what runs
// now, whether newer approved work is available, the steps of a run, the outcome, and a one-action rollback.
// Starting an update/rollback is a launcher action like `gate_run_anyway`; the launcher returns at once and this
// panel polls the read-only status, every 2 s while a run is in progress and every 30 s otherwise.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, ControlAction, UpdateInfo, UpdateStep, UpdateStepName } from "../api/bridge";

export const UPDATE_POLL_RUNNING_MS = 2000;
export const UPDATE_POLL_IDLE_MS = 30000;
/** Shown when the API has no `/v1/update` route (an older NEXUS). */
export const UPDATE_UNAVAILABLE = "Updating from the app needs a newer NEXUS";

const STEP_ORDER: UpdateStepName[] = ["check", "gate", "snapshot", "promote", "build_app", "install_app", "restart",
  "verify_app"];
const STEP_MARKER: Record<UpdateStep["state"], string> = {
  pending: "○", running: "◐", done: "●", failed: "✕", skipped: "—",
};

/** Every step up to and including `snapshot` runs before `promote`, so a failure there changed nothing. */
function beforePromote(name: UpdateStepName): boolean {
  return STEP_ORDER.indexOf(name) < STEP_ORDER.indexOf("promote");
}

export function UpdatePanel({ bridge }: { bridge: Bridge }): JSX.Element {
  const [info, setInfo] = useState<UpdateInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [confirming, setConfirming] = useState<null | "update" | "rollback">(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const refresh = useCallback(async () => {
    try {
      const next = await bridge.update();
      if (mounted.current) setInfo(next);
    } catch {
      // A transient read failure keeps the last known state; the next poll tries again.
    } finally {
      if (mounted.current) setLoaded(true);
    }
  }, [bridge]);

  useEffect(() => { void refresh(); }, [refresh]);

  // One interval per state: 2 s while a run is in progress (so the steps move) and 30 s otherwise.
  useEffect(() => {
    const delay = info?.state === "running" ? UPDATE_POLL_RUNNING_MS : UPDATE_POLL_IDLE_MS;
    const id = setInterval(() => void refresh(), delay);
    return () => clearInterval(id);
  }, [refresh, info?.state]);

  async function start(action: ControlAction) {
    setBusy(true);
    setActionError(null);
    try {
      await bridge.control(action);
      setConfirming(null);
      await refresh();
    } catch (err) {
      setActionError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  if (!loaded) {
    return (
      <section className="update-panel" aria-label="NEXUS update">
        <p className="muted">Checking for updates…</p>
      </section>
    );
  }

  if (!info) {
    return (
      <section className="update-panel" aria-label="NEXUS update">
        <p>{UPDATE_UNAVAILABLE}</p>
      </section>
    );
  }

  const running = info.state === "running";
  const current = info.current;
  const available = info.available;
  const rollbackTo = info.rollback_to;
  const failedStep = info.steps.find((s) => s.state === "failed") ?? null;

  return (
    <section className="update-panel" aria-label="NEXUS update">
      <h2>NEXUS update</h2>
      {current && <p>Running: {current.label}</p>}

      {available
        ? <p>Update available: {available.label}</p>
        : (!running && <p>NEXUS is up to date</p>)}

      {running && info.steps.length > 0 && (
        <ol className="update-steps" aria-label="Update steps">
          {info.steps.map((step) => (
            <li key={step.name} className={`update-step update-step-${step.state}`} data-state={step.state}>
              <span className="update-step-marker" aria-hidden>{STEP_MARKER[step.state]}</span>
              <span className="update-step-status">{step.state}</span>
              <span className="update-step-label">{step.label}</span>
              {step.detail && <span className="update-step-detail"> — {step.detail}</span>}
            </li>
          ))}
        </ol>
      )}

      {confirming === null && (
        <div className="update-actions">
          {available && (
            <button className="btn primary" onClick={() => setConfirming("update")}
                    disabled={running || busy}>
              Update NEXUS
            </button>
          )}
          {rollbackTo && !running && (
            <button className="btn" onClick={() => setConfirming("rollback")} disabled={busy}>
              Roll back
            </button>
          )}
        </div>
      )}

      {confirming === "update" && available && (
        <div className="confirm" role="alertdialog" aria-label="Confirm NEXUS update">
          <p>Update NEXUS to {available.label}?</p>
          <p>Tests run first. If they fail, nothing changes. When it finishes, reopen NEXUS to use the new version.</p>
          <button className="btn primary" onClick={() => void start("nexus_update")} disabled={busy} autoFocus>
            {busy ? "Starting…" : "Confirm update"}
          </button>
          <button className="btn ghost" onClick={() => setConfirming(null)} disabled={busy}>Cancel</button>
        </div>
      )}

      {confirming === "rollback" && rollbackTo && !running && (
        <div className="confirm" role="alertdialog" aria-label="Confirm rollback">
          <p>Go back to {rollbackTo.label}?</p>
          <button className="btn danger" onClick={() => void start("nexus_rollback")} disabled={busy} autoFocus>
            {busy ? "Starting…" : "Confirm rollback"}
          </button>
          <button className="btn ghost" onClick={() => setConfirming(null)} disabled={busy}>Cancel</button>
        </div>
      )}

      {info.state === "succeeded" && (
        <div className="update-outcome" role="status">
          {info.message && <p>{info.message}</p>}
          {current && <p>Now running: {current.label}</p>}
        </div>
      )}

      {info.state === "failed" && (
        <div className="update-outcome">
          <p className="error" role="alert">{info.message ?? "The update failed."}</p>
          {failedStep && <p>Failed at: {failedStep.label}</p>}
          {failedStep && beforePromote(failedStep.name) && <p>Nothing was changed.</p>}
        </div>
      )}

      {actionError && <p className="error" role="alert">{actionError}</p>}
    </section>
  );
}
