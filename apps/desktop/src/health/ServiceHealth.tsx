// R13D (CONSOL §6, §33): the keeper's service health in the desktop.
//
// Read-only by construction: this panel only reads `GET /v1/services` through the bridge. It has no control that
// starts, stops or restarts anything. Keeper state and service interpreters are runtime facts; service names and
// paths are untrusted display data and are rendered as React text only.
import { useEffect, useState } from "react";
import type { JSX } from "react";
import type { ServicesInfo } from "../api/types";
import { Mono, Panel } from "../design/primitives";

/** The narrow read this panel needs; `Bridge` satisfies it. */
export interface ServiceHealthSource {
  services(): Promise<ServicesInfo | null>;
}

/** Shown when the API has no `/v1/services` route (an older API) or the read fails. */
export const SERVICE_HEALTH_UNAVAILABLE = "service health not available";

/** A service whose restart budget is spent is left alone until the owner starts it after fixing the cause. */
export const BLOCKED_HINT = "Restart budget spent: start it manually after fixing the cause";

const POLL_MS = 10_000;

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

export function ServiceHealth({ bridge }: { bridge?: ServiceHealthSource }): JSX.Element {
  const [info, setInfo] = useState<ServicesInfo | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    // No bridge (a mount without data access): report unavailable rather than pretend or fetch another way.
    if (!bridge) {
      setInfo(null);
      setLoaded(true);
      return;
    }
    let alive = true;
    const load = () => {
      bridge.services()
        .then((next) => { if (alive) { setInfo(next); setLoaded(true); } })
        .catch(() => { if (alive) { setInfo(null); setLoaded(true); } });
    };
    load();
    const timer = setInterval(load, POLL_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [bridge]);

  if (!loaded) {
    return (
      <Panel title="Service health">
        <p role="status" className="muted">loading service health…</p>
      </Panel>
    );
  }

  if (info === null) {
    return (
      <Panel title="Service health">
        <p role="status" className="muted">{SERVICE_HEALTH_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const keeper = keeperState(info);
  const services = Object.entries(info.keeper.services ?? {});
  const blocked = services.filter(([, status]) => status === "blocked").map(([name]) => name);

  return (
    <Panel title="Service health">
      <dl className="kv" aria-label="Keeper state">
        <dt>Keeper</dt><dd>{keeper.running}</dd>
        <dt>Recovery</dt><dd>{keeper.enabled}</dd>
        <dt>Last check</dt><dd>{keeper.utc === "unknown" ? <span className="unknown">unknown</span> : keeper.utc}</dd>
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
    </Panel>
  );
}
