// Per-harness detail for Antigravity and Codex (R8E, AUTH8 §3).
//
// `GET /v1/host` may carry, on `profile.tools[<key>]`, a measured `status` (auth state, route, quota, models,
// reasoning profiles, billing) plus `qualified` and `selected` (D92). The workspace's `HostTool` type in
// `../api/types.ts` does not declare `status` or `qualified` yet, so the entry is accepted as `unknown` and every
// field is narrowed here.
//
// Pure functions only: no React, no DOM, no I/O. A missing field, or a field of the wrong type, is reported as
// "not reported"; nothing is guessed or derived from another field except the documented owner actions below.
// Every string returned here is untrusted display text and must be rendered as React text, never HTML.

export const NOT_REPORTED = "not reported";
/** Codex reports no quota or models until the owner has signed in; the wording names that reason. */
export const NO_SESSION = "not reported without a session";

// Fixed security-profile lines. Source: docs/operations/EVIDENCE.md, APPR4 §2–§3 (2026-12-06); the Antigravity
// line records the restricted-workers profile verified 2026-12-06 and the Codex line records the D97 host block.
// These are constants, not values read from discovery.
export const ANTIGRAVITY_SECURITY_PROFILE = "Runs at Low integrity under restricted-workers (verified 2026-12-06)";
export const CODEX_SECURITY_PROFILE =
  "Not security-profile compatible under mode0; Codex sandbox backend unavailable on this host (D97)";

export const HARNESS_SECURITY_PROFILES: Readonly<Record<string, string>> = {
  antigravity: ANTIGRAVITY_SECURITY_PROFILE,
  codex: CODEX_SECURITY_PROFILE,
};

const HARNESS_NAMES: Readonly<Record<string, string>> = {
  antigravity: "Antigravity",
  codex: "Codex",
};

/** Owner login steps; shown as text, never opened from the desktop. */
export const OWNER_LOGIN_PATH = "docs/operations/OWNER_LOGIN_HARNESSES.md";

export interface HarnessModel {
  id: string;
  /** "not reported" when the provider did not supply a label. */
  label: string;
}

/** R11C/D97: the four states a harness status level can report. */
export type HarnessLevelState = "yes" | "no" | "unverified" | "blocked";

/** R11C/D97: one of the seven harness status levels, in reporting order. */
export interface HarnessLevel {
  key: string;
  label: string;
  state: HarnessLevelState;
  detail: string;
}

export interface HarnessQuotaPool {
  pool: string;
  limit: string;
  remainingPct: number | null;
  /** "100%" / "42.5%", or "not reported". */
  remainingText: string;
  /** The raw ISO timestamp when it parsed, else null. */
  resetsUtc: string | null;
  /** `YYYY-MM-DD HH:mm` in the owner's local time zone, or "not reported". */
  resetLocal: string;
  /** `YYYY-MM-DD HH:mm` in UTC, or "not reported". */
  resetUtcText: string;
}

export interface HarnessView {
  key: string;
  name: string;
  /** The reported adapter id, else the profile tool key (never a foreign value). */
  harnessId: string;
  installed: boolean;
  selectedPath: string | null;
  /** Reported version of the selected candidate, else the first reported version, else "not reported". */
  version: string;
  /** `status.state` as reported ("signed_in", "not_signed_in", "refused", "unknown"), else "not reported". */
  state: string;
  authRoute: string;
  billingAuthorized: string;
  billingEnforced: string[];
  /** False when `billing` or `enforced` was absent or the wrong type. */
  billingEnforcedReported: boolean;
  models: HarnessModel[] | null;
  /** NO_SESSION for Codex with no session, "not reported", or "none reported" for an empty list. */
  modelsText: string;
  quota: HarnessQuotaPool[] | null;
  quotaText: string;
  reasoningProfiles: string[] | null;
  reasoningText: string;
  qualified: boolean;
  /** "qualified" or "draft, not yet qualified" (the spec's exact wording). */
  qualificationText: string;
  /** The seven D97 status levels in reporting order, or null when the entry carries no `levels`. */
  levels: HarnessLevel[] | null;
  securityProfile: string;
  /** Documented owner actions, derived only from installation and `status.state`. */
  ownerActions: string[];
}

