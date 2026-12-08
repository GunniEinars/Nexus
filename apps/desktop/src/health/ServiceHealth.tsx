// R13D (CONSOL §6, §33): the keeper's service health in the desktop.
//
// The read-only half only reads `GET /v1/services` through the bridge. R22A/D123 adds the NEXUS service controls
// beside it: keeper state from `keeper_status`, Enable/Disable, the "start at Windows sign-in" switch and the local
// API lifecycle. Those go through the promoted launcher (`dcc_control`), never the HTTP API, so they stay usable when
// the API is down. Every button is disabled while its action runs and the launcher's result or error is shown.
// Keeper state, service names and paths are untrusted display data and are rendered as React text only.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { ServiceControlAction, ServiceControlResult, ServicesInfo } from "../api/types";
import { Mono, Panel } from "../design/primitives";

/** The narrow reads this panel needs; `Bridge` satisfies it. */
export interface ServiceHealthSource {
  services(): Promise<ServicesInfo | null>;
  serviceControl(action: ServiceControlAction): Promise<ServiceControlResult>;
}

/** Shown when the API has no `/v1/services` route (an older API) or the read fails. */
export const SERVICE_HEALTH_UNAVAILABLE = "service health not available";

/** A service whose restart budget is spent is left alone until the owner starts it after fixing the cause. */
export const BLOCKED_HINT = "Restart budget spent: start it manually after fixing the cause";

/** R22A/D123: the sign-in switch and its explanation, verbatim from the mandate. */
export const AUTOSTART_LABEL = "Start NEXUS when I sign in to Windows";
export const AUTOSTART_EXPLANATION = "Starts the NEXUS keeper at sign-in; it restarts the local API and the project " +
  "supervisors. No administrator rights.";

const POLL_MS = 10_000;
const DETAIL_MAX = 300;

/** Signal 2 tones: ok = emerald; wait/restart = amber; blocked = violet. Anything unknown is slate, never success. */
function toneFor(status: string): string {
  switch (status) {
    case "ok": return "emerald";
    case "wait":
    case "restart": return "amber";
    case "blocked": return "violet";
    default: return "slate";
  }
}

function keeperState(info: ServicesInfo): { running: string; enabled: string; utc: string } {
  return {
    running: info.keeper.running ? "running" : "not running",
    enabled: info.keeper.enabled ? "enabled" : "disabled",
    utc: info.keeper.utc ?? "unknown",
  };
}

/** Interpreter text: says explicitly whether it is the dedicated NEXUS Python (D99). */
function interpreterText(info: ServicesInfo): string {
  return info.python.selected === "dedicated"
    ? "dedicated NEXUS Python"
    : "current interpreter — not the dedicated one";
}

/** One text node so the keeper state never duplicates the read-only `running`/`enabled` values above. */
function keeperText(keeper: ServiceControlResult | null): string {
  if (!keeper) return "unknown";
  const enabled = keeper.enabled === true ? "enabled" : keeper.enabled === false ? "disabled" : "unknown";
  const running = keeper.running === true ? "running" : keeper.running === false ? "not running" : "unknown";
  return `${enabled} · ${running}`;
}

function resultText(action: ServiceControlAction, result: ServiceControlResult): string {
  switch (action) {
    case "keeper_enable": return result.started === false ? "Keeper enabled; it was not started" : "Keeper enabled";
    case "keeper_disable": return "Keeper disabled";
    case "autostart_on": return "NEXUS will start when you sign in";
    case "autostart_off": return "NEXUS will not start when you sign in";
    case "api_start": return result.message || "API starting";
    case "api_restart": return result.message || "API restarting";
    default: return result.message || "done";
  }
}

function errorText(err: unknown): string {
  const message = err instanceof Error ? err.message : String(err);
  return message.slice(0, DETAIL_MAX);
}

