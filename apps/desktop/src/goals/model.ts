// Persistent goal helpers (D53, D60; mission G4A). Pure functions only: no React, no DOM, no I/O.
// These mirror the backend command contract (src/command_center/commands.py) so the desktop can reject a bad
// draft before it becomes a command, but the backend remains the authority: a submitted goal is only *accepted*,
// and completion is decided by NEXUS's evidence gate, never by this module or by a principal/agent.
import type { CriterionSpec, CriterionState, DccEvent, Goal, GoalLevel, GoalState, GoalTreeNode } from "../api/types";

export const GOAL_ID_RE = /^[A-Za-z0-9_.-]{2,64}$/;
export const TASK_ID_RE = /^[A-Za-z0-9_.-]{1,64}$/;
/** Same limit as commands.validate (`len(title) <= 4000`, counted in Unicode code points). */
export const MAX_GOAL_TEXT = 4000;
export const MAX_CRITERIA = 50;

/**
 * GL7/D87: a goal may link one enduring mandate. The id format mirrors the backend's
 * `re.fullmatch(r"[A-Z][A-Z0-9-]{0,31}", mandate)` (e.g. PERSIST or R2-X). Linked, not merged.
 */
export const MANDATE_RE = /^[A-Z][A-Z0-9-]{0,31}$/;
/** One user-facing message for both the form's inline error and `validateGoalDraft`. */
export const MANDATE_ERROR = "Mandate must be an uppercase id such as PERSIST";
/** Non-string spec values are shown as JSON, bounded so an untrusted blob cannot flood the inspector. */
export const MAX_SPEC_VALUE = 300;

/**
 * R4H: the keys `goal_create.limits` accepts, mirroring `LIMIT_KEYS` in `src/command_center/commands.py`
 * exactly. The server refuses any other key, so the form must never send one and the validation helper must
 * refuse it too. `deadline_utc` is a timestamp; every other key is a count.
 */
export const LIMIT_KEYS = [
  "max_continuations",
  "max_activations",
  "max_worker_runs",
  "max_tokens",
  "max_wall_hours",
  "deadline_utc",
  "max_correction_cycles",
] as const;

export type LimitKey = (typeof LIMIT_KEYS)[number];

/** Bounded so a limit field cannot express an absurd count (R4H); the supervisor still owns enforcement. */
export const MAX_LIMIT_INTEGER = 1_000_000;
export const MAX_WALL_HOURS = 8760;

export const LIMIT_LABELS: Record<LimitKey, string> = {
  max_continuations: "Max continuations",
  max_activations: "Max activations",
  max_worker_runs: "Max worker runs",
  max_tokens: "Max tokens",
  max_wall_hours: "Max wall hours",
  deadline_utc: "Deadline (UTC)",
  max_correction_cycles: "Max correction cycles",
};

/** The typed shape the form builds and the caller forwards as `goal_create.limits`. */
export interface GoalLimits {
  max_continuations?: number;
  max_activations?: number;
  max_worker_runs?: number;
  max_tokens?: number;
  /** May be fractional (hours), positive and at most `MAX_WALL_HOURS`. */
  max_wall_hours?: number;
  /** An ISO-8601 UTC timestamp in the future, e.g. "2026-12-31T23:59:59Z". */
  deadline_utc?: string;
  max_correction_cycles?: number;
}

/**
 * R4H: consumption is not part of the current API `Goal` payload (`api/types.ts` is not ours to change). These
 * optional fields are read defensively when a future/other API provides them; absent means "not reported".
 */
export interface GoalUsage {
  continuations_used?: unknown;
  continuation_cooldown_s?: unknown;
  no_progress_limit?: unknown;
  no_progress_streak?: unknown;
  next_eligible_utc?: unknown;
}

export type GoalWithUsage = Goal & GoalUsage;

const LEVELS: GoalLevel[] = ["project", "mission", "worker", "task"];
const SHA256_RE = /^[0-9a-fA-F]{64}$/;
/** A mission message is capped below the backend's 20000-character owner_message limit. */
const MAX_MISSION_TEXT = 20000;
const MAX_MISSION_TITLE = 4000;
const MAX_MISSION_ID = 64;
const MAX_REASON = 200;

