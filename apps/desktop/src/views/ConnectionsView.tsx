// Connections (W5B, D59/D62): this computer's identity, the last discovered host profile (harnesses, local
// runtimes, tools, hardware) and a read-only view of the host resource policy.
//
// Everything from the host profile is untrusted display text: paths, versions, endpoints, error strings,
// hardware names and notes are React text only, never HTML. The view never starts a runtime or a harness.
import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, RefreshCw, TriangleAlert } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { HostInfo, HostProfile } from "../api/types";
import { hardwareSummary, harnessRows, runtimeRows, shortHostId, staleness, toolRows } from "../connections/model";
import { Mono } from "../design/primitives";
import "./ConnectionsView.css";

const NOT_DISCOVERED = "This computer has not been discovered yet";
const SHIM_NOTE = "script shim — reported only, never launched automatically";
const RUNTIME_NOTE =
  "NEXUS never starts local runtimes. A local worker waits until its runtime serves the model; there is no cloud fallback.";
const RESOURCE_NOTE = "These values are read-only here: edited on the host, not here.";

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

/** Missing data is shown as "unknown", never guessed. */
function shown(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === "" ? "unknown" : String(value);
}

function Staleness({ host }: { host: HostInfo }) {
  const profile = host.profile;
  if (!profile) return null;
  const age = staleness(profile.discovered_utc, new Date());
  return (
    <div className="cv-staleness" data-testid="cv-staleness" data-stale={age.stale}>
      <span className={`state-chip tone-${age.stale ? "amber" : "slate"}`}>
        {age.stale && <TriangleAlert size={12} aria-hidden />}
        {age.text}
      </span>
      {age.stale && <span className="cv-stale-label">stale</span>}
      {host.stale_hint && <span className="cv-stale-hint">{host.stale_hint}</span>}
    </div>
  );
}

function RediscoverButton({ busy, onClick }: { busy: boolean; onClick: () => void }) {
  return (
    <button type="button" className="btn primary cv-rediscover" onClick={onClick} disabled={busy} aria-busy={busy}>
      {busy ? <Loader2 size={13} className="cv-spin" aria-hidden /> : <RefreshCw size={13} aria-hidden />}
      {busy ? "Discovering…" : "Rediscover"}
    </button>
  );
}

function ComputerCard({ host }: { host: HostInfo }) {
  const profile = host.profile;
  if (!profile) return null;
  const hw = hardwareSummary(profile);
  if (!hw) return null;

  const name = profile.name ?? host.identity?.name ?? "unknown";
  const resources = host.identity?.resources;

  return (
    <section className="card cv-card" aria-labelledby="cv-computer-title">
      <div className="card-head">
        <div>
          <h2 className="card-title" id="cv-computer-title">This computer</h2>
          <div className="card-sub">{name}</div>
        </div>
      </div>
      <dl className="cv-facts">
        <div>
          <dt>Host id</dt>
          <dd className="cv-hostid">
            <Mono title={profile.host_id}>{shortHostId(profile.host_id)}</Mono>
            <span className="cv-hostid-full"><Mono>{profile.host_id}</Mono></span>
          </dd>
        </div>
        <div>
          <dt>Operating system</dt>
          <dd>{shown(hw.os)}</dd>
        </div>
        <div>
          <dt>Machine</dt>
          <dd>{shown(hw.machine)}</dd>
        </div>
        <div>
          <dt>CPUs</dt>
          <dd>{hw.cpus}</dd>
        </div>
        <div>
          <dt>Memory</dt>
          <dd>{hw.ram}</dd>
        </div>
        <div className="cv-fact-wide">
          <dt>GPUs</dt>
          <dd>
            {hw.gpus.length === 0
              ? <span className="unknown">none reported</span>
              : hw.gpus.map((gpu) => <div key={gpu}>{gpu}</div>)}
          </dd>
        </div>
        <div className="cv-fact-wide">
          <dt>Data root</dt>
          <dd><Mono title={profile.data_root}>{profile.data_root}</Mono></dd>
        </div>
      </dl>
      {hw.gpuNote && <p className="cv-note cv-gpu-note">{hw.gpuNote}</p>}
      {resources && (
        <div className="cv-resources">
          <h3 className="cv-subhead">Host resource policy</h3>
          <dl className="cv-facts">
            <div>
              <dt>Max parallel workers</dt>
              <dd className="num">{shown(resources.max_parallel_workers)}</dd>
            </div>
            <div>
              <dt>Local inference</dt>
              <dd>{resources.local_inference.allowed ? "allowed" : "not allowed"}</dd>
            </div>
            <div>
              <dt>Local RAM limit</dt>
              <dd>{resources.local_inference.max_ram_gb !== null ? `${resources.local_inference.max_ram_gb} GB` : "unknown"}</dd>
            </div>
            <div>
              <dt>Local VRAM limit</dt>
              <dd>{resources.local_inference.max_vram_gb !== null ? `${resources.local_inference.max_vram_gb} GB` : "unknown"}</dd>
            </div>
          </dl>
          <p className="cv-note">{RESOURCE_NOTE}</p>
        </div>
      )}
    </section>
  );
}

