// Connections (W5B, D59/D62): this computer's identity, the last discovered host profile (harnesses, local
// runtimes, tools, hardware) and a read-only view of the host resource policy.
//
// Everything from the host profile is untrusted display text: paths, versions, endpoints, error strings,
// hardware names and notes are React text only, never HTML. The view never starts a runtime or a harness.
import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, RefreshCw, TriangleAlert } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { HostInfo, HostProfile, HostTool, PendingDevice, RemoteConfirmResult } from "../api/types";
import { hardwareSummary, harnessRows, runtimeRows, shortHostId, staleness, toolRows } from "../connections/model";
import {
  NOT_REPORTED,
  OWNER_LOGIN_PATH,
  summarizeHarness,
  type HarnessLevel,
  type HarnessView,
} from "../connections/harnessStatus";
import { Mono } from "../design/primitives";
import "./ConnectionsView.css";

const NOT_DISCOVERED = "This computer has not been discovered yet";
const SHIM_NOTE = "script shim — reported only, never launched automatically";
const RUNTIME_NOTE =
  "NEXUS never starts local runtimes. A local worker waits until its runtime serves the model; there is no cloud fallback.";
const RESOURCE_NOTE = "These values are read-only here: edited on the host, not here.";
const PENDING_TITLE = "Mobile devices awaiting confirmation";
const PENDING_GUIDANCE = "Confirm only if the phone shows the same code";
const PENDING_MISMATCH = "The code does not match this device";
const PENDING_POLL_MS = 10_000;

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

/** Missing data is shown as "unknown", never guessed. */
function shown(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === "" ? "unknown" : String(value);
}

// ---------------------------------------------------------------------------------------------------------------
// Coding harnesses (R3D): a fixed, documented picture of every harness NEXUS knows about, built from discovery.
//
// The table is deliberately static: discovery.json only probes `claude`, `kilo`, `codex`, `gemini` and `opencode`,
// and there are no `antigravity` or `pi` entries (adding one would be a Python/config change, outside this view).
// Research notes are plain monospace text; none of these paths is ever opened or turned into a link.
// ---------------------------------------------------------------------------------------------------------------
const ACP_NOTE = "ACP: client implemented (R1D), integration pending";

const HARNESS_STATUS = {
  integrated: "Integrated",
  notFound: "Not found on this computer",
  ownerAction: "Not installed — owner action required",
  foundNoAdapter: "Found, no adapter yet",
  noAdapterFound: "Found — no adapter",
  noAdapterNotFound: "Not found — no adapter",
  researchOnly: "Research only (D71)",
  unknown: "unknown",
} as const;

type HarnessTone = "emerald" | "slate" | "amber" | "violet";

interface KnownHarness {
  key: string;
  name: string;
  /** Key in `HostProfile.tools` (config/discovery.json); null when discovery does not look for this harness. */
  discoveryKey: string | null;
  /** Adapter id from config/adapters/ when NEXUS can drive the harness; null otherwise. */
  harness: string | null;
  /** Research note path shown as text, never a link. */
  researchPath: string | null;
}

const KNOWN_HARNESSES: readonly KnownHarness[] = [
  { key: "kilo", name: "Kilo", discoveryKey: "kilo", harness: "kilo", researchPath: null },
  { key: "claude", name: "Claude Code", discoveryKey: "claude", harness: "claude-code", researchPath: null },
  { key: "codex", name: "Codex", discoveryKey: "codex", harness: null, researchPath: "docs/research/codex.md" },
  { key: "antigravity", name: "Antigravity", discoveryKey: null, harness: null,
    researchPath: "docs/research/antigravity.md" },
  { key: "pi", name: "Pi", discoveryKey: null, harness: null,
    researchPath: "docs/research/lightweight-harnesses.md" },
  { key: "gemini", name: "Gemini", discoveryKey: "gemini", harness: null, researchPath: null },
  { key: "opencode", name: "OpenCode", discoveryKey: "opencode", harness: null, researchPath: null },
];