export interface GoalDraft {
  title: string;
  outcome: string;
  level: GoalLevel;
  criteria: CriterionSpec[];
  priority?: number;
  depends_on?: string[];
  /** R1B: the chosen parent goal id; the caller forwards it as `parent` in `goal_create` args. */
  parent?: string;
  /**
   * GL7/D87: the optional linked mandate id. The caller forwards it as `mandate` in `goal_create` args; an
   * unlinked goal omits the key entirely (the supervisor stores it as `goal.spec.mandate`).
   */
  mandate?: string;
  /**
   * R4H: optional budget limits. The caller forwards this as `limits` in `goal_create` args; a goal with no
   * entered limit omits the key entirely (the server refuses an unknown key).
   */
  limits?: GoalLimits;
}

export interface GoalProgress {
  satisfied: number;
  total: number;
  stale: number;
  failed: number;
}

export interface GoalNode {
  goal: Goal;
  children: GoalNode[];
}

export type GoalTone = "emerald" | "amber" | "rose" | "blue" | "faint";

export interface GoalNotification {
  goalId: string;
  kind: "complete" | "blocked";
  text: string;
  seq: number;
}

// Python `len` counts Unicode code points; JS `.length` counts UTF-16 code units. Use code points so an emoji
// counts once, exactly as the backend does.
function cpLength(s: string): number {
  return Array.from(s).length;
}

function truncateCp(s: string, max: number): string {
  if (max <= 0) return "";
  const chars = Array.from(s);
  return chars.length <= max ? s : chars.slice(0, max).join("");
}

function pad(value: number, width: number): string {
  return String(value).padStart(width, "0");
}

/** True only for an exact uppercase mandate id (no trimming: " PERSIST" and "PERSIST " are refused). */
export function isValidMandate(value: unknown): value is string {
  return typeof value === "string" && MANDATE_RE.test(value);
}

/**
 * `G-YYYYMMDDTHHMMSS-xxxx`: a UTC stamp plus 4 lowercase hex characters derived from `random`.
 * Deterministic for fixed inputs; always matches GOAL_ID_RE (22 characters).
 */
export function newGoalId(now: Date, random: () => number): string {
  const stamp =
    `${pad(now.getUTCFullYear(), 4)}${pad(now.getUTCMonth() + 1, 2)}${pad(now.getUTCDate(), 2)}` +
    `T${pad(now.getUTCHours(), 2)}${pad(now.getUTCMinutes(), 2)}${pad(now.getUTCSeconds(), 2)}`;
  let fraction = random();
  if (!Number.isFinite(fraction)) fraction = 0;
  fraction = Math.min(Math.max(fraction, 0), 0.9999999999999999);
  const suffix = Math.floor(fraction * 0x10000).toString(16).padStart(4, "0");
  return `G-${stamp}-${suffix}`;
}

function criterionErrors(criterion: CriterionSpec, i: number): string[] {
  const errs: string[] = [];
  const raw = criterion as unknown as { kind?: unknown; spec?: unknown };
  const kind = raw?.kind;
  const spec =
    raw && typeof raw.spec === "object" && raw.spec !== null ? (raw.spec as Record<string, unknown>) : {};
  switch (kind) {
    case "task_merged":
      if (typeof spec.task !== "string" || !TASK_ID_RE.test(spec.task)) {
        errs.push(`criterion ${i}: task_merged needs spec.task`);
      }
      break;
    case "owner_review":
      if (typeof spec.question !== "string" || spec.question.trim() === "") {
        errs.push(`criterion ${i}: owner_review needs spec.question`);
      }
      break;
    case "verify_command":
      // Stricter than the backend on purpose: a blank name can never name an allow-listed verification.
      if (typeof spec.name !== "string" || spec.name.trim() === "") {
        errs.push(`criterion ${i}: verify_command needs spec.name (an allow-listed verification)`);
      }
      break;
    case "artifact": {
      const path = spec.path;
      const relative =
        typeof path === "string" &&
        path.trim() !== "" &&
        !path.includes("..") &&
        !path.startsWith("/") &&
        !path.startsWith("\\") &&
        !/^[A-Za-z]:/.test(path); // reject drive-letter paths (C:\x, C:/x) as well as empty ones
      if (!relative) errs.push(`criterion ${i}: artifact needs a relative spec.path inside the repository`);
      if (spec.sha256 !== undefined && (typeof spec.sha256 !== "string" || !SHA256_RE.test(spec.sha256))) {
        errs.push(`criterion ${i}: sha256 must be 64 hex characters`);
      }
      break;
    }
    default:
      errs.push(`criterion ${i}: unknown kind '${String(kind)}'`);
  }
  return errs;
}