function HarnessesCard({ profile }: { profile: HostProfile }) {
  const rows = harnessRows(profile);
  const found = rows.filter((r) => r.found).length;
  return (
    <section className="card cv-card" aria-label="Harnesses">
      <div className="card-head">
        <div>
          <h2 className="card-title">Harnesses</h2>
          <div className="card-sub">Agent CLIs found on this computer; a shim is reported, never launched.</div>
        </div>
        <span className="count-chip tone-slate">{found} found</span>
      </div>
      <div className="cv-table-wrap">
        <table className="cv-table">
          <thead>
            <tr>
              <th scope="col">Harness</th>
              <th scope="col">Status</th>
              <th scope="col">Path</th>
              <th scope="col">Version</th>
              <th scope="col">Adapter</th>
              <th scope="col">Shims</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key}>
                <th scope="row" className="cv-row-name">{row.name}</th>
                <td>
                  <span className={`state-chip tone-${row.found ? "emerald" : "slate"}`}>
                    {row.found ? "found" : "not found"}
                  </span>
                </td>
                <td className="cv-path">
                  {row.selected
                    ? <Mono title={row.selected}>{row.selected}</Mono>
                    : <span className="unknown">unknown</span>}
                </td>
                <td>{row.version !== null ? row.version : <span className="unknown">unknown</span>}</td>
                <td>
                  <span className={`state-chip tone-${row.adapter ? "emerald" : "slate"}`}>{row.adapterText}</span>
                </td>
                <td className="cv-shims">
                  {row.shims.length === 0
                    ? <span className="muted">none</span>
                    : (
                      <>
                        <ul>
                          {row.shims.map((shim) => (
                            <li key={shim}><Mono title={shim}>{shim}</Mono></li>
                          ))}
                        </ul>
                        <div className="cv-shim-note">{SHIM_NOTE}</div>
                      </>
                    )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function RuntimesCard({ profile }: { profile: HostProfile }) {
  const rows = runtimeRows(profile);
  const installed = rows.filter((r) => r.installed).length;
  return (
    <section className="card cv-card" aria-label="Local runtimes">
      <div className="card-head">
        <div>
          <h2 className="card-title">Local runtimes</h2>
          <div className="card-sub">Ollama and LM Studio on loopback; NEXUS only reads their status.</div>
        </div>
        <span className="count-chip tone-slate">{installed} installed</span>
      </div>
      <div className="cv-table-wrap">
        <table className="cv-table">
          <thead>
            <tr>
              <th scope="col">Runtime</th>
              <th scope="col">Installed</th>
              <th scope="col">Endpoint</th>
              <th scope="col">Service</th>
              <th scope="col">Version</th>
              <th scope="col">Models</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const tone = row.reachable === true ? "emerald" : row.reachable === false ? "rose" : "slate";
              const label = row.reachable === true ? "reachable" : row.reachable === false ? "unreachable" : "not probed";
              return (
                <tr key={row.key}>
                  <th scope="row" className="cv-row-name">{row.name}</th>
                  <td>
                    <span className={`state-chip tone-${row.installed ? "emerald" : "slate"}`}>
                      {row.installed ? "installed" : "not installed"}
                    </span>
                  </td>
                  <td className="cv-path">
                    {row.endpoint
                      ? <Mono title={row.endpoint}>{row.endpoint}</Mono>
                      : <span className="unknown">unknown</span>}
                  </td>
                  <td>
                    <span className={`state-chip tone-${tone}`}>{label}</span>
                    {row.reachable === false && row.error && <div className="cv-service-error">{row.error}</div>}
                  </td>
                  <td>{row.version !== null ? row.version : <span className="unknown">unknown</span>}</td>
                  <td className="num">
                    {row.modelsListed !== null
                      ? `${row.modelsListed} ${row.modelsListed === 1 ? "model" : "models"}`
                      : <span className="unknown">unknown</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="cv-note cv-runtime-note">{RUNTIME_NOTE}</p>
    </section>
  );
}

function ToolsCard({ profile }: { profile: HostProfile }) {
  const rows = toolRows(profile);
  return (
    <section className="card cv-card" aria-label="Tools">
      <div className="card-head">
        <div>
          <h2 className="card-title">Tools</h2>
          <div className="card-sub">Command-line tools NEXUS uses on this computer.</div>
        </div>
      </div>
      <div className="cv-table-wrap">
        <table className="cv-table">
          <thead>
            <tr>
              <th scope="col">Tool</th>
              <th scope="col">Status</th>
              <th scope="col">Path</th>
              <th scope="col">Version</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr><td colSpan={4} className="cv-empty-cell">No tools reported.</td></tr>
            ) : rows.map((row) => (
              <tr key={row.key}>
                <th scope="row" className="cv-row-name">{row.name}</th>
                <td>
                  <span className={`state-chip tone-${row.found ? "emerald" : "slate"}`}>
                    {row.found ? "found" : "not found"}
                  </span>
                </td>
                <td className="cv-path">
                  {row.selected
                    ? <Mono title={row.selected}>{row.selected}</Mono>
                    : <span className="unknown">unknown</span>}
                </td>
                <td>{row.version !== null ? row.version : <span className="unknown">unknown</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function NotesCard({ notes }: { notes: string[] }) {
  return (
    <section className="card cv-card" aria-label="Discovery notes">
      <div className="card-head">
        <div>
          <h2 className="card-title">Notes</h2>
          <div className="card-sub">Recorded by the last discovery, as plain text.</div>
        </div>
      </div>
      <ul className="cv-notes">
        {notes.map((note, i) => <li key={i}>{note}</li>)}
      </ul>
    </section>
  );
}

export function ConnectionsView({ bridge }: { bridge: Bridge }) {
  const [host, setHost] = useState<HostInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [rediscoverError, setRediscoverError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const burst = useRef(false);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      setHost(await bridge.host());
    } catch (e) {
      setLoadError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [bridge]);

  useEffect(() => {
    void load();
  }, [load]);

  const rediscover = useCallback(async () => {
    if (burst.current) return;
    burst.current = true;
    setBusy(true);
    setRediscoverError(null);
    try {
      await bridge.control("host_discover");
      setHost(await bridge.host());
    } catch (e) {
      // A rejected discovery keeps the previous profile on screen; only the error changes.
      setRediscoverError(errText(e));
    } finally {
      burst.current = false;
      setBusy(false);
    }
  }, [bridge]);

  if (loading) {
    return (
      <div className="page-body cv-connections">
        <p className="cv-loading" role="status">
          <Loader2 size={14} className="cv-spin" aria-hidden /> Loading this computer…
        </p>
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="page-body cv-connections">
        <section className="card cv-state-card">
          <p role="alert" className="cv-error">{loadError}</p>
          <button type="button" className="btn" onClick={() => void load()}>Retry</button>
        </section>
      </div>
    );
  }

  if (!host) {
    return (
      <div className="page-body cv-connections">
        <section className="card cv-state-card">
          <p role="alert" className="cv-error">Host information is unavailable.</p>
          <button type="button" className="btn" onClick={() => void load()}>Retry</button>
        </section>
      </div>
    );
  }

  const profile = host.profile;

  if (!profile) {
    return (
      <div className="page-body cv-connections">
        <section className="card cv-empty">
          <RefreshCw size={26} aria-hidden className="cv-empty-icon" />
          <h2>{NOT_DISCOVERED}</h2>
          <p>
            Discovery is read-only: it lists the harnesses, local runtimes and hardware on this computer.
            NEXUS does not start or install anything.
          </p>
          <RediscoverButton busy={busy} onClick={() => void rediscover()} />
          {rediscoverError && <p role="alert" className="cv-error">{rediscoverError}</p>}
        </section>
      </div>
    );
  }

  return (
    <div className="page-body cv-connections">
      <header className="cv-topbar">
        <div className="cv-topbar-main">
          <span className="cv-topbar-title">Last discovery</span>
          <Staleness host={host} />
        </div>
        <RediscoverButton busy={busy} onClick={() => void rediscover()} />
      </header>
      {rediscoverError && <p role="alert" className="cv-error">{rediscoverError}</p>}
      <ComputerCard host={host} />
      <HarnessesCard profile={profile} />
      <RuntimesCard profile={profile} />
      <ToolsCard profile={profile} />
      {profile.notes.length > 0 && <NotesCard notes={profile.notes} />}
    </div>
  );
}
