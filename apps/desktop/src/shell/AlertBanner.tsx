// D152/D154: owner alerts on every screen (for example "the protected-locations list cannot be read: new worker
// dispatch is paused", or "a security label could not be applied"). Read-only: an alert clears itself when the
// condition is gone, so there is nothing to dismiss here.
import { useCallback, useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, OwnerAlert } from "../api/bridge";

export const ALERTS_POLL_MS = 10000;

export function AlertBanner({ bridge }: { bridge: Bridge }): JSX.Element | null {
  const [alerts, setAlerts] = useState<OwnerAlert[]>([]);
  const refresh = useCallback(async () => {
    try { setAlerts((await bridge.alerts())?.alerts ?? []); } catch { /* keep the last known state */ }
  }, [bridge]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), ALERTS_POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);
  if (!alerts.length) return null;
  return (
    <div role="alert" className="banner banner-rose" aria-label="Owner alerts">
      {alerts.map((a) => (
        <div key={a.id} className="alert-item">
          {/* D179: the first line (what is stopped, until when) is read at a glance; details are smaller */}
          <div className="alert-headline" style={{ fontSize: "1.15em", fontWeight: 700 }}>
            {(a.message ?? a.id).split("\n")[0]}
          </div>
          {(a.message ?? "").includes("\n") && (
            <div className="alert-details small">{(a.message ?? "").split("\n").slice(1).join(" ")}</div>
          )}
          <span className="muted small"> (since {a.since ?? "unknown"})</span>
        </div>
      ))}
    </div>
  );
}