/** Exact ISO-8601 UTC form with an optional fractional second; local times and offsets are not UTC. */
const DEADLINE_RE = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?Z$/;

/**
 * R4H: a deadline must be a real calendar instant in UTC. Compared component by component because
 * `Date.parse` silently rolls over impossible dates such as 2026-02-30.
 */
function deadlineMs(value: unknown): number | null {
  if (typeof value !== "string") return null;
  const match = DEADLINE_RE.exec(value);
  if (match === null) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6]);
  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59) return null;
  const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
  if (day < 1 || day > days) return null;
  return Date.UTC(year, month - 1, day, hour, minute, second);
}

/**
 * R4H: validate an optional `limits` object. Unknown keys are refused like the server (`commands.py`
 * `LIMIT_KEYS`); integer limits are positive and at most `MAX_LIMIT_INTEGER`; `max_wall_hours` is a positive
 * number at most `MAX_WALL_HOURS`; `deadline_utc` is an ISO-8601 UTC timestamp in the future. An absent or empty
 * object is valid. `now` is injectable so the future test is deterministic.
 */
export function validateLimits(limits: unknown, now: Date = new Date()): string[] {
  if (limits === undefined) return [];
  if (limits === null || typeof limits !== "object" || Array.isArray(limits)) {
    return ["limits must be an object"];
  }
  const record = limits as Record<string, unknown>;
  const errs: string[] = [];
  for (const key of Object.keys(record).sort()) {
    if (!(LIMIT_KEYS as readonly string[]).includes(key)) errs.push(`unknown limit '${key}'`);
  }
  const nowMs = now.getTime();
  for (const key of LIMIT_KEYS) {
    if (!Object.prototype.hasOwnProperty.call(record, key)) continue;
    const value = record[key];
    if (key === "deadline_utc") {
      const ms = deadlineMs(value);
      if (ms === null || !(ms > nowMs)) {
        errs.push("deadline_utc must be an ISO-8601 UTC timestamp in the future");
      }
    } else if (key === "max_wall_hours") {
      if (typeof value !== "number" || !Number.isFinite(value) || value <= 0 || value > MAX_WALL_HOURS) {
        errs.push(`max_wall_hours must be a positive number at most ${MAX_WALL_HOURS}`);
      }
    } else if (
      typeof value !== "number" || !Number.isInteger(value) || value <= 0 || value > MAX_LIMIT_INTEGER
    ) {
      errs.push(`${key} must be a positive integer at most 1,000,000`);
    }
  }
  return errs;
}

/**
 * Mirrors commands.validate for `goal_create` plus `_validate_criteria`. Returns human-readable errors; an empty
 * array means the draft is acceptable. Text length is counted in Unicode code points like Python `len`.
 */
