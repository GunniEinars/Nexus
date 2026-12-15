// Team Builder (W5C, D62): per-role model and reasoning effort, and the team's capacity.
//
// Every mutation is an owner command. "Accepted by NEXUS" is not "applied": after submitting we follow the
// command record and show the server's own outcome (or its refusal) verbatim. Missing values stay "unknown";
// local_max_workers comes from the snapshot's configured values (D62); when absent it is never invented.
//
// Model ids, harness names and server error strings are untrusted display text: React text only, never HTML.
import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, RotateCcw } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, CommandRecord, ExecutionInfo, HostInfo, LocalModel, Snapshot } from "../api/types";
import { isLocalWorkerModel, validateModelId, type Role } from "../connections/model";
import { summarizeHarness, type HarnessView } from "../connections/harnessStatus";
import { harnessAvailability, type HarnessAvailabilityRow } from "./ConnectionsView";
import "./TeamBuilder.css";

const UNKNOWN = "unknown";
const MODEL_DEFAULT = "";
const DEFAULTS_NOTE =
  "Owner-approved defaults: principal Opus · native Medium effort; worker DeepSeek Flash · native High effort.";
const LOCAL_HINT = "Dispatch waits until the local runtime serves this model; there is no cloud fallback.";
const ACCEPTED_PRINCIPAL = "Accepted by NEXUS — applies from the next activation";
const ACCEPTED_DISPATCH = "Accepted by NEXUS — applies to newly dispatched tasks";
const SAVED_PRINCIPAL = "Saved — applies from the next activation";
const SAVED_DISPATCH = "Saved — applies to newly started work";
const OUTCOME_PENDING = "Outcome not reported yet — check the command log";
const ANTIGRAVITY_MODEL_UNAVAILABLE = "Not available for this harness yet.";
const LOCAL_MAX_HOST_HINT = "The computer's own limit for local models can be lower and wins.";
const SWITCHING_UNAVAILABLE = "Switching the harness is not available yet.";
const POLL_MS = 2000;
const FOLLOW_MS = 30000;
const CLOCK_SLACK_MS = 5000;
const BURST_MS = 500;

const ROLES: Role[] = ["principal", "worker"];
const ROLE_LABEL: Record<Role, string> = { principal: "Principal", worker: "Worker" };

// ---------------------------------------------------------------------------------------------------------------
// Harness/model gating (R8F, AUTH8 §5).
//
// A harness/model combination is offered only when it is both compatible and authorized. Kilo is offered with the
// project's configured DeepSeek route (the only worker route this screen can read; there is no separate route
// authorization field in the existing API responses). Claude Code is the existing qualified integration.
// Antigravity is offered only when harnessStatus.ts reports a personal Google OAuth session and at least one
// listed model. Codex stays disabled with "adapter not yet qualified" until the profile reports `qualified: true`.
// The harness radios stay read-only: no harness-change command exists, so nothing in this section submits one.
// ---------------------------------------------------------------------------------------------------------------
const ANTIGRAVITY = "antigravity";
const CODEX = "codex";
const KILO = "kilo";
const CLAUDE = "claude";
const CLAUDE_HARNESS = "claude-code";
const PERSONAL_GOOGLE_OAUTH = "personal_google_oauth";
const DEEPSEEK_ROUTE_PREFIX = "deepseek/";
const CODEX_UNQUALIFIED = "adapter not yet qualified";
const KILO_NO_ROUTE = "route refused";
const ANTIGRAVITY_NOT_FOUND = "not found";
const ANTIGRAVITY_NOT_SIGNED_IN = "not signed in";
const ANTIGRAVITY_ROUTE_REFUSED = "route refused";
const ANTIGRAVITY_MODEL_NOT_LISTED = "model not listed";
const ANTIGRAVITY_MODEL_ERROR = "model not listed for Antigravity on this computer";