export function ServiceHealth({ bridge }: { bridge?: ServiceHealthSource }): JSX.Element {
  const [info, setInfo] = useState<ServicesInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [keeper, setKeeper] = useState<ServiceControlResult | null>(null);
  const [autostart, setAutostart] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<ServiceControlAction | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionResult, setActionResult] = useState<string | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    // No bridge (a mount without data access): report unavailable rather than pretend or fetch another way.
    if (!bridge) {
      setInfo(null);
      setLoaded(true);
      return () => { mounted.current = false; };
    }
    let alive = true;
    const load = () => {
      bridge.services()
        .then((next) => { if (alive) { setInfo(next); setLoaded(true); } })
        .catch(() => { if (alive) { setInfo(null); setLoaded(true); } });
    };
    load();
    const timer = setInterval(load, POLL_MS);
    return () => { alive = false; mounted.current = false; clearInterval(timer); };
  }, [bridge]);

  // R22A: the keeper and sign-in states come from the launcher, not the HTTP API, so they load independently of
  // `/v1/services` (and remain usable when the API is down).
  useEffect(() => {
    if (!bridge) return;
    let alive = true;
    (async () => {
      try {
        const status = await bridge.serviceControl("keeper_status");
        if (alive) setKeeper(status);
      } catch {
        // Leave the keeper state unknown; the Enable/Disable buttons still work.
      }
      try {
        const status = await bridge.serviceControl("autostart_status");
        if (alive) setAutostart(typeof status.autostart === "boolean" ? status.autostart : null);
      } catch {
        // Leave the switch unknown (disabled) rather than claiming it is on or off.
      }
    })();
    return () => { alive = false; };
  }, [bridge]);

  async function run(action: ServiceControlAction) {
    if (!bridge) return;
    setBusy(action);
    setActionError(null);
    setActionResult(null);
    try {
      const result = await bridge.serviceControl(action);
      if (!mounted.current) return;
      if (action === "keeper_enable" || action === "keeper_disable") {
        // The action reports enabled/started; re-read keeper_status for the running flag it does not carry.
        try {
          const status = await bridge.serviceControl("keeper_status");
          if (!mounted.current) return;
          setKeeper(status);
        } catch {
          if (mounted.current) setKeeper((prev) => ({ ...(prev ?? {}), ...result }));
        }
      } else if (action === "keeper_status") {
        setKeeper(result);
      } else if (action === "autostart_on" || action === "autostart_off" || action === "autostart_status") {
        if (typeof result.autostart === "boolean") setAutostart(result.autostart);
      }
      setActionResult(resultText(action, result));
    } catch (err) {
      if (mounted.current) setActionError(errorText(err));
    } finally {
      if (mounted.current) setBusy(null);
    }
  }

  const services = info ? Object.entries(info.keeper.services ?? {}) : [];
  const blocked = services.filter(([, status]) => status === "blocked").map(([name]) => name);
  const keeperInfo = info ? keeperState(info) : null;

  return (
    <Panel title="Service health">
      {!loaded ? (
        <p role="status" className="muted">loading service health…</p>
      ) : info === null ? (
        <p role="status" className="muted">{SERVICE_HEALTH_UNAVAILABLE}</p>
      ) : (
        <>
          <dl className="kv" aria-label="Keeper state">
            <dt>Keeper</dt><dd>{keeperInfo!.running}</dd>
            <dt>Recovery</dt><dd>{keeperInfo!.enabled}</dd>
            <dt>Last check</dt>
            <dd>{keeperInfo!.utc === "unknown" ? <span className="unknown">unknown</span> : keeperInfo!.utc}</dd>
            <dt>Interpreter</dt>
            <dd>
              <Mono>{info.python.path}</Mono>
              {" · "}
              {interpreterText(info)}
            </dd>
          </dl>

          <table aria-label="Keeper services">
            <thead>
              <tr><th scope="col">Service</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {services.map(([name, status]) => (
                <tr key={name}>
                  <td><Mono>{name}</Mono></td>
                  <td><span className={`state-chip tone-${toneFor(status)}`}>{status}</span></td>
                </tr>
              ))}
              {services.length === 0 && (
                <tr><td colSpan={2} className="muted">no services reported</td></tr>
              )}
            </tbody>
          </table>

          {blocked.length > 0 && <p className="warn">{BLOCKED_HINT}</p>}
        </>
      )}

      {bridge && (
        <section aria-label="NEXUS services">
          <h3 className="set-group-title">NEXUS services</h3>
          <dl className="kv" aria-label="NEXUS keeper">
            <dt>Keeper</dt><dd>{keeperText(keeper)}</dd>
          </dl>
          <div className="set-inline">
            <button type="button" className="btn primary" disabled={busy !== null}
                    onClick={() => void run("keeper_enable")}>
              {busy === "keeper_enable" ? "Enabling…" : "Enable"}
            </button>
            <button type="button" className="btn ghost" disabled={busy !== null}
                    onClick={() => void run("keeper_disable")}>
              {busy === "keeper_disable" ? "Disabling…" : "Disable"}
            </button>
          </div>

          <label className="set-inline">
            <input type="checkbox" role="switch" checked={autostart === true}
                   disabled={busy !== null || autostart === null}
                   aria-label={AUTOSTART_LABEL}
                   onChange={(e) => void run(e.target.checked ? "autostart_on" : "autostart_off")} />
            <span>
              <span className="set-strong">{AUTOSTART_LABEL}</span>
              <span className="set-row-desc">{AUTOSTART_EXPLANATION}</span>
            </span>
          </label>

          <div className="set-inline">
            <span className="set-strong">Local API</span>
            <button type="button" className="btn" disabled={busy !== null}
                    onClick={() => void run("api_start")}>
              {busy === "api_start" ? "Starting…" : "Start local API"}
            </button>
            <button type="button" className="btn ghost" disabled={busy !== null}
                    onClick={() => void run("api_restart")}>
              {busy === "api_restart" ? "Restarting…" : "Restart local API"}
            </button>
          </div>

          {actionError && <p role="alert" className="warn">{actionError}</p>}
          {actionResult && <p role="status">{actionResult}</p>}
        </section>
      )}
    </Panel>
  );
}