export function validateGoalDraft(draft: GoalDraft): string[] {
  const errs: string[] = [];
  const d = (draft ?? {}) as GoalDraft;

  for (const name of ["title", "outcome"] as const) {
    const value = d[name];
    if (typeof value !== "string" || value.trim() === "" || cpLength(value) > MAX_GOAL_TEXT) {
      errs.push(`${name} must be 1..${MAX_GOAL_TEXT} characters`);
    }
  }

  if (!LEVELS.includes(d.level)) {
    errs.push("level must be project, mission, worker or task");
  }

  const criteria = Array.isArray(d.criteria) ? d.criteria : [];
  if (criteria.length === 0) {
    errs.push("a goal needs at least one criterion (completion is evidence-gated, D53)");
  } else if (criteria.length > MAX_CRITERIA) {
    errs.push(`at most ${MAX_CRITERIA} criteria`);
  } else {
    criteria.forEach((criterion, index) => errs.push(...criterionErrors(criterion, index + 1)));
  }

  if (d.priority !== undefined && (!Number.isInteger(d.priority) || d.priority < 0 || d.priority > 1000)) {
    errs.push("priority must be 0..1000");
  }

  if (
    d.depends_on !== undefined &&
    (!Array.isArray(d.depends_on) ||
      !d.depends_on.every((id) => typeof id === "string" && GOAL_ID_RE.test(id)))
  ) {
    errs.push("depends_on must be goal ids");
  }

  if (d.parent !== undefined && (typeof d.parent !== "string" || !GOAL_ID_RE.test(d.parent))) {
    errs.push("parent must be a goal id");
  }

  if (d.mandate !== undefined && !isValidMandate(d.mandate)) {
    errs.push(MANDATE_ERROR);
  }

  // R4H: validate optional limits with the same rules the form uses; the server still refuses unknown keys.
  if (d.limits !== undefined) errs.push(...validateLimits(d.limits));

  return errs;
}

export interface SpecField {
  /** Raw spec key; also the React key and the inspector's `data-spec-key` hook. */
  key: string;
  /** Display label: "Mandate" for the linked mandate, otherwise the key itself. */
  label: string;
  /** Plain display text. Non-string values are JSON and bounded to `MAX_SPEC_VALUE` code points. */
  value: string;
}

function specText(value: unknown): string {
  if (typeof value === "string") return value;
  let text: string;
  try {
    const json = JSON.stringify(value);
    text = json === undefined ? String(value) : json;
  } catch {
    text = String(value);
  }
  return truncateCp(text, MAX_SPEC_VALUE);
}

/**
 * GL7/D87 display helper: the goal's `spec` as labelled plain text. The linked mandate comes first as
 * "Mandate"; every other key follows in sorted order (key -> value). An absent, non-object or empty spec
 * returns []. Values are display text only: the caller must render them as React text, never as HTML or links.
 */
export function specFields(
  goal: Goal | { spec?: Record<string, unknown> | null } | null | undefined,
): SpecField[] {
  const spec = goal && typeof goal === "object" ? (goal as { spec?: unknown }).spec : undefined;
  if (spec === null || typeof spec !== "object" || Array.isArray(spec)) return [];
  const record = spec as Record<string, unknown>;
  const fields: SpecField[] = [];
  if (
    Object.prototype.hasOwnProperty.call(record, "mandate") &&
    record.mandate !== undefined &&
    record.mandate !== null &&
    record.mandate !== ""
  ) {
    fields.push({ key: "mandate", label: "Mandate", value: specText(record.mandate) });
  }
  for (const key of Object.keys(record).filter((name) => name !== "mandate").sort()) {
    fields.push({ key, label: key, value: specText(record[key]) });
  }
  return fields;
}

export interface BudgetField {
  /** Raw limit key; also the React key and the inspector's `data-limit-key` hook. */
  key: string;
  /** Human-readable label from `LIMIT_LABELS` (unknown keys keep the raw key). */
  label: string;
  /** Bounded plain display text; never HTML. */
  value: string;
}

function isPresent(value: unknown): boolean {
  return value !== undefined && value !== null && value !== "";
}

/** R4H: unlike `specFields` (which leaves strings untouched), budget values are always bounded, including strings. */
function boundedText(value: unknown): string {
  return truncateCp(typeof value === "string" ? value : specText(value), MAX_SPEC_VALUE);
}