export interface HarnessAvailabilityRow {
  key: string;
  name: string;
  /** Adapter id used by `execution.roles[role].harness`; null when there is no adapter. */
  harness: string | null;
  /** Kilo and Claude Code can be a role's harness; the others are listed only to explain why not. */
  selectable: boolean;
  /** True when discovery reported at least one candidate (a shim included); null when discovery has not run. */
  found: boolean | null;
  version: string | null;
  /** One phrase shared by Connections and Team Builder; never guessed. */
  status: string;
  tone: HarnessTone;
  /** Extra fact shown in Connections (the Kilo ACP note). */
  note: string | null;
  /** Research note path, rendered as monospace text (never a link). */
  researchPath: string | null;
}

/** The version of the selected candidate, else the first found candidate that reported one. */
function candidateVersion(tool: HostTool | undefined): string | null {
  if (!tool) return null;
  const selected = tool.selected ? tool.found.find((c) => c.path === tool.selected) : undefined;
  const withVersion = tool.found.find((c) => typeof c.version === "string" && c.version !== "");
  return (selected ?? withVersion)?.version ?? null;
}

/**
 * The single pure status function shared with Team Builder. `found` is what discovery reported (`found[]`,
 * including a script shim); whether NEXUS could auto-launch the selected executable is the raw Harnesses
 * table's job. A null or missing profile yields the same static rows with "unknown" status and no version.
 */
