// Usage figures computed only from retained `usage.observed` events (R7B, EP6).
//
// The normalizers already report what the provider said (`src/command_center/normalize_*.py`): token counts, and a
// `cost` only when the provider supplied one, with a required `cost_basis`. This module never derives tokens or
// prices from anything else. A missing or unusable token field is unknown — never 0 and never coerced (a numeric
// string, a boolean, NaN, Infinity or a negative number is ignored). Cost amounts are only summed as reported, per
// cost basis and currency; different bases or currencies are never added together.
import type { DccEvent } from "../api/types";

/** The contract's COST_BASIS set (`src/command_center/contracts.py`). */
export type CostBasis = "provider_reported" | "estimated_subscription" | "unknown";

export const COST_NOT_REPORTED = "cost not reported by this provider";

const COST_BASES: readonly CostBasis[] = ["provider_reported", "estimated_subscription", "unknown"];

export interface CostObservation {
  basis: CostBasis;
  amount: number;
  currency: string | null;
}

/** One parsed usage.observed event. Every token field is null when the event did not report a usable value. */
export interface UsageObservation {
  seq: number;
  at: string;
  /** Local calendar day (`YYYY-MM-DD`) of `observed_at_utc`, or null when the timestamp is invalid. */
  localDay: string | null;
  runId: string | null;
  taskId: string | null;
  provider: string | null;
  model: string | null;
  inputTokens: number | null;
  outputTokens: number | null;
  reasoningTokens: number | null;
  cacheReadTokens: number | null;
  cacheWriteTokens: number | null;
  cost: CostObservation | null;
}

/** A token total: null when no observation reported it, or when a contributing observation did not. */
export interface TokenTotals {
  observations: number;
  input: number | null;
  output: number | null;
  reasoning: number | null;
  cacheRead: number | null;
  cacheWrite: number | null;
}

export interface CostGroup {
  basis: CostBasis;
  currency: string | null;
  amount: number;
  observations: number;
}

export interface CostTotals {
  groups: CostGroup[];
  /** How many usage observations in the group carried a reported cost. */
  observations: number;
}

export interface UsageRow {
  key: string;
  label: string;
  /** Provider/model detail when known, for the row's secondary line. */
  detail: string | null;
  observations: number;
  tokens: TokenTotals;
  cost: CostTotals;
}

export interface UsageReport {
  observations: UsageObservation[];
  byRun: UsageRow[];
  byTask: UsageRow[];
  byProvider: UsageRow[];
  project: TokenTotals;
  today: TokenTotals;
  todayKey: string;
  projectCost: CostTotals;
  todayCost: CostTotals;
  /** Observed span of the contributing usage observations (ISO strings), when any timestamp is valid. */
  from: string | null;
  to: string | null;
  /** Events retained in the view that this report was computed from (usage and non-usage alike). */
  retained: number;
}

function isString(v: unknown): v is string {
  return typeof v === "string";
}

/** Only a non-empty string identifies a run/task/provider; an empty string is absent. */
function nonEmpty(v: unknown): string | null {
  return isString(v) && v.length > 0 ? v : null;
}

/** A finite, non-negative number is usable. Everything else (string, bool, NaN, Infinity, negative) is absent. */
function finiteNonNegative(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) && v >= 0 ? v : null;
}

function tokenField(payload: Record<string, unknown>, key: string): number | null {
  return finiteNonNegative(payload[key]);
}

function costBasis(v: unknown): CostBasis {
  return isString(v) && (COST_BASES as readonly string[]).includes(v) ? (v as CostBasis) : "unknown";
}