/**
 * R4H: the goal's `limits` as labelled display text, in `LIMIT_KEYS` order, followed by any unknown key that a
 * store somehow contains (sorted by key). An absent, non-object or empty `limits` returns []. Values are display
 * text only: the caller must render them as React text, never as HTML or links.
 */
export function limitFields(
  goal: Goal | { limits?: Record<string, unknown> | null } | null | undefined,
): BudgetField[] {
  const limits = goal && typeof goal === "object" ? (goal as { limits?: unknown }).limits : undefined;
  if (limits === null || typeof limits !== "object" || Array.isArray(limits)) return [];
  const record = limits as Record<string, unknown>;
  const fields: BudgetField[] = [];
  const known = new Set<string>(LIMIT_KEYS);
  for (const key of LIMIT_KEYS) {
    if (Object.prototype.hasOwnProperty.call(record, key) && isPresent(record[key])) {
      fields.push({ key, label: LIMIT_LABELS[key], value: boundedText(record[key]) });
    }
  }
  for (const key of Object.keys(record).filter((name) => !known.has(name)).sort()) {
    if (isPresent(record[key])) fields.push({ key, label: key, value: boundedText(record[key]) });
  }
  return fields;
}

export const USAGE_FIELDS: { key: keyof GoalUsage; label: string }[] = [
  { key: "continuations_used", label: "Continuations used" },
  { key: "continuation_cooldown_s", label: "Continuation cooldown (s)" },
  { key: "no_progress_limit", label: "No-progress limit" },
  { key: "no_progress_streak", label: "No-progress streak" },
  { key: "next_eligible_utc", label: "Next eligible (UTC)" },
];

export interface UsageField {
  /** Raw optional field name; also the React key and the inspector's `data-usage-key` hook. */
  key: keyof GoalUsage;
  label: string;
  /** Bounded display text, or null when the API did not report the field. */
  value: string | null;
}

/**
 * R4H: consumption fields read defensively from an optional goal payload. The current API does not send them, so
 * every value is null and the inspector says "not reported by the API". A value is never derived or guessed: a
 * present value is rendered as bounded plain text. `0` and `false` count as present.
 */
export function usageFields(
  goal: Goal | GoalUsage | Record<string, unknown> | null | undefined,
): UsageField[] {
  const record =
    goal && typeof goal === "object" ? (goal as Record<string, unknown>) : ({} as Record<string, unknown>);
  return USAGE_FIELDS.map(({ key, label }) => ({
    key,
    label,
    value: isPresent(record[key]) ? boundedText(record[key]) : null,
  }));
}

export function goalProgress(goal: Goal): GoalProgress {
  const criteria = Array.isArray(goal?.criteria) ? goal.criteria : [];
  let satisfied = 0;
  let stale = 0;
  let failed = 0;
  for (const criterion of criteria) {
    if (criterion.state === "satisfied") satisfied += 1;
    else if (criterion.state === "stale") stale += 1;
    else if (criterion.state === "failed") failed += 1;
  }
  return { satisfied, total: criteria.length, stale, failed };
}

export function progressText(goal: Goal): string {
  const progress = goalProgress(goal);
  const noun = progress.total === 1 ? "criterion" : "criteria";
  return `${progress.satisfied} of ${progress.total} ${noun} satisfied`;
}

/** R1B: the compact tree form, e.g. "2/3 criteria". Satisfied (met) over total, never a percentage. */
export function criteriaProgressText(goal: Goal): string {
  const progress = goalProgress(goal);
  return `${progress.satisfied}/${progress.total} criteria`;
}

function compareGoals(a: Goal, b: Goal): number {
  if (a.priority !== b.priority) return b.priority - a.priority; // higher priority first
  const ca = a.created_utc ?? "";
  const cb = b.created_utc ?? "";
  if (ca < cb) return -1;
  if (ca > cb) return 1;
  return a.goal_id < b.goal_id ? -1 : a.goal_id > b.goal_id ? 1 : 0;
}

/**
 * Nest goals by `parent_id`. A goal whose parent is missing (or is itself) is a root. Order is stable:
 * priority descending, then created_utc ascending, then id ascending, at every level. Cycles are broken
 * deterministically so every goal still appears exactly once.
 */
