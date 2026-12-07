// R14F: the mobile principal Activity screen (read-only except Pause/Resume).
//
// Everything shown comes from `GET /r/v1/projects/{id}/activations` (the same content-free report the desktop reads).
// The Pause/Resume button is enabled only when the gateway reports that `set_activation_allowance` is allowed for
// this device (`remote.can_set_allowance`). Absence of that flag means "not allowed": the screen then explains that
// pausing needs the desktop. It never infers a permission from a successful read.
//
// The gateway tier itself is out of this task's scope; the principal engineer adds the route and the flag. Text is
// rendered as React text only.
import { useEffect, useState } from "react";
import type { ActivationInfo } from "../api/types";
import {
  ConfirmSheet, EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  isHttpStatus, projectPath, type MobileClientLike,
} from "./shared";

export const ACTIVITY_UNAVAILABLE = "Principal activity is not available from this workstation yet.";
export const ACTIVITY_NEEDS_DESKTOP = "Pausing the principal needs the desktop app.";

const BREAKER_OPEN = "Open — activations were repeating on unchanged pending events, so autonomous activation is "
  + "paused until those events change.";
const BREAKER_CLOSED = "Closed — activations are not repeating on unchanged pending events.";
const NETWORK_WAIT = "Waiting — the principal's provider was unreachable, so activation is deferred without using "
  + "the allowance.";
const NETWORK_OK = "Not waiting — no provider outage is deferring principal activation.";

export function ActivityScreen({ client, projectId, onBack, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  onBack?: () => void;
  onPairAgain?: () => void;
}) {
  const [info, setInfo] = useState<ActivationInfo | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);
  const [sheet, setSheet] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [commandError, setCommandError] = useState<unknown>(null);

  useEffect(() => {
    let alive = true;
    setInfo(null);
    setLoadError(null);
    client
      .get<ActivationInfo>(projectPath(projectId, "/activations"))
      .then((next) => { if (alive) setInfo(next); })
      .catch((error) => { if (alive) setLoadError(error); });
    return () => { alive = false; };
  }, [client, projectId, reload]);

  const allowed = info?.remote?.can_set_allowance === true;
  const pauseLabel = info?.paused ? "Resume principal" : "Pause principal";

  async function submitPause() {
    if (!info || busy) return;
    const nextPaused = !info.paused;
    setBusy(true);
    setCommandError(null);
    setNotice(null);
    try {
      const receipt = await client.command(
        projectId,
        "set_activation_allowance",
        {
          paused: nextPaused,
          reason: nextPaused ? "owner paused the principal from mobile" : "owner resumed the principal from mobile",
        },
        { confirmed: true },
      );
      setNotice(
        `Accepted — not yet executed (${receipt.state}). The supervisor applies the `
        + `${nextPaused ? "pause" : "resume"} on its next tick.`,
      );
      setReload((n) => n + 1);
    } catch (error) {
      setCommandError(error);
    } finally {
      setBusy(false);
      setSheet(false);
    }
  }

  return (
    <MobileSurface>
      <ScreenHeader title="Activity" subtitle="Principal activation allowance" onBack={onBack} />

      <div className="mt-main is-notabbed">
        {loadError != null ? (
          isHttpStatus(loadError, 404) ? (
            <EmptyState title={ACTIVITY_UNAVAILABLE} detail="Update the workstation gateway to enable this screen." />
          ) : (
            <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
          )
        ) : info === null ? (
          <Loading label="Loading principal activity…" />
        ) : (
          <>
            {notice && <p role="status" className="mt-notice">{notice}</p>}
            {commandError != null && (
              <ErrorNotice error={commandError} onRetry={() => setSheet(true)} onPairAgain={onPairAgain} />
            )}

            <section className="mt-card mt-usage" aria-label="Principal activation allowance">
              <div className="mt-card-head">
                <div>
                  <h2 className="mt-card-title">Allowance</h2>
                  <span className="mt-card-sub">
                    {info.allowance.temporary
                      ? `Temporary for today · permanent default ${info.allowance.default}`
                      : "Permanent daily default"}
                  </span>
                </div>
                <span className={`mt-status mt-tone-${info.paused ? "amber" : "emerald"}`}>
                  <span className="mt-dot" aria-hidden />
                  {info.paused ? "paused" : "active"}
                </span>
              </div>
              <dl className="mt-usage-totals">
                <div className="mt-usage-row" data-activity-key="limit">
                  <dt>Allowance</dt><dd className="mt-mono">{info.allowance.limit} for {info.allowance.date}</dd>
                </div>
                <div className="mt-usage-row" data-activity-key="consumed">
                  <dt>Consumed</dt><dd className="mt-mono">{info.consumed}</dd>
                </div>
                <div className="mt-usage-row" data-activity-key="remaining">
                  <dt>Remaining</dt><dd className="mt-mono">{info.remaining}</dd>
                </div>
                <div className="mt-usage-row" data-activity-key="reset">
                  <dt>Resets</dt><dd>{info.reset} · {info.timezone} ({info.utc_offset})</dd>
                </div>
                {info.allowance.reason && (
                  <div className="mt-usage-row" data-activity-key="reason">
                    <dt>Reason</dt><dd>{info.allowance.reason}</dd>
                  </div>
                )}
              </dl>
            </section>

            <section className="mt-card" aria-label="Principal states">
              <div className="mt-card-head">
                <h2 className="mt-card-title">Principal</h2>
                <span className="mt-card-sub">Read-only</span>
              </div>
              <ul className="mt-rows">
                <li className="mt-row">
                  <span className={`mt-status mt-tone-${info.paused ? "amber" : "emerald"}`}>activation</span>
                  <span className="mt-row-main">{info.paused ? "Paused by the owner" : "Active"}</span>
                </li>
                <li className="mt-row">
                  <span className={`mt-status mt-tone-${info.breaker_open ? "amber" : "emerald"}`}>breaker</span>
                  <span className="mt-row-main mt-small">{info.breaker_open ? BREAKER_OPEN : BREAKER_CLOSED}</span>
                </li>
                <li className="mt-row">
                  <span className={`mt-status mt-tone-${info.network_wait ? "amber" : "emerald"}`}>network</span>
                  <span className="mt-row-main mt-small">{info.network_wait ? NETWORK_WAIT : NETWORK_OK}</span>
                </li>
              </ul>
            </section>

            <section className="mt-card" aria-label="Pause principal">
              <div className="mt-card-head">
                <div>
                  <h2 className="mt-card-title">{pauseLabel}</h2>
                  <span className="mt-card-sub">Pausing stops autonomous activations; owner messages still arrive.</span>
                </div>
              </div>
              <button
                type="button"
                className={`mt-btn mt-touch is-block ${info.paused ? "mt-primary" : "mt-danger"}`}
                disabled={!allowed || busy}
                onClick={() => setSheet(true)}
              >
                {pauseLabel}
              </button>
              {!allowed && <p className="mt-muted mt-small" role="status">{ACTIVITY_NEEDS_DESKTOP}</p>}
            </section>
          </>
        )}
      </div>

      <ConfirmSheet
        open={sheet && info !== null && allowed}
        title={info?.paused ? "Resume the principal?" : "Pause the principal?"}
        body={info?.paused
          ? "Autonomous principal activations resume on the supervisor's next tick."
          : "Autonomous principal activations stop until resumed. Owner messages still reach the principal."}
        confirmLabel={info?.paused ? "Resume" : "Pause"}
        danger={!info?.paused}
        busy={busy}
        onConfirm={() => void submitPause()}
        onCancel={() => setSheet(false)}
      />
    </MobileSurface>
  );
}