export function harnessAvailability(host: HostInfo | null): HarnessAvailabilityRow[] {
  const profile = host?.profile ?? null;
  return KNOWN_HARNESSES.map((known) => {
    const raw = known.discoveryKey && profile ? profile.tools?.[known.discoveryKey] : undefined;
    const tool = raw?.role === "harness" ? raw : undefined;
    const selectable = known.harness !== null;
    const base = {
      key: known.key,
      name: known.name,
      harness: known.harness,
      selectable,
      version: null as string | null,
      note: known.key === "kilo" ? ACP_NOTE : null,
      researchPath: known.researchPath,
    };

    if (!profile) {
      return { ...base, found: null, status: HARNESS_STATUS.unknown, tone: "slate" as const };
    }

    const found = tool != null && (tool.found.length > 0 || tool.selected != null);
    const version = candidateVersion(tool);

    if (selectable) {
      return {
        ...base,
        found,
        version,
        status: found ? HARNESS_STATUS.integrated : HARNESS_STATUS.notFound,
        tone: found ? "emerald" as const : "slate" as const,
      };
    }
    if (known.key === "codex") {
      return {
        ...base,
        found,
        version,
        status: found ? HARNESS_STATUS.foundNoAdapter : HARNESS_STATUS.ownerAction,
        tone: "amber" as const,
      };
    }
    if (known.key === "antigravity") {
      return { ...base, found: null, status: HARNESS_STATUS.ownerAction, tone: "amber" as const };
    }
    if (known.key === "pi") {
      return { ...base, found: null, status: HARNESS_STATUS.researchOnly, tone: "violet" as const };
    }
    // gemini and opencode: discovery entries with no adapter manifest.
    return {
      ...base,
      found,
      version,
      status: found ? HARNESS_STATUS.noAdapterFound : HARNESS_STATUS.noAdapterNotFound,
      tone: "slate" as const,
    };
  });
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

function RediscoverButton({ busy, onClick, secondary = false }: {
  busy: boolean; onClick: () => void; secondary?: boolean;
}) {
  return (
    <button type="button" className={`btn${secondary ? "" : " primary"} cv-rediscover`} onClick={onClick}
            disabled={busy} aria-busy={busy}>
      {busy ? <Loader2 size={13} className="cv-spin" aria-hidden /> : <RefreshCw size={13} aria-hidden />}
      {busy ? "Discovering…" : "Rediscover"}
    </button>
  );
}

/** Missing names are labelled, never guessed. Everything here is untrusted display text. */
function deviceName(device: PendingDevice): string {
  const name = device.name?.trim();
  return name ? name : "Unnamed device";
}

type PendingProblem = Extract<RemoteConfirmResult, { detail: string }>;
type PendingOutcome = { kind: "confirmed"; name: string } | { kind: "problem"; result: PendingProblem };

/** G6h/D84: pending mobile devices, each with the device-bound code its phone shows. Confirming is a two-step
 *  action (the owner compares the codes first); the list refreshes after every attempt and every 10 s while the
 *  view is open. The success line is a sibling of the card so it can stay visible after the device leaves the
 *  list and the card hides. A failed poll keeps the last list and shows nothing alarming. */
function PendingDevicesCard({ bridge }: { bridge: Bridge }) {
  const [devices, setDevices] = useState<PendingDevice[]>([]);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [running, setRunning] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<PendingOutcome | null>(null);
  const inFlight = useRef(false);
  const refreshAgain = useRef(false);

  const refresh = useCallback(async () => {
    if (inFlight.current) {
      // A poll is running: have it fetch once more so an action's refresh is never lost.
      refreshAgain.current = true;
      return;
    }
    inFlight.current = true;
    try {
      do {
        refreshAgain.current = false;
        setDevices(await bridge.remotePending());
      } while (refreshAgain.current);
    } catch {
      // A failed refresh keeps the last list; a transient API outage is not alarm-worthy here.
    } finally {
      refreshAgain.current = false;
      inFlight.current = false;
    }
  }, [bridge]);

  useEffect(() => {
    void refresh();
    const id = setInterval(() => { void refresh(); }, PENDING_POLL_MS);
    return () => clearInterval(id);
  }, [refresh]);

  const confirm = useCallback(async (device: PendingDevice) => {
    if (running !== null) return;
    setRunning(device.device_id);
    setOutcome(null);
    let result: RemoteConfirmResult;
    try {
      result = await bridge.remoteConfirm(device.device_id, device.confirmation_code);
    } catch (e) {
      // The bridge contract says it never rejects; a broken implementation still fails visibly, not silently.
      result = { outcome: "failed", detail: errText(e) };
    }
    setOutcome(result.outcome === "confirmed"
      ? { kind: "confirmed", name: deviceName(device) }
      : { kind: "problem", result });
    setConfirming(null);
    setRunning(null);
    await refresh();
  }, [bridge, refresh, running]);

  const card = devices.length > 0 ? (
    <section className="card cv-card" aria-label={PENDING_TITLE}>
      <div className="card-head">
        <div>
          <h2 className="card-title">{PENDING_TITLE}</h2>
          <div className="card-sub">A phone appears here after it redeems a pairing link. Confirming lets that phone act
            on its projects.</div>
        </div>
        <span className="count-chip tone-slate">{devices.length} waiting</span>
      </div>
      <p className="cv-pending-guidance">{PENDING_GUIDANCE}</p>
      <ul className="cv-pending-list">
        {devices.map((device) => {
          const name = deviceName(device);
          const busy = running === device.device_id;
          const open = confirming === device.device_id;
          return (
            <li key={device.device_id} className="cv-pending" data-device-id={device.device_id}>
              <div className="cv-pending-main">
                <div className="cv-pending-name">{name}</div>
                <div className="cv-pending-meta">
                  {device.redeemed_utc && (
                    <span>Redeemed <time dateTime={device.redeemed_utc}>{device.redeemed_utc}</time></span>
                  )}
                  {device.projects && device.projects.length > 0 && (
                    <span>Projects: {device.projects.join(", ")}</span>
                  )}
                </div>
                <div className="cv-pending-id"><Mono title={device.device_id}>{device.device_id}</Mono></div>
              </div>
              <div className="cv-pending-code-block">
                <span className="cv-pending-code">{device.confirmation_code}</span>
                <span className="cv-pending-code-label">code on the phone</span>
              </div>
              {open ? (
                <div className="cv-pending-confirm">
                  <p className="cv-pending-question">Confirm {name} with code {device.confirmation_code}?</p>
                  <div className="cv-pending-actions">
                    <button type="button" className="btn primary" disabled={busy}
                            onClick={() => void confirm(device)}>Yes, confirm</button>
                    <button type="button" className="btn" disabled={busy}
                            onClick={() => setConfirming(null)}>Cancel</button>
                  </div>
                </div>
              ) : (
                <div className="cv-pending-action">
                  <button type="button" className="btn" disabled={running !== null}
                          onClick={() => { setConfirming(device.device_id); setOutcome(null); }}>Confirm…</button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {outcome?.kind === "problem" && (
        <div role="alert" className="cv-pending-problem">
          {outcome.result.outcome === "mismatch"
            ? <span>{PENDING_MISMATCH}</span>
            : (
              <>
                <span>Could not confirm: {outcome.result.detail}</span>
                <p>You can also confirm on this computer with <code>dcc remote confirm</code>.</p>
              </>
            )}
        </div>
      )}
    </section>
  ) : null;

  return (
    <>
      {card}
      {outcome?.kind === "confirmed" && (
        <p role="status" className="cv-pending-confirmed">{outcome.name} is confirmed</p>
      )}
    </>
  );
}

/** The computer's own name, or nothing: the card title already says "This computer". */
function computerName(profile: HostProfile, host: HostInfo): string | null {
  const name = (profile.name ?? host.identity?.name ?? "").trim();
  if (name === "" || name.toLowerCase() === "unknown" || name.toLowerCase() === "this computer") return null;
  return name;
}

function ComputerCard({ host, busy, onRediscover }: {
  host: HostInfo; busy: boolean; onRediscover: () => void;
}) {
  const profile = host.profile;
  if (!profile) return null;
  const hw = hardwareSummary(profile);
  if (!hw) return null;

  const name = computerName(profile, host);
  const resources = host.identity?.resources;

  return (
    <section className="card cv-card" aria-labelledby="cv-computer-title">
      <div className="card-head">
        <div>
          <h2 className="card-title" id="cv-computer-title">This computer</h2>
          {name && <div className="card-sub">{name}</div>}
        </div>
        <div className="cv-computer-actions">
          <Staleness host={host} />
          <RediscoverButton busy={busy} onClick={onRediscover} />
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
          <dd className="cv-os">{shown(hw.os)}</dd>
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

/** R3D: the coding-harness picture. Kept separate from the raw discovery table so the owner sees availability,
 *  not adapter internals; the static rows are still listed before discovery has ever run. */
function CodingHarnessesCard({ host }: { host: HostInfo | null }) {
  const rows = harnessAvailability(host);
  const integrated = rows.filter((row) => row.status === HARNESS_STATUS.integrated).length;
  return (
    <section className="card cv-card" aria-label="Coding harnesses">
      <div className="card-head">
        <div>
          <h2 className="card-title">Coding harnesses</h2>
          <div className="card-sub">The agent CLIs NEXUS has an adapter for, and the ones that still need owner action
            or a research decision. Research notes are plain text and are never opened from here.</div>
        </div>
        <span className="count-chip tone-slate">{integrated} integrated</span>
      </div>
      {!host?.profile && (
        <p className="cv-note cv-harness-discovery">
          Discovery has not run. Run <code>dcc host discover</code> to list what is installed on this computer.
        </p>
      )}
      <div className="cv-table-wrap">
        <table className="cv-table cv-harness-table">
          <thead>
            <tr>
              <th scope="col">Harness</th>
              <th scope="col">Status</th>
              <th scope="col">Version</th>
              <th scope="col">Notes</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key} data-harness={row.key}>
                <th scope="row" className="cv-row-name">{row.name}</th>
                <td>
                  <span className={`state-chip tone-${row.tone}`}>{row.status}</span>
                </td>
                <td>
                  {row.version !== null && row.version !== ""
                    ? row.version
                    : <span className="unknown">unknown</span>}
                </td>
                <td className="cv-harness-notes">
                  {row.note && (
                    <div className="cv-harness-note">
                      <span>{row.note}</span>
                      <code>kilo acp</code>
                    </div>
                  )}
                  {row.researchPath && (
                    <div className="cv-harness-research">
                      Research note: <code title={row.researchPath}>{row.researchPath}</code>
                    </div>
                  )}
                  {!row.note && !row.researchPath && <span className="muted">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** R8E: the measured state of Antigravity and Codex, from the existing host profile. Untrusted text only. */
function harnessStateTone(state: string): string {
  if (state === "signed_in") return "emerald";
  if (state === "not_signed_in") return "amber";
  if (state === "refused") return "rose";
  return "slate";
}

/** R11D/D97: each level state has its own Signal 2 tone; the seven levels are never merged into one label. */
function levelTone(state: HarnessLevel["state"]): "emerald" | "slate" | "amber" | "violet" {
  if (state === "yes") return "emerald";
  if (state === "no") return "slate";
  if (state === "unverified") return "amber";
  return "violet"; // blocked
}

function ReportedOrMissing({ value, className }: { value: string; className?: string }) {
  if (value === NOT_REPORTED) return <span className="unknown">{NOT_REPORTED}</span>;
  return <span className={className}>{value}</span>;
}

function HarnessDetailBlock({ view }: { view: HarnessView }) {
  const titleId = `cv-detail-${view.key}`;
  return (
    <section className="cv-detail" aria-labelledby={titleId} data-harness-detail={view.key}>
      <div className="cv-detail-head">
        <div className="cv-detail-title">
          <h3 id={titleId} className="cv-detail-name">{view.name}</h3>
          <div className="cv-detail-id">
            <span className="cv-detail-label">Harness id</span>
            <Mono>{view.harnessId}</Mono>
          </div>
        </div>
      </div>
      <dl className="cv-facts cv-detail-facts">
        <div>
          <dt>Auth state</dt>
          <dd>
            <span className={`state-chip tone-${harnessStateTone(view.state)}`}>{view.state}</span>
          </dd>
        </div>
        <div>
          <dt>Installation</dt>
          <dd>{view.installed ? "found" : "not found"}</dd>
        </div>
        <div>
          <dt>Version</dt>
          <dd><ReportedOrMissing value={view.version} /></dd>
        </div>
        <div className="cv-fact-wide">
          <dt>Selected path</dt>
          <dd>
            {view.selectedPath !== null
              ? <Mono title={view.selectedPath}>{view.selectedPath}</Mono>
              : <span className="unknown">{NOT_REPORTED}</span>}
          </dd>
        </div>
        <div>
          <dt>Auth route</dt>
          <dd><ReportedOrMissing value={view.authRoute} /></dd>
        </div>
        <div>
          <dt>Billing authorized</dt>
          <dd><ReportedOrMissing value={view.billingAuthorized} /></dd>
        </div>
        <div className="cv-fact-wide">
          <dt>Billing enforced</dt>
          <dd>
            {!view.billingEnforcedReported
              ? <span className="unknown">{NOT_REPORTED}</span>
              : view.billingEnforced.length === 0
                ? <span className="muted">none reported</span>
                : (
                  <ul className="cv-detail-enforced">
                    {view.billingEnforced.map((rule) => <li key={rule}><Mono>{rule}</Mono></li>)}
                  </ul>
                )}
          </dd>
        </div>
        <div>
          <dt>Qualification</dt>
          <dd>
            <span className={`state-chip tone-${view.qualified ? "emerald" : "amber"}`}>
              {view.qualificationText}
            </span>
          </dd>
        </div>
        <div>
          <dt>Reasoning profiles</dt>
          <dd>
            {view.reasoningProfiles === null
              ? <span className="unknown">{view.reasoningText}</span>
              : view.reasoningProfiles.length === 0
                ? <span className="muted">{view.reasoningText || "none reported"}</span>
                : (
                  <span className="cv-detail-profiles">
                    {view.reasoningProfiles.map((profile) => <span className="state-chip tone-slate" key={profile}>{profile}</span>)}
                  </span>
                )}
          </dd>
        </div>
        <div className="cv-fact-wide">
          <dt>Security profile</dt>
          <dd className="cv-detail-security"><ReportedOrMissing value={view.securityProfile} /></dd>
        </div>
      </dl>
      <div className="cv-detail-block cv-detail-levels">
        <h4 className="cv-subhead">Status levels</h4>
        <div className="cv-table-wrap">
          <table className="cv-table cv-harness-table">
            <thead>
              <tr>
                <th scope="col">Level</th>
                <th scope="col">State</th>
                <th scope="col">Detail</th>
              </tr>
            </thead>
            <tbody>
              {view.levels !== null && view.levels.length > 0 ? view.levels.map((level) => (
                <tr key={level.key} data-level={level.key}>
                  <th scope="row" className="cv-row-name">{level.label}</th>
                  <td>
                    <span className={`state-chip tone-${levelTone(level.state)}`}>{level.state}</span>
                  </td>
                  <td className="cv-level-detail">{level.detail}</td>
                </tr>
              )) : (
                // R21A: a harness whose discovery reported no levels is stated, never silently omitted: the card must
                // always say what it knows about its status levels.
                <tr data-level="unknown">
                  <th scope="row" className="cv-row-name">Levels</th>
                  <td><span className="state-chip tone-slate">unknown</span></td>
                  <td className="cv-level-detail">
                    not probed: the last discovery reported no status levels for this harness
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      <div className="cv-detail-block">
        <h4 className="cv-subhead">Quota</h4>
        {view.quota === null ? (
          <p className="cv-detail-missing"><span className="unknown">{view.quotaText}</span></p>
        ) : view.quota.length === 0 ? (
          <p className="cv-detail-missing"><span className="muted">{view.quotaText || "none reported"}</span></p>
        ) : (
          <div className="cv-table-wrap">
            <table className="cv-table cv-quota-table">
              <thead>
                <tr>
                  <th scope="col">Pool</th>
                  <th scope="col">Limit</th>
                  <th scope="col">Remaining</th>
                  <th scope="col">Resets (local)</th>
                  <th scope="col">Resets (UTC)</th>
                </tr>
              </thead>
              <tbody>
                {view.quota.map((pool, index) => (
                  <tr key={`${pool.pool}\u0000${index}`}>
                    <th scope="row" className="cv-row-name">{pool.pool}</th>
                    <td><ReportedOrMissing value={pool.limit} /></td>
                    <td className="num"><ReportedOrMissing value={pool.remainingText} /></td>
                    <td>
                      {pool.resetLocal === NOT_REPORTED
                        ? <span className="unknown">{NOT_REPORTED}</span>
                        : `${pool.resetLocal} local`}
                    </td>
                    <td>
                      {pool.resetUtcText === NOT_REPORTED
                        ? <span className="unknown">{NOT_REPORTED}</span>
                        : `${pool.resetUtcText} UTC`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <div className="cv-detail-block">
        <h4 className="cv-subhead">Models</h4>
        {view.models === null ? (
          <p className="cv-detail-missing"><span className="unknown">{view.modelsText}</span></p>
        ) : view.models.length === 0 ? (
          <p className="cv-detail-missing"><span className="muted">{view.modelsText || "none reported"}</span></p>
        ) : (
          <ul className="cv-detail-models">
            {view.models.map((model) => (
              <li key={model.id}>
                <Mono title={model.id}>{model.id}</Mono>
                <span className="cv-detail-model-label"><ReportedOrMissing value={model.label} /></span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {view.ownerActions.length > 0 && (
        <div className="cv-detail-actions">
          <h4 className="cv-subhead">Owner actions</h4>
          <ul>
            {view.ownerActions.map((action) => <li key={action}>{action}</li>)}
          </ul>
        </div>
      )}
    </section>
  );
}

function HarnessDetailCard({ profile, busy, onRediscover }: {
  profile: HostProfile; busy: boolean; onRediscover: () => void;
}) {
  const views = (["antigravity", "codex"] as const)
    .map((key) => summarizeHarness(key, profile.tools?.[key]));
  return (
    <section className="card cv-card" aria-label="Harness detail">
      <div className="card-head">
        <div>
          <h2 className="card-title">Harness detail</h2>
          <div className="card-sub">Measured auth, quota, models and qualification for Antigravity and Codex, from the
            last discovery. NEXUS never installs, signs in or runs inference from this screen.</div>
        </div>
        <RediscoverButton busy={busy} onClick={onRediscover} secondary />
      </div>
      <div className="cv-detail-list">
        {views.map((view) => <HarnessDetailBlock key={view.key} view={view} />)}
      </div>
      <p className="cv-note cv-detail-login">
        Owner login steps: <code title={OWNER_LOGIN_PATH}>{OWNER_LOGIN_PATH}</code> — shown as text; nothing is opened
        or run from here.
      </p>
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
                      <ul>
                        {row.shims.map((shim) => (
                          <li key={shim}><Mono title={shim}>{shim}</Mono></li>
                        ))}
                      </ul>
                    )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="cv-note cv-shim-note">{SHIM_NOTE}</p>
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

const QUAL_TONE: Record<string, string> = { qualified: "emerald", not_qualified: "rose", untested: "slate" };
const QUAL_LABEL: Record<string, string> = { qualified: "qualified", not_qualified: "not qualified", untested: "untested" };

/** D64: every model the local runtimes have on this computer, with fit and this host's qualification. */
function LocalModelsCard({ profile }: { profile: HostProfile }) {
  const models = profile.local_models ?? [];
  return (
    <section className="card cv-card" aria-label="Local models">
      <div className="card-head">
        <div>
          <h2 className="card-title">Local models</h2>
          <div className="card-sub">Discovered from the runtimes on this computer. A worker model is recommended only once it is
            qualified here; NEXUS never loads a model on its own.</div>
        </div>
        <span className="count-chip tone-slate">{models.length} found</span>
      </div>
      {models.length === 0 ? <p className="cv-note">No local models found (or discovery has not run yet).</p> : (
        <div className="cv-table-wrap">
          <table className="cv-table">
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col">Size</th>
                <th scope="col">Memory</th>
                <th scope="col">Tools</th>
                <th scope="col">Vision</th>
                <th scope="col">Context</th>
                <th scope="col">Qualification</th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => {
                const status = m.qualification?.status ?? "untested";
                return (
                  <tr key={m.worker_model}>
                    <th scope="row" className="cv-row-name">
                      <Mono title={m.facts_source}>{m.worker_model}</Mono>
                      {m.loaded && <span className="state-chip tone-violet" style={{ marginLeft: 6 }}>loaded</span>}
                    </th>
                    <td>{[m.params, m.quantization].filter(Boolean).join(" · ") || <span className="unknown">unknown</span>}</td>
                    <td>
                      {m.memory_estimate_gb !== null ? `~${m.memory_estimate_gb} GB` : <span className="unknown">unknown</span>}
                      {m.fits_now === false && <div className="cv-service-error">does not fit in free RAM now</div>}
                    </td>
                    <td>{m.tool_use ? "yes" : "no"}</td>
                    <td>{m.vision ? "yes" : "no"}</td>
                    <td className="num">{m.max_context ? m.max_context.toLocaleString("en-US") : <span className="unknown">unknown</span>}</td>
                    <td>
                      <span className={`state-chip tone-${QUAL_TONE[status] ?? "slate"}`}
                            title={m.qualification?.evidence ?? ""}>{QUAL_LABEL[status] ?? status}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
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
        <PendingDevicesCard bridge={bridge} />
        <p className="cv-loading" role="status">
          <Loader2 size={14} className="cv-spin" aria-hidden /> Loading this computer…
        </p>
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="page-body cv-connections">
        <PendingDevicesCard bridge={bridge} />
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
        <PendingDevicesCard bridge={bridge} />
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
        <PendingDevicesCard bridge={bridge} />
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
        <CodingHarnessesCard host={host} />
      </div>
    );
  }

  return (
    <div className="page-body cv-connections">
      {rediscoverError && <p role="alert" className="cv-error">{rediscoverError}</p>}
      <PendingDevicesCard bridge={bridge} />
      <ComputerCard host={host} busy={busy} onRediscover={() => void rediscover()} />
      <CodingHarnessesCard host={host} />
      <HarnessDetailCard profile={profile} busy={busy} onRediscover={() => void rediscover()} />
      <HarnessesCard profile={profile} />
      <RuntimesCard profile={profile} />
      <LocalModelsCard profile={profile} />
      <ToolsCard profile={profile} />
      {profile.notes.length > 0 && <NotesCard notes={profile.notes} />}
    </div>
  );
}