export function goalTree(goals: Goal[]): GoalNode[] {
  const unique: Goal[] = [];
  const byId = new Map<string, Goal>();
  for (const goal of Array.isArray(goals) ? goals : []) {
    if (!goal || typeof goal.goal_id !== "string" || byId.has(goal.goal_id)) continue;
    byId.set(goal.goal_id, goal);
    unique.push(goal);
  }

  const parentOf = (goal: Goal): string | null => {
    const parent = goal.parent_id;
    if (typeof parent !== "string" || parent === "" || parent === goal.goal_id) return null;
    return byId.has(parent) ? parent : null;
  };

  // Cut one edge per cycle. The smallest id in a cycle is rooted, which is deterministic and keeps every
  // node attached at most once.
  const broken = new Set<string>();
  for (const start of [...byId.keys()].sort()) {
    if (broken.has(start)) continue;
    const path: string[] = [];
    const at = new Map<string, number>();
    let current: string | null = start;
    while (current) {
      if (at.has(current)) {
        const cycle = path.slice(at.get(current)).sort();
        if (cycle.length > 0) broken.add(cycle[0]);
        break;
      }
      if (broken.has(current)) break;
      at.set(current, path.length);
      path.push(current);
      current = parentOf(byId.get(current)!);
    }
  }

  const nodes = new Map<string, GoalNode>();
  for (const goal of unique) nodes.set(goal.goal_id, { goal, children: [] });
  const roots: GoalNode[] = [];
  for (const goal of unique) {
    const node = nodes.get(goal.goal_id)!;
    const parent = broken.has(goal.goal_id) ? null : parentOf(goal);
    if (parent && nodes.has(parent)) nodes.get(parent)!.children.push(node);
    else roots.push(node);
  }

  const sortNodes = (list: GoalNode[]) => list.sort((a, b) => compareGoals(a.goal, b.goal));
  sortNodes(roots);
  for (const node of nodes.values()) sortNodes(node.children);
  return roots;
}

/**
 * R1B: adapt the server-built, bounded tree to the inspector's `GoalNode` shape (full `Goal` for the criteria and
 * action UI). The server decides nesting, order and truncation; `goals` supplies the detail. Returns null when a
 * tree node has no matching goal (a concurrent write or a partial read), so the caller can fall back to
 * `goalTree(goals)` rather than render a misleading partial hierarchy.
 */
export function goalNodesFromServerTree(tree: GoalTreeNode[], goals: Goal[]): GoalNode[] | null {
  const byId = new Map<string, Goal>();
  for (const goal of Array.isArray(goals) ? goals : []) {
    if (goal && typeof goal.goal_id === "string") byId.set(goal.goal_id, goal);
  }
  let complete = true;
  const convert = (nodes: GoalTreeNode[]): GoalNode[] => {
    const out: GoalNode[] = [];
    for (const node of Array.isArray(nodes) ? nodes : []) {
      const goal = node && typeof node.goal_id === "string" ? byId.get(node.goal_id) : undefined;
      if (!goal) {
        complete = false;
        continue;
      }
      out.push({ goal, children: convert(Array.isArray(node.children) ? node.children : []) });
    }
    return out;
  };
  const roots = convert(tree);
  return complete ? roots : null;
}

/** Tone name for existing `tone-*` classes. Unknown states never look like success. */
export function stateTone(state: GoalState | CriterionState): GoalTone {
  switch (state) {
    case "complete":
    case "satisfied":
      return "emerald";
    case "blocked":
    case "failed":
      return "rose";
    case "paused":
    case "stale":
      return "amber";
    case "active":
    case "pending":
      return "blue";
    case "cancelled":
      return "faint";
    default:
      return "faint";
  }
}

function plainText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/**
 * Notifications for live `goal.state` events. Only `complete` and `blocked` produce one; malformed payloads are
 * ignored. Text is plain, untrusted data (the caller must render it as text).
 */