interface HarnessChoice {
  key: string;
  name: string;
  /** Adapter id used by `execution.roles[role].harness`; null when NEXUS has no adapter for it. */
  harness: string | null;
  offered: boolean;
  status: string;
  tone: string;
  researchPath: string | null;
  /** A reason distinct from `status`, shown as its own line when the option is disabled. */
  reason: string | null;
  /** Model ids this harness may be used with, as reported; empty when the harness did not list any. */
  models: string[];
}

/** The configured DeepSeek worker model, or null when the project has no authorized DeepSeek route. */
function deepseekRoute(model: string | null | undefined): string | null {
  if (typeof model !== "string") return null;
  const trimmed = model.trim();
  return trimmed.startsWith(DEEPSEEK_ROUTE_PREFIX) && trimmed.length > DEEPSEEK_ROUTE_PREFIX.length
    ? trimmed
    : null;
}

/** The first condition that keeps Antigravity unavailable, or null when it is offered. */
function antigravityBlocker(view: HarnessView): string | null {
  if (!view.installed) return ANTIGRAVITY_NOT_FOUND;
  if (view.state === "refused") return ANTIGRAVITY_ROUTE_REFUSED;
  if (view.state !== "signed_in") return ANTIGRAVITY_NOT_SIGNED_IN;
  if (view.authRoute !== PERSONAL_GOOGLE_OAUTH) return ANTIGRAVITY_ROUTE_REFUSED;
  if (view.models === null || view.models.length === 0) return ANTIGRAVITY_MODEL_NOT_LISTED;
  return null;
}

function modelIds(view: HarnessView): string[] {
  return view.models?.map((model) => model.id) ?? [];
}

function baseChoice(row: HarnessAvailabilityRow): HarnessChoice {
  return {
    key: row.key,
    name: row.name,
    harness: row.harness,
    offered: false,
    status: row.status,
    tone: row.tone,
    researchPath: row.researchPath,
    reason: null,
    models: [],
  };
}

/** Build the role harness picture: enabled only for compatible and authorized harness/model combinations. */
function harnessChoices(
  host: HostInfo | null,
  workerModel: string | null,
  antigravity: HarnessView,
  codex: HarnessView,
): HarnessChoice[] {
  const rows = harnessAvailability(host);
  const antigravityEntryReported = host?.profile?.tools?.[ANTIGRAVITY] !== undefined;
  const projectRoute = deepseekRoute(workerModel);
  const antigravityReason = antigravityBlocker(antigravity);

  return rows.map((row) => {
    const base = baseChoice(row);
    if (row.key === KILO) {
      const offered = projectRoute !== null;
      return {
        ...base,
        offered,
        status: offered ? row.status : KILO_NO_ROUTE,
        tone: offered ? row.tone : "amber",
        models: offered && projectRoute !== null ? [projectRoute] : [],
      };
    }
    if (row.key === CLAUDE) {
      return { ...base, harness: CLAUDE_HARNESS, offered: true };
    }
    if (row.key === CODEX) {
      const offered = codex.qualified;
      return {
        ...base,
        offered,
        status: offered ? "qualified" : CODEX_UNQUALIFIED,
        tone: offered ? "emerald" : "amber",
        models: offered ? modelIds(codex) : [],
      };
    }
    if (row.key === ANTIGRAVITY) {
      if (!antigravityEntryReported) {
        // No measured entry: keep the discovery status and add the explicit blocker.
        return { ...base, reason: ANTIGRAVITY_NOT_FOUND };
      }
      const offered = antigravityReason === null;
      return {
        ...base,
        offered,
        status: offered ? "available" : antigravityReason,
        tone: offered ? "emerald" : "amber",
        models: offered ? modelIds(antigravity) : [],
      };
    }
    return base;
  });
}

const RESTORE_DEFAULTS: { role: Role; value: string }[] = [
  { role: "principal", value: "medium" },
  { role: "worker", value: "high" },
];

type Outcome = { kind: "applied" | "error" | "pending"; text: string };