/** Local calendar day of an instant (the owner's local day, not UTC). */
export function localDayOf(instantMs: number): string {
  const d = new Date(instantMs);
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${month}-${day}`;
}

/** Local calendar day of an ISO timestamp, or null when it is not parseable. */
export function localDayOfIso(iso: unknown): string | null {
  if (!isString(iso)) return null;
  const t = Date.parse(iso);
  return Number.isFinite(t) ? localDayOf(t) : null;
}

/** Parse the retained events into usage observations in sequence order; non-usage events are ignored. */
export function usageObservations(events: DccEvent[]): UsageObservation[] {
  const out: UsageObservation[] = [];
  for (const e of events) {
    if (e.kind !== "usage.observed") continue;
    const payload = e.payload ?? {};
    const amount = finiteNonNegative(payload.cost);
    const cost: CostObservation | null =
      amount === null
        ? null
        : { basis: costBasis(payload.cost_basis), amount, currency: nonEmpty(payload.currency) };
    out.push({
      seq: e.seq,
      at: e.observed_at_utc,
      localDay: localDayOfIso(e.observed_at_utc),
      runId: nonEmpty(e.run_id),
      taskId: nonEmpty(e.task_id),
      provider: nonEmpty(e.provider) ?? nonEmpty(e.source),
      model: nonEmpty(e.model),
      inputTokens: tokenField(payload, "input_tokens"),
      outputTokens: tokenField(payload, "output_tokens"),
      reasoningTokens: tokenField(payload, "reasoning_tokens"),
      cacheReadTokens: tokenField(payload, "cache_read_tokens"),
      cacheWriteTokens: tokenField(payload, "cache_write_tokens"),
      cost,
    });
  }
  return out.sort((a, b) => a.seq - b.seq);
}

function sumField(observations: UsageObservation[], key: "inputTokens" | "outputTokens" | "reasoningTokens"
  | "cacheReadTokens" | "cacheWriteTokens"): number | null {
  if (observations.length === 0) return null;
  let total = 0;
  for (const o of observations) {
    const value = o[key];
    if (value === null) return null; // a contributing observation did not report this field: unknown, not 0
    total += value;
  }
  return total;
}

/** Token totals over a set of observations. Unknown if the set is empty or any observation lacks the field. */
export function tokenTotals(observations: UsageObservation[]): TokenTotals {
  return {
    observations: observations.length,
    input: sumField(observations, "inputTokens"),
    output: sumField(observations, "outputTokens"),
    reasoning: sumField(observations, "reasoningTokens"),
    cacheRead: sumField(observations, "cacheReadTokens"),
    cacheWrite: sumField(observations, "cacheWriteTokens"),
  };
}

/** Cost totals, summed only as reported and kept separate per cost basis and currency. */
export function costTotals(observations: UsageObservation[]): CostTotals {
  const groups = new Map<string, CostGroup>();
  for (const o of observations) {
    if (o.cost === null) continue;
    const key = `${o.cost.basis}\u0000${o.cost.currency ?? ""}`;
    const existing = groups.get(key);
    if (existing) {
      existing.amount += o.cost.amount;
      existing.observations += 1;
    } else {
      groups.set(key, { basis: o.cost.basis, currency: o.cost.currency, amount: o.cost.amount, observations: 1 });
    }
  }
  const rows = [...groups.values()].sort(
    (a, b) => a.basis.localeCompare(b.basis) || (a.currency ?? "").localeCompare(b.currency ?? ""),
  );
  return { groups: rows, observations: rows.reduce((n, g) => n + g.observations, 0) };
}

/** The label the owner sees for a reported cost basis. Never a computed estimate. */
export function costBasisLabel(basis: CostBasis): string {
  switch (basis) {
    case "provider_reported":
      return "provider reported";
    case "estimated_subscription":
      return "provider estimate (subscription, not billed)";
    default:
      return "cost basis unknown";
  }
}

interface Bucket {
  label: string;
  observations: UsageObservation[];
  details: Set<string>;
}

function rowsFrom(buckets: Map<string, Bucket>): UsageRow[] {
  return [...buckets.entries()]
    .map(([key, bucket]) => ({
      key,
      label: bucket.label,
      detail: bucket.details.size ? [...bucket.details].join(" · ") : null,
      observations: bucket.observations.length,
      tokens: tokenTotals(bucket.observations),
      cost: costTotals(bucket.observations),
    }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

function bucketize(observations: UsageObservation[], keyOf: (o: UsageObservation) => string | null,
                   labelOf: (key: string | null) => string,
                   detailOf: (o: UsageObservation) => string | null): UsageRow[] {
  const buckets = new Map<string, Bucket>();
  for (const o of observations) {
    const id = keyOf(o);
    const key = id ?? "__unknown__";
    let bucket = buckets.get(key);
    if (!bucket) {
      bucket = { label: labelOf(id), observations: [], details: new Set() };
      buckets.set(key, bucket);
    }
    bucket.observations.push(o);
    const detail = detailOf(o);
    if (detail !== null) bucket.details.add(detail);
  }
  return rowsFrom(buckets);
}

/** Per run: the run id the event carried (`run_id`), or "run unknown". */
export function groupByRun(observations: UsageObservation[]): UsageRow[] {
  return bucketize(
    observations,
    (o) => o.runId,
    (id) => id ?? "run unknown",
    (o) => (o.provider === null ? null : o.model === null ? o.provider : `${o.provider} · ${o.model}`),
  );
}

/** Per task: the task id the event carried (`task_id`), or "task unknown". */
export function groupByTask(observations: UsageObservation[]): UsageRow[] {
  return bucketize(
    observations,
    (o) => o.taskId,
    (id) => id ?? "task unknown",
    (o) => (o.provider === null ? null : o.provider),
  );
}

/** Per provider/harness: the event's provider (falling back to its source), or "provider unknown". */
export function groupByProvider(observations: UsageObservation[]): UsageRow[] {
  return bucketize(
    observations,
    (o) => o.provider,
    (id) => id ?? "provider unknown",
    (o) => o.model,
  );
}

/**
 * The whole view's figures from the retained events. `now` selects "today" by the local calendar day of
 * `observed_at_utc`; it is injectable so a test can pin the day.
 */
export function usageReport(events: DccEvent[], now: number = Date.now()): UsageReport {
  const observations = usageObservations(events);
  const todayKey = localDayOf(now);
  const todayObservations = observations.filter((o) => o.localDay === todayKey);

  let from: string | null = null;
  let to: string | null = null;
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const o of observations) {
    const t = Date.parse(o.at);
    if (!Number.isFinite(t)) continue;
    if (t < min) {
      min = t;
      from = o.at;
    }
    if (t > max) {
      max = t;
      to = o.at;
    }
  }

  return {
    observations,
    byRun: groupByRun(observations),
    byTask: groupByTask(observations),
    byProvider: groupByProvider(observations),
    project: tokenTotals(observations),
    today: tokenTotals(todayObservations),
    todayKey,
    projectCost: costTotals(observations),
    todayCost: costTotals(todayObservations),
    from,
    to,
    retained: events.length,
  };
}