export function goalEventsToNotifications(events: DccEvent[]): GoalNotification[] {
  const notifications: GoalNotification[] = [];
  for (const event of Array.isArray(events) ? events : []) {
    if (!event || event.kind !== "goal.state") continue;
    const payload =
      typeof event.payload === "object" && event.payload !== null
        ? (event.payload as Record<string, unknown>)
        : null;
    if (!payload) continue;
    const state = payload.state;
    const goalId = payload.goal_id;
    if (typeof goalId !== "string") continue;
    if (state === "complete") {
      notifications.push({ goalId, kind: "complete", text: `Goal ${goalId} complete`, seq: event.seq });
    } else if (state === "blocked") {
      const reason = typeof payload.reason === "string" ? truncateCp(payload.reason, MAX_REASON) : "";
      const text = reason !== "" ? `Goal ${goalId} blocked: ${reason}` : `Goal ${goalId} blocked`;
      notifications.push({ goalId, kind: "blocked", text, seq: event.seq });
    }
  }
  notifications.sort((a, b) => a.seq - b.seq);
  return notifications;
}

function criterionPlain(criterion: CriterionSpec): string {
  const raw = criterion as unknown as { kind?: unknown; spec?: unknown };
  const spec =
    raw && typeof raw.spec === "object" && raw.spec !== null ? (raw.spec as Record<string, unknown>) : {};
  switch (raw?.kind) {
    case "task_merged":
      return `task ${plainText(spec.task)} merged`;
    case "artifact": {
      const sha = typeof spec.sha256 === "string" && spec.sha256 !== "" ? ` (sha256 ${spec.sha256})` : "";
      return `artifact ${plainText(spec.path)}${sha}`;
    }
    case "verify_command":
      return `verification ${plainText(spec.name)} passes`;
    case "owner_review":
      return `owner review: ${plainText(spec.question)}`;
    default:
      return "criterion";
  }
}

/**
 * The mission text sent to the principal after a goal is created. It restates the goal, its outcome and every
 * criterion in plain words, and states explicitly that completion belongs to NEXUS's evidence gate. Capped at
 * 20000 code points by truncating the outcome and then the criteria text.
 */
export function missionTextForGoal(goal: {
  goal_id: string;
  title: string;
  outcome: string;
  criteria: CriterionSpec[];
}): string {
  const id = truncateCp(plainText(goal?.goal_id), MAX_MISSION_ID);
  const title = truncateCp(plainText(goal?.title), MAX_MISSION_TITLE);
  let outcome = plainText(goal?.outcome);
  const criteria = Array.isArray(goal?.criteria) ? goal.criteria : [];

  const header = `Work toward goal ${id} ("${title}").`;
  const outcomeHeading = "\n\nOutcome:\n";
  const criteriaHeading = "\n\nCriteria (each must be satisfied by evidence):\n";
  const tail =
    "\n\nCompletion is decided by NEXUS's evidence gate, not by the principal. Do not mark the goal or any " +
    "criterion complete; report progress and the evidence you produced.";

  const fixed = cpLength(header) + cpLength(outcomeHeading) + cpLength(criteriaHeading) + cpLength(tail);
  const available = Math.max(0, MAX_MISSION_TEXT - fixed);

  let criteriaText = criteria.map((c, i) => `${i + 1}. ${criterionPlain(c)}`).join("\n");
  if (cpLength(criteriaText) > available) {
    // Keep a quarter of the remaining space for a shortened outcome so it is never silently dropped.
    const keepOutcome = Math.min(cpLength(outcome), Math.floor(available / 4));
    criteriaText = truncateCp(criteriaText, Math.max(0, available - keepOutcome));
    outcome = truncateCp(outcome, keepOutcome);
  } else {
    outcome = truncateCp(outcome, available - cpLength(criteriaText));
  }

  return `${header}${outcomeHeading}${outcome}${criteriaHeading}${criteriaText}${tail}`;
}

export function planApprovalText(messageId: string): string {
  return `Approved: execute the plan you proposed in ${messageId} as a mission.`;
}