function shown(value: string | null | undefined): string {
  return value === null || value === undefined || value === "" ? UNKNOWN : value;
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

function intField(value: string): number | null {
  const text = value.trim();
  if (!/^\d+$/.test(text)) return null;
  const n = Number(text);
  return Number.isSafeInteger(n) ? n : null;
}

function sameArgs(a: Record<string, unknown>, b: Record<string, unknown>): boolean {
  const ka = Object.keys(a);
  const kb = Object.keys(b);
  if (ka.length !== kb.length) return false;
  return ka.every((k) => Object.prototype.hasOwnProperty.call(b, k) && a[k] === b[k]);
}

function recordError(record: CommandRecord): string {
  const error = record.result?.error;
  if (typeof error === "string") return error;
  return record.result ? JSON.stringify(record.result) : `command ${record.state}`;
}

/** The newest record of the same kind and args that could belong to this submission. */
function newestMatch(records: CommandRecord[], kind: CommandKind, args: Record<string, unknown>,
                     submittedAt: number): CommandRecord | null {
  let best: CommandRecord | null = null;
  let bestMs = -Infinity;
  for (const record of records) {
    if (record.kind !== kind || !sameArgs(record.args, args)) continue;
    const parsed = Date.parse(record.issued_at_utc);
    const ms = Number.isFinite(parsed) ? parsed : NaN;
    if (Number.isFinite(ms) && ms < submittedAt - CLOCK_SLACK_MS) continue;
    const key = Number.isFinite(ms) ? ms : -Infinity;
    if (!best || key >= bestMs) {
      best = record;
      bestMs = key;
    }
  }
  return best;
}

function acceptedFor(kind: CommandKind, role?: Role): string {
  if (kind === "set_capacity") return ACCEPTED_DISPATCH;
  return role === "principal" ? ACCEPTED_PRINCIPAL : ACCEPTED_DISPATCH;
}

function savedFor(kind: CommandKind, args: Record<string, unknown>): string {
  if (kind === "set_capacity") return SAVED_DISPATCH;
  return args.role === "principal" ? SAVED_PRINCIPAL : SAVED_DISPATCH;
}

export function TeamBuilder({ bridge, projectId, submit }: {
  bridge: Bridge;
  projectId: string;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
}) {
  const [execution, setExecution] = useState<ExecutionInfo | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [modelInput, setModelInput] = useState<Record<Role, string>>({ principal: "", worker: "" });
  // D64: models discovered on this computer (qualified first); suggestions only, free text stays possible.
  // R3D: the same read of host() also feeds the harness availability picture.
  const [host, setHost] = useState<HostInfo | null>(null);
  const [localModels, setLocalModels] = useState<LocalModel[]>([]);
  useEffect(() => {
    let alive = true;
    bridge.host().then((h) => {
      if (!alive) return;
      setHost(h);
      setLocalModels(h.profile?.local_models ?? []);
    }, () => undefined);
    return () => { alive = false; };
  }, [bridge]);
  const [effortSelection, setEffortSelection] = useState<Record<Role, string>>({ principal: "", worker: "" });
  const [capacityInput, setCapacityInput] = useState({ max_workers: "", local_max_workers: "" });
  const [capacityDirty, setCapacityDirty] = useState({ max_workers: false, local_max_workers: false });

  const [accepted, setAccepted] = useState<string[]>([]);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [restoreOpen, setRestoreOpen] = useState(false);
  const [restoreNote, setRestoreNote] = useState<string | null>(null);

  const mounted = useRef(true);
  const timers = useRef<ReturnType<typeof setInterval>[]>([]);
  const inFlight = useRef<Set<string>>(new Set());
  const lastSubmit = useRef<{ key: string; at: number } | null>(null);
  /** Only the newest execution/snapshot read may update the screen (project switches and retries). */
  const request = useRef(0);

  const applyData = useCallback((info: ExecutionInfo, snap: Snapshot) => {
    setExecution(info);
    setSnapshot(snap);
    setModelInput({
      principal: info.roles.principal.model_configured ?? "",
      worker: info.roles.worker.model_configured ?? "",
    });
    setEffortSelection({
      principal: info.roles.principal.reasoning_effort.current?.value ?? MODEL_DEFAULT,
      worker: info.roles.worker.reasoning_effort.current?.value ?? MODEL_DEFAULT,
    });
    setCapacityInput((prev) => ({
      max_workers: snap.configured.max_workers === null ? "" : String(snap.configured.max_workers),
      local_max_workers: snap.configured.local_max_workers == null ? prev.local_max_workers : String(snap.configured.local_max_workers),
    }));
    setCapacityDirty({ max_workers: false, local_max_workers: false });
  }, []);

  const load = useCallback(async () => {
    const id = ++request.current;
    setLoading(true);
    setLoadError(null);
    try {
      const [info, snap] = await Promise.all([bridge.execution(projectId), bridge.snapshot(projectId)]);
      if (!mounted.current || id !== request.current) return;
      applyData(info, snap);
    } catch (e) {
      if (mounted.current && id === request.current) setLoadError(errText(e));
    } finally {
      if (mounted.current && id === request.current) setLoading(false);
    }
  }, [bridge, projectId, applyData]);

  const refresh = useCallback(async () => {
    const id = ++request.current;
    try {
      const [info, snap] = await Promise.all([bridge.execution(projectId), bridge.snapshot(projectId)]);
      if (mounted.current && id === request.current) applyData(info, snap);
    } catch {
      // The outcome already names what happened; a failed re-read keeps the last known values on screen.
    }
  }, [bridge, projectId, applyData]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => {
      mounted.current = false;
      for (const timer of timers.current) clearInterval(timer);
      timers.current = [];
    };
  }, [load]);

  const followOutcome = useCallback((kind: CommandKind, args: Record<string, unknown>, submittedAt: number) => {
    const deadline = submittedAt + FOLLOW_MS;
    let interval: ReturnType<typeof setInterval> | null = null;
    let finished = false;
    let reading = false;

    const stop = () => {
      if (finished) return;
      finished = true;
      if (interval !== null) {
        clearInterval(interval);
        timers.current = timers.current.filter((t) => t !== interval);
      }
    };

    const tick = async () => {
      if (finished || !mounted.current) {
        stop();
        return;
      }
      if (reading) return;
      reading = true;
      try {
        const records = await bridge.commands(projectId, 20);
        if (!mounted.current) {
          stop();
          return;
        }
        const match = newestMatch(records, kind, args, submittedAt);
        if (match) {
          if (match.state === "succeeded") {
            stop();
            setOutcome({ kind: "applied", text: savedFor(kind, args) });
            void refresh();
            return;
          }
          if (match.state === "rejected" || match.state === "failed") {
            stop();
            setOutcome({ kind: "error", text: recordError(match) });
            return;
          }
        }
        if (Date.now() >= deadline) {
          stop();
          setOutcome({ kind: "pending", text: OUTCOME_PENDING });
        }
      } catch {
        // A read failure is not an outcome: keep following until the deadline.
        if (Date.now() >= deadline) {
          stop();
          setOutcome({ kind: "pending", text: OUTCOME_PENDING });
        }
      } finally {
        reading = false;
      }
    };

    interval = setInterval(() => { void tick(); }, POLL_MS);
    timers.current.push(interval);
    void tick();
  }, [bridge, projectId, refresh]);

  async function send(kind: CommandKind, args: Record<string, unknown>, role?: Role): Promise<boolean> {
    const signature = `${kind}:${JSON.stringify(args)}`;
    const now = Date.now();
    if (inFlight.current.has(signature)) return false;
    if (lastSubmit.current && lastSubmit.current.key === signature && now - lastSubmit.current.at < BURST_MS) return false;

    inFlight.current.add(signature);
    lastSubmit.current = { key: signature, at: now };
    try {
      await submit(kind, args);
    } catch (e) {
      // A failed submit is not a burst: the owner may retry the same action immediately.
      lastSubmit.current = null;
      setAccepted([]);
      setOutcome({ kind: "error", text: errText(e) });
      return false;
    } finally {
      inFlight.current.delete(signature);
    }

    setAccepted([acceptedFor(kind, role)]);
    setOutcome(null);
    followOutcome(kind, args, now);
    return true;
  }

  if (loading) {
    return (
      <div className="page-body tb-teambuilder">
        <p className="tb-loading" role="status">
          <Loader2 size={14} className="tb-spin" aria-hidden /> Loading the team configuration…
        </p>
      </div>
    );
  }

  if (loadError || !execution) {
    return (
      <div className="page-body tb-teambuilder">
        <section className="card tb-state-card">
          <p role="alert" className="tb-error">{loadError ?? "The team configuration is unavailable."}</p>
          <button type="button" className="btn" onClick={() => void load()}>Retry</button>
        </section>
      </div>
    );
  }

  const currentMax = snapshot?.configured.max_workers ?? null;
  // R8F: the harness/model picture is derived from the existing host profile only. Kilo uses the project's
  // configured DeepSeek worker model; the API has no separate route-authorization field.
  const antigravity = summarizeHarness(ANTIGRAVITY, host?.profile?.tools?.[ANTIGRAVITY]);
  const codex = summarizeHarness(CODEX, host?.profile?.tools?.[CODEX]);
  const antigravityModels = modelIds(antigravity);
  const projectWorkerModel = snapshot?.configured.worker_model ?? execution.roles.worker.model_configured;
  const harnessOptions = harnessChoices(host, projectWorkerModel, antigravity, codex);

  const roleHarness = (role: Role): string | null => execution.roles[role].harness;
  const isAntigravityRole = (role: Role): boolean => {
    const harness = roleHarness(role);
    return harness !== null && (harness === ANTIGRAVITY || harness === antigravity.harnessId);
  };

  const harnessName = (currentHarness: string | null): string => {
    if (currentHarness === null) return UNKNOWN;
    const match = harnessOptions.find((row) => row.harness === currentHarness || row.key === currentHarness);
    return match ? match.name : currentHarness;
  };

  const modelState = (role: Role) => {
    const trimmed = modelInput[role].trim();
    const antigravityRole = isAntigravityRole(role);
    const error = antigravityRole
      ? (trimmed !== "" && antigravityModels.includes(trimmed) ? null : ANTIGRAVITY_MODEL_ERROR)
      : validateModelId(role, trimmed);
    const current = execution.roles[role].model_configured;
    const unchanged = current !== null && trimmed === current.trim();
    return {
      antigravityRole,
      error,
      shownError: trimmed === "" ? null : error,
      unchanged,
      disabled: error !== null || unchanged || antigravityRole,
    };
  };

  const effortOptions = (role: Role): string[] => {
    const effort = execution.roles[role].reasoning_effort;
    const options = effort.options.slice();
    const current = effort.current?.value;
    if (current && !options.includes(current)) options.push(current);
    return options;
  };

  const maxText = capacityInput.max_workers.trim();
  const localText = capacityInput.local_max_workers.trim();
  const maxNumber = intField(maxText);
  const localNumber = intField(localText);
  const maxError = maxText !== "" && (maxNumber === null || maxNumber < 1 || maxNumber > 16)
    ? "Max workers must be an integer from 1 to 16." : null;
  const localError = localText !== "" && (localNumber === null || localNumber < 0 || localNumber > 4)
    ? "Local max workers must be an integer from 0 to 4." : null;

  // A capacity is valid when its required field (max workers) is a valid integer and a supplied local value is too.
  // The hint is about validity only: an untouched, prefilled value is not an error (D13).
  const maxValid = maxText !== "" && maxNumber !== null && maxError === null;
  const localValid = localError === null && (localText === "" || localNumber !== null);
  const capacityValid = maxValid && localValid;

  // Send only the fields the owner edited. With valid values and nothing edited there is still a legitimate
  // action (D26): send the current capacity, which is a no-op on the host. Never fall back to an empty command,
  // because the server rejects `set_capacity` with no fields.
  const capacityArgs: Record<string, unknown> = {};
  if (capacityDirty.max_workers && maxValid) capacityArgs.max_workers = maxNumber;
  if (capacityDirty.local_max_workers && localValid && localText !== "") capacityArgs.local_max_workers = localNumber;
  if (Object.keys(capacityArgs).length === 0 && capacityValid) {
    capacityArgs.max_workers = maxNumber;
    if (localText !== "") capacityArgs.local_max_workers = localNumber;
  }
  const capacityDisabled = !capacityValid;

  const applyModel = (role: Role) => {
    const state = modelState(role);
    if (state.disabled) return;
    void send("set_model", { role, model: modelInput[role].trim() }, role);
  };

  const applyEffort = (role: Role) => {
    const value = effortSelection[role];
    const args: Record<string, unknown> = { role, control: "reasoning_effort" };
    if (value !== MODEL_DEFAULT) args.value = value;
    void send("set_execution", args, role);
  };

  const applyCapacity = () => {
    if (capacityDisabled) return;
    void send("set_capacity", capacityArgs);
  };

  const confirmRestore = async () => {
    setRestoreOpen(false);
    const skipped: string[] = [];
    const sends: { role: Role; value: string }[] = [];
    for (const { role, value } of RESTORE_DEFAULTS) {
      const declared = execution.roles[role].reasoning_effort.options;
      if (declared.includes(value)) sends.push({ role, value });
      else skipped.push(`${role}: “${value}” is not a declared effort option for this model`);
    }
    setRestoreNote(skipped.length ? `Skipped — ${skipped.join("; ")}.` : null);
    for (const item of sends) {
      await send("set_execution", { role: item.role, control: "reasoning_effort", value: item.value }, item.role);
    }
    if (sends.length) setAccepted(sends.map((item) => acceptedFor("set_execution", item.role)));
  };

  return (
    <div className="page-body tb-teambuilder">
      <header className="tb-topbar">
        <div>
          <span className="tb-kicker">Owner commands</span>
          <p className="tb-lede">
            Model and reasoning effort apply per role. A submit is accepted by NEXUS, not applied: the outcome
            below follows the command record.
          </p>
        </div>
      </header>

      {accepted.length > 0 && (
        <div className="tb-notices">
          {accepted.map((text, i) => <p key={i} role="status" className="tb-notice">{text}</p>)}
        </div>
      )}
      {outcome && (
        <p role={outcome.kind === "error" ? "alert" : "status"} className={`tb-notice tb-outcome-${outcome.kind}`}>
          {outcome.text}
        </p>
      )}

      <div className="tb-grid">
        {ROLES.map((role) => {
          const info = execution.roles[role];
          const effort = info.reasoning_effort;
          const state = modelState(role);
          const options = effortOptions(role);
          const localHint = role === "worker" && isLocalWorkerModel(modelInput.worker);
          return (
            <section className="card tb-card" key={role} aria-label={`${ROLE_LABEL[role]} configuration`}>
              <div className="card-head">
                <div>
                  <h2 className="card-title">{ROLE_LABEL[role]}</h2>
                  <div className="card-sub">
                    Harness: <span className="mono">{shown(info.harness)}</span>
                  </div>
                </div>
              </div>
              <div className="tb-card-body">
                <dl className="tb-facts">
                  <div>
                    <dt>Current model</dt>
                    <dd className="mono">{shown(info.model_configured)}</dd>
                  </div>
                  <div>
                    <dt>Current effort override</dt>
                    <dd>{effort.current ? `${effort.current.value} (${effort.current.level})` : "none — Model default"}</dd>
                  </div>
                  <div>
                    <dt>Model default effort</dt>
                    <dd>{shown(effort.model_default)}</dd>
                  </div>
                </dl>

                <label className="tb-field">
                  <span>{ROLE_LABEL[role]} model</span>
                  <input
                    type="text"
                    list={role === "worker" ? "tb-local-models" : undefined}
                    aria-label={`${ROLE_LABEL[role]} model`}
                    spellCheck={false}
                    autoComplete="off"
                    value={modelInput[role]}
                    onChange={(e) => setModelInput((prev) => ({ ...prev, [role]: e.target.value }))}
                  />
                </label>
                {state.shownError && <p className="tb-field-error">{state.shownError}</p>}
                {role === "worker" && localModels.length > 0 && (
                  <datalist id="tb-local-models">
                    {localModels.map((m) => (
                      <option key={m.worker_model} value={m.worker_model}
                              label={`${m.display} — ${m.qualification?.status === "qualified" ? "qualified on this computer"
                                : m.qualification?.status === "not_qualified" ? "not qualified on this computer" : "untested"}`} />
                    ))}
                  </datalist>
                )}
                {role === "worker" && localHint && <p className="tb-local-hint">{LOCAL_HINT}</p>}
                {role === "worker" && (() => {
                  const known = localModels.find((m) => m.worker_model === modelInput.worker.trim());
                  if (!known) return null;
                  const st = known.qualification?.status ?? "untested";
                  return <p className="tb-local-hint" role="status">
                    {st === "qualified" ? "Qualified as a coding worker on this computer."
                      : st === "not_qualified" ? `Not qualified on this computer${known.qualification?.evidence ? ` (${known.qualification.evidence})` : ""}.`
                      : "Not yet qualified on this computer; dispatch still requires its runtime to serve it."}
                    {known.fits_now === false ? " It does not fit in the RAM free now." : ""}
                  </p>;
                })()}
                <div className="tb-actions">
                  <button
                    type="button"
                    className="btn primary"
                    aria-label={`Apply ${ROLE_LABEL[role].toLowerCase()} model`}
                    disabled={state.disabled}
                    onClick={() => applyModel(role)}
                  >
                    Apply
                  </button>
                  {state.unchanged && <span className="tb-muted">This is already the configured model.</span>}
                </div>
                {state.antigravityRole && <p className="tb-muted tb-small">{ANTIGRAVITY_MODEL_UNAVAILABLE}</p>}

                <div className="tb-effort">
                  <label className="tb-field">
                    <span>{ROLE_LABEL[role]} reasoning effort</span>
                    <select
                      aria-label={`${ROLE_LABEL[role]} reasoning effort`}
                      value={effortSelection[role]}
                      onChange={(e) => setEffortSelection((prev) => ({ ...prev, [role]: e.target.value }))}
                    >
                      <option value={MODEL_DEFAULT}>Model default</option>
                      {options.map((value) => <option key={value} value={value}>{value}</option>)}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="btn"
                    aria-label={`Set ${ROLE_LABEL[role].toLowerCase()} effort`}
                    onClick={() => applyEffort(role)}
                  >
                    Set effort
                  </button>
                </div>
                <p className="tb-muted tb-small">
                  {role === "principal"
                    ? "A change applies from the next activation."
                    : "A change applies to newly dispatched tasks; running work keeps its effort."}
                </p>
              </div>
            </section>
          );
        })}
      </div>

      <section className="card tb-card" aria-label="Harness availability">
        <div className="card-head">
          <div>
            <h2 className="card-title">Harness availability</h2>
            <div className="card-sub">Only combinations that are compatible and authorized are offered. Every
              disabled option states its reason.</div>
          </div>
        </div>
        <div className="tb-card-body tb-harness-body">
          {ROLES.map((role) => {
            const currentHarness = execution.roles[role].harness;
            return (
              <fieldset className="tb-harness-group" key={role} aria-label={`${ROLE_LABEL[role]} harness`}>
                <legend className="tb-harness-legend">{ROLE_LABEL[role]} harness</legend>
                <p className="tb-harness-static">
                  {`${role === "principal" ? "Principal" : "Workers"}: ${harnessName(currentHarness)}`}
                </p>
                <ul className="tb-harness-list">
                  {harnessOptions.map((row) => {
                    const isCurrent = row.harness !== null
                      ? currentHarness === row.harness
                      : currentHarness === row.key;
                    return (
                      <li
                        key={row.key}
                        className="tb-harness-option"
                        data-harness={row.key}
                        data-current={isCurrent ? "true" : "false"}
                        data-available={row.offered ? "true" : "false"}
                      >
                        <span className={`tb-harness-label${row.offered ? "" : " is-disabled"}`}>
                          <span className="tb-harness-name">{row.name}</span>
                          <span className={`state-chip tone-${row.tone}`}>{row.status}</span>
                          {isCurrent && <span className="state-chip tone-blue">current</span>}
                        </span>
                        {row.offered && row.models.length > 0 && (
                          <span className="tb-harness-models">
                            Models: {row.models.map((model) => <code key={model}>{model}</code>)}
                          </span>
                        )}
                        {!row.offered && row.reason !== null && row.reason !== row.status && (
                          <span className="tb-harness-reason">{row.reason}</span>
                        )}
                        {row.researchPath && (
                          <span className="tb-harness-path"><code>{row.researchPath}</code></span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </fieldset>
            );
          })}
          <p className="tb-muted tb-small">{SWITCHING_UNAVAILABLE}</p>
        </div>
      </section>

      <section className="card tb-card" aria-label="Capacity">
        <div className="card-head">
          <div>
            <h2 className="card-title">Capacity</h2>
            <div className="card-sub">Applies to newly dispatched tasks; running work is unaffected.</div>
          </div>
          <span className="count-chip tone-slate">max {currentMax === null ? UNKNOWN : currentMax}</span>
        </div>
        <div className="tb-card-body">
          <div className="tb-capacity">
            <label className="tb-field">
              <span>Max workers</span>
              <input
                type="number"
                min={1}
                max={16}
                step={1}
                aria-label="Max workers"
                value={capacityInput.max_workers}
                onChange={(e) => {
                  const value = e.target.value;
                  setCapacityInput((prev) => ({ ...prev, max_workers: value }));
                  setCapacityDirty((prev) => ({ ...prev, max_workers: true }));
                }}
              />
              <span className="tb-hint">Integer 1–16. Currently configured: {currentMax === null ? UNKNOWN : currentMax}.</span>
              {maxError && <span className="tb-field-error">{maxError}</span>}
            </label>
            <label className="tb-field">
              <span>Local max workers</span>
              <input
                type="number"
                min={0}
                max={4}
                step={1}
                aria-label="Local max workers"
                placeholder="current value not reported"
                value={capacityInput.local_max_workers}
                onChange={(e) => {
                  const value = e.target.value;
                  setCapacityInput((prev) => ({ ...prev, local_max_workers: value }));
                  setCapacityDirty((prev) => ({ ...prev, local_max_workers: true }));
                }}
              />
              <span className="tb-hint">Integer 0–4. {snapshot?.configured.local_max_workers != null ? `Currently configured: ${snapshot.configured.local_max_workers}.` : "Current value not reported by the API."}</span>
              <span className="tb-hint">{LOCAL_MAX_HOST_HINT}</span>
              {localError && <span className="tb-field-error">{localError}</span>}
            </label>
          </div>
          <div className="tb-actions">
            <button type="button" className="btn primary" onClick={applyCapacity} disabled={capacityDisabled}>
              Apply capacity
            </button>
            {capacityDisabled && <span className="tb-muted">Fill a valid value to send capacity.</span>}
          </div>
        </div>
      </section>

      <section className="card tb-card tb-defaults" aria-label="Owner-approved defaults">
        <div className="tb-card-body">
          <p className="tb-defaults-note">{DEFAULTS_NOTE}</p>
          {!restoreOpen && (
            <div className="tb-actions">
              <button type="button" className="btn" onClick={() => setRestoreOpen(true)} disabled={!execution}>
                <RotateCcw size={13} aria-hidden /> Restore effort defaults
              </button>
            </div>
          )}
          {restoreOpen && (
            <div className="tb-confirm" role="alertdialog" aria-label="Restore effort defaults">
              <p>Set the principal effort to Medium and the worker effort to High? Models and capacity are unchanged.</p>
              <div className="tb-actions">
                <button type="button" className="btn primary" onClick={() => void confirmRestore()}>Confirm restore</button>
                <button type="button" className="btn ghost" onClick={() => setRestoreOpen(false)}>Cancel</button>
              </div>
            </div>
          )}
          {restoreNote && <p className="tb-field-error">{restoreNote}</p>}
        </div>
      </section>
    </div>
  );
}
