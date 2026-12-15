// D152/D154: owner alerts on every screen (for example "the protected-locations list cannot be read: new worker
// dispatch is paused", or "a security label could not be applied"). Alerts are grouped and coloured by severity
// (most severe first); info alerts may be dismissed by the owner, while action/stopped alerts clear only when the
// condition is gone. The project filter shows global alerts plus the active project's own alerts.
import { useCallback, useEffect, useState } from "react";
import type { CSSProperties, JSX } from "react";
import type { Bridge, OwnerAlert } from "../api/bridge";

export const ALERTS_POLL_MS = 10000;

export type AlertSeverity = "stopped" | "action" | "warning" | "info";

type AlertWithMeta = OwnerAlert & { severity?: string | null; project?: string | null };

const SEVERITY_ORDER: AlertSeverity[] = ["stopped", "action", "warning", "info"];

const SEVERITY_CLASS: Record<AlertSeverity, string> = {
  stopped: "banner-red",
  action: "banner-rose",
  warning: "banner-amber",
  info: "banner-blue banner-info",
};

const SEVERITY_STYLE: Record<AlertSeverity, CSSProperties> = {
  stopped: {
    background: "color-mix(in srgb, var(--rose) 24%, transparent)",
    color: "var(--rose)",
    border: "1px solid var(--rose)",
  },
  action: {
    background: "var(--rose-soft)",
    color: "var(--rose)",
    border: "1px solid color-mix(in srgb, var(--rose) 45%, transparent)",
  },
  warning: {
    background: "var(--amber-soft)",
    color: "var(--amber)",
    border: "1px solid color-mix(in srgb, var(--amber) 45%, transparent)",
  },
  info: {
    background: "var(--blue-soft)",
    color: "var(--blue)",
    border: "1px solid color-mix(in srgb, var(--blue) 40%, transparent)",
  },
};

export function alertSeverity(alert: OwnerAlert): AlertSeverity {
  const severity = (alert as AlertWithMeta).severity;
  return severity === "stopped" || severity === "warning" || severity === "info" ? severity : "action";
}

export function AlertBanner({ bridge, projectId, onDismiss }: {
  bridge: Bridge;
  projectId?: string;
  onDismiss?: (id: string) => void;
}): JSX.Element | null {
  const [alerts, setAlerts] = useState<OwnerAlert[]>([]);
  const refresh = useCallback(async () => {
    try { setAlerts((await bridge.alerts())?.alerts ?? []); } catch { /* keep the last known state */ }
  }, [bridge]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), ALERTS_POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);

  const visible = projectId === undefined ? alerts : alerts.filter((a) => {
    const project = (a as AlertWithMeta).project;
    return !project || project === projectId;
  });
  if (!visible.length) return null;

  const groups = SEVERITY_ORDER
    .map((severity) => ({ severity, items: visible.filter((a) => alertSeverity(a) === severity) }))
    .filter((group) => group.items.length > 0);
  const mostSevere = groups[0].severity;

  return (
    <div role="alert" className={`banner ${SEVERITY_CLASS[mostSevere]}`} aria-label="Owner alerts"
         data-severity={mostSevere} style={SEVERITY_STYLE[mostSevere]}>
      {groups.map((group) => (
        <div key={group.severity} className={`alert-group alert-group-${group.severity}`}
             data-severity={group.severity}>
          {group.items.map((a) => (
            <div key={a.id} className={`alert-item alert-${group.severity}`} data-severity={group.severity}>
              {/* D179: the first line (what is stopped, until when) is read at a glance; details are smaller */}
              <div className="alert-headline" style={{ fontSize: "1.15em", fontWeight: 700 }}>
                {(a.message ?? "An alert needs your attention").split("\n")[0]}
              </div>
              {(a.message ?? "").includes("\n") && (
                <div className="alert-details small">{(a.message ?? "").split("\n").slice(1).join(" ")}</div>
              )}
              <span className="muted small"> (since {a.since ?? "unknown"})</span>
              {group.severity === "info" && (
                <button type="button" className="btn ghost" onClick={() => onDismiss?.(a.id)}>Dismiss</button>
              )}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