export interface ResetTimes {
  /** `YYYY-MM-DD HH:mm` in local time. */
  local: string;
  /** `YYYY-MM-DD HH:mm` in UTC. */
  utc: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function finiteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

const LEVEL_STATES: ReadonlySet<string> = new Set(["yes", "no", "unverified", "blocked"]);

/** An unrecognised state is reported as unverified: it is never promoted to a success. */
function levelState(value: unknown): HarnessLevelState {
  return typeof value === "string" && LEVEL_STATES.has(value) ? value as HarnessLevelState : "unverified";
}

/**
 * R11C/D97: narrow `levels` from a harness entry. The module accepts it on the entry itself or inside the measured
 * `status` object (the principal's wiring decides where it lands); absent or the wrong type means no levels, and the
 * card renders exactly as before. Order is preserved so the seven levels stay in the D97 reporting order.
 */
function levelList(
  record: Record<string, unknown> | null,
  status: Record<string, unknown> | null,
): HarnessLevel[] | null {
  const raw = Array.isArray(record?.levels) ? record.levels
    : Array.isArray(status?.levels) ? status.levels : null;
  if (raw === null) return null;
  const levels: HarnessLevel[] = [];
  for (const item of raw) {
    if (!isRecord(item)) continue;
    const key = text(item.key);
    if (key === null) continue;
    levels.push({
      key,
      label: text(item.label) ?? key,
      state: levelState(item.state),
      detail: text(item.detail) ?? "",
    });
  }
  return levels;
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function localStamp(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function utcStamp(date: Date): string {
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ` +
    `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}`;
}

/** A reset instant in both the owner's local time and UTC; null when the timestamp is not valid. */
export function formatResetTimes(iso: string): ResetTimes | null {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return null;
  const date = new Date(ms);
  return { local: localStamp(date), utc: utcStamp(date) };
}

interface Candidate {
  path: string;
  version: string | null;
}

function candidates(entry: Record<string, unknown> | null): Candidate[] {
  const found = entry?.found;
  if (!Array.isArray(found)) return [];
  const out: Candidate[] = [];
  for (const item of found) {
    if (!isRecord(item)) continue;
    const path = text(item.path);
    if (path === null) continue;
    out.push({ path, version: text(item.version) });
  }
  return out;
}

/** The selected candidate's version, else the first candidate that reported one. */
function installedVersion(found: Candidate[], selected: string | null): string {
  const selectedHit = selected !== null ? found.find((c) => c.path === selected) : undefined;
  if (selectedHit?.version) return selectedHit.version;
  const first = found.find((c) => c.version !== null);
  return first?.version ?? NOT_REPORTED;
}

function authorizedText(value: unknown): string {
  if (typeof value === "boolean") return value ? "authorized" : "not authorized";
  return text(value) ?? NOT_REPORTED;
}

function quotaPools(key: string, status: Record<string, unknown> | null): { pools: HarnessQuotaPool[] | null; text: string } {
  const raw = status?.quota;
  if (raw === null || raw === undefined) {
    return { pools: null, text: key === "codex" ? NO_SESSION : NOT_REPORTED };
  }
  if (!Array.isArray(raw)) return { pools: null, text: NOT_REPORTED };

  const pools: HarnessQuotaPool[] = [];
  for (const item of raw) {
    if (!isRecord(item)) continue;
    const remainingPct = finiteNumber(item.remaining_pct);
    const resetsUtc = text(item.resets_utc);
    const reset = resetsUtc !== null ? formatResetTimes(resetsUtc) : null;
    pools.push({
      pool: text(item.pool) ?? NOT_REPORTED,
      limit: text(item.limit) ?? NOT_REPORTED,
      remainingPct,
      remainingText: remainingPct !== null ? `${remainingPct}%` : NOT_REPORTED,
      resetsUtc: reset !== null ? resetsUtc : null,
      resetLocal: reset?.local ?? NOT_REPORTED,
      resetUtcText: reset?.utc ?? NOT_REPORTED,
    });
  }
  if (pools.length === 0 && raw.length > 0) return { pools: [], text: NOT_REPORTED };
  return { pools, text: pools.length === 0 ? "none reported" : "" };
}

function modelList(key: string, status: Record<string, unknown> | null): { models: HarnessModel[] | null; text: string } {
  const raw = status?.models;
  if (raw === null || raw === undefined) {
    return { models: null, text: key === "codex" ? NO_SESSION : NOT_REPORTED };
  }
  if (!Array.isArray(raw)) return { models: null, text: NOT_REPORTED };

  const models: HarnessModel[] = [];
  for (const item of raw) {
    if (!isRecord(item)) continue;
    const id = text(item.id);
    if (id === null) continue;
    models.push({ id, label: text(item.label) ?? NOT_REPORTED });
  }
  if (models.length === 0 && raw.length > 0) return { models: [], text: NOT_REPORTED };
  return { models, text: models.length === 0 ? "none reported" : "" };
}

function reasoning(status: Record<string, unknown> | null): { profiles: string[] | null; text: string } {
  const raw = status?.reasoning_profiles;
  if (!Array.isArray(raw)) return { profiles: null, text: NOT_REPORTED };
  const profiles = raw.filter((p): p is string => typeof p === "string" && p.trim() !== "");
  if (profiles.length === 0 && raw.length > 0) return { profiles: [], text: NOT_REPORTED };
  return { profiles, text: profiles.length === 0 ? "none reported" : "" };
}

/**
 * Turn one `profile.tools[<key>]` entry into the per-harness detail model. `entry` is `unknown` because the
 * workspace type does not yet declare `status`/`qualified`; a wrong type anywhere becomes "not reported".
 */
export function summarizeHarness(key: string, entry: unknown): HarnessView {
  const record = isRecord(entry) ? entry : null;
  const found = candidates(record);
  const selectedPath = text(record?.selected);
  const installed = found.length > 0 || selectedPath !== null;

  const status = isRecord(record?.status) ? record.status : null;
  const state = text(status?.state) ?? NOT_REPORTED;
  const authRoute = text(status?.auth_route) ?? NOT_REPORTED;

  const billing = isRecord(status?.billing) ? status.billing : null;
  const enforcedRaw = billing !== null && Array.isArray(billing.enforced) ? billing.enforced : null;
  const billingEnforced = enforcedRaw?.filter((v): v is string => typeof v === "string" && v.trim() !== "") ?? [];

  const quota = quotaPools(key, status);
  const models = modelList(key, status);
  const reasoningView = reasoning(status);

  const qualified = record?.qualified === true;

  const ownerActions: string[] = [];
  if (!installed) ownerActions.push("install (owner decision)");
  if (state === "not_signed_in") ownerActions.push(`sign in: see ${OWNER_LOGIN_PATH}`);
  if (state === "refused") ownerActions.push(`route refused: ${authRoute}`);

  return {
    key,
    name: HARNESS_NAMES[key] ?? key,
    harnessId: text(record?.harness) ?? key,
    installed,
    selectedPath,
    version: installedVersion(found, selectedPath),
    state,
    authRoute,
    billingAuthorized: authorizedText(billing?.authorized),
    billingEnforced,
    billingEnforcedReported: enforcedRaw !== null,
    models: models.models,
    modelsText: models.text,
    quota: quota.pools,
    quotaText: quota.text,
    reasoningProfiles: reasoningView.profiles,
    reasoningText: reasoningView.text,
    qualified,
    qualificationText: qualified ? "qualified" : "draft, not yet qualified",
    levels: levelList(record, status),
    securityProfile: HARNESS_SECURITY_PROFILES[key] ?? NOT_REPORTED,
    ownerActions,
  };
}
