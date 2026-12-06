// Goal creation form (mission G4, task G4B; DECISIONS D53, D60).
//
// A pure form: it validates a draft with `validateGoalDraft`, renders the criteria builder and calls
// `onSubmit(draft)` once with a clean `GoalDraft`. It never generates a goal id and never submits a command itself;
// the caller (G4C) owns `goal_create` after this returns.

import { useRef, useState } from "react";
import type { JSX } from "react";
import type { CriterionKind, CriterionSpec, Goal, GoalLevel, TaskView } from "../api/types";
import {
  isValidMandate,
  LIMIT_KEYS,
  LIMIT_LABELS,
  MAX_LIMIT_INTEGER,
  MAX_WALL_HOURS,
  MANDATE_ERROR,
  validateGoalDraft,
  type GoalDraft,
  type GoalLimits,
  type LimitKey,
} from "./model";
import "./GoalInspector.css";

interface Row {
  key: number;
  kind: CriterionKind;
  task: string;
  path: string;
  sha256: string;
  name: string;
  question: string;
}

const LEVELS: GoalLevel[] = ["project", "mission", "worker", "task"];
const KINDS: { value: CriterionKind; label: string }[] = [
  { value: "task_merged", label: "Task merged" },
  { value: "artifact", label: "Artifact" },
  { value: "verify_command", label: "Verification command" },
  { value: "owner_review", label: "Owner review" },
];

function errorText(err: unknown): string {
  if (err instanceof Error) return err.message;
  return String(err);
}

function newRow(key: number): Row {
  return { key, kind: "task_merged", task: "", path: "", sha256: "", name: "", question: "" };
}

/** R4H: every accepted limit key has one optional text input; empty means "not set". */
type LimitInputs = Record<LimitKey, string>;

function emptyLimitInputs(): LimitInputs {
  return {
    max_continuations: "",
    max_activations: "",
    max_worker_runs: "",
    max_tokens: "",
    max_wall_hours: "",
    deadline_utc: "",
    max_correction_cycles: "",
  };
}

/** Numeric limit fields rendered as `<input type="number">`; `deadline_utc` is a separate timestamp input. */
const NUMERIC_LIMIT_KEYS: Exclude<LimitKey, "deadline_utc">[] = [
  "max_continuations",
  "max_activations",
  "max_worker_runs",
  "max_tokens",
  "max_wall_hours",
  "max_correction_cycles",
];

/**
 * R4H: build `goal_create.limits` from the inputs. Empty fields are omitted, so an all-empty form produces no
 * `limits` key at all. Values are parsed but not validated here: `validateGoalDraft` owns the rules and blocking.
 */
function buildLimits(inputs: LimitInputs): GoalLimits | undefined {
  const limits: Record<string, number | string> = {};
  for (const key of LIMIT_KEYS) {
    const raw = inputs[key].trim();
    if (raw === "") continue;
    limits[key] = key === "deadline_utc" ? raw : Number(raw);
  }
  return Object.keys(limits).length > 0 ? (limits as unknown as GoalLimits) : undefined;
}

function rowSpec(row: Row): CriterionSpec {
  switch (row.kind) {
    case "task_merged":
      return { kind: "task_merged", spec: { task: row.task.trim() } };
    case "artifact": {
      const spec: { path: string; sha256?: string } = { path: row.path.trim() };
      const sha = row.sha256.trim();
      if (sha !== "") spec.sha256 = sha;
      return { kind: "artifact", spec };
    }
    case "verify_command":
      return { kind: "verify_command", spec: { name: row.name.trim() } };
    case "owner_review":
      return { kind: "owner_review", spec: { question: row.question.trim() } };
  }
}

function buildDraft(title: string, outcome: string, level: GoalLevel, priority: string, parent: string,
                    mandate: string, limits: LimitInputs, rows: Row[]): GoalDraft {
  const draft: GoalDraft = { title, outcome, level, criteria: rows.map(rowSpec) };
  const raw = priority.trim();
  if (raw !== "") draft.priority = Number(raw);
  if (parent !== "") draft.parent = parent;
  if (mandate !== "") draft.mandate = mandate;
  const parsedLimits = buildLimits(limits);
  if (parsedLimits !== undefined) draft.limits = parsedLimits;
  return draft;
}

/** R1B: only a goal whose level is strictly higher (earlier in LEVELS) may be a parent, never itself or a peer. */
function parentOptions(goals: Goal[], level: GoalLevel): Goal[] {
  const selected = LEVELS.indexOf(level);
  if (selected <= 0) return [];
  const seen = new Set<string>();
  const out: Goal[] = [];
  for (const goal of Array.isArray(goals) ? goals : []) {
    if (!goal || typeof goal.goal_id !== "string" || seen.has(goal.goal_id)) continue;
    seen.add(goal.goal_id);
    const index = LEVELS.indexOf(goal.level);
    if (index >= 0 && index < selected) out.push(goal);
  }
  return out;
}

export function GoalForm(props: {
  tasks: TaskView[];
  /** Existing goals the new goal may sit under (R1B). Omitted by callers that do not offer hierarchy yet. */
  goals?: Goal[];
  onSubmit: (draft: GoalDraft) => Promise<void> | void;
  busy?: boolean;
}): JSX.Element {
  const { tasks, goals = [], onSubmit, busy = false } = props;

  const [title, setTitle] = useState("");
  const [outcome, setOutcome] = useState("");
  const [level, setLevel] = useState<GoalLevel>("mission");
  const [parent, setParent] = useState("");
  const [mandate, setMandate] = useState("");
  const [priority, setPriority] = useState("");
  const [limitInputs, setLimitInputs] = useState<LimitInputs>(emptyLimitInputs);
  const [rows, setRows] = useState<Row[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const nextKey = useRef(1);
  const inFlight = useRef(false);

  const options = parentOptions(goals, level);
  const draft = buildDraft(title, outcome, level, priority, parent, mandate, limitInputs, rows);
  const errors = validateGoalDraft(draft);
  // The mandate problem is shown inline beside its input; keep it out of the general error list so it is not
  // printed twice. `errors` still blocks submission, and an empty mandate is not an error (not linked).
  const mandateInvalid = mandate !== "" && !isValidMandate(mandate);
  const formErrors = errors.filter((message) => message !== MANDATE_ERROR);
  const limitsEmpty = LIMIT_KEYS.every((key) => limitInputs[key].trim() === "");

  const changeLevel = (next: GoalLevel) => {
    setLevel(next);
    // Re-filter: a parent that is no longer strictly higher must not survive a level change.
    if (parent !== "" && !parentOptions(goals, next).some((goal) => goal.goal_id === parent)) {
      setParent("");
    }
  };

  const addRow = () => {
    setRows((prev) => [...prev, newRow(nextKey.current++)]);
  };

  const removeRow = (key: number) => {
    setRows((prev) => prev.filter((row) => row.key !== key));
  };

  const updateRow = (key: number, patch: Partial<Row>) => {
    setRows((prev) => prev.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  };

  const updateLimit = (key: LimitKey, value: string) => {
    setLimitInputs((prev) => ({ ...prev, [key]: value }));
  };

  const submit = async () => {
    if (inFlight.current || busy || submitting || errors.length > 0) return;
    inFlight.current = true;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await onSubmit(draft);
      // Reset only after a successful (non-throwing) submit; a failure keeps every input so it can be retried.
      setTitle("");
      setOutcome("");
      setLevel("mission");
      setParent("");
      setMandate("");
      setPriority("");
      setLimitInputs(emptyLimitInputs());
      setRows([]);
    } catch (err) {
      setSubmitError(errorText(err));
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  return (
    <form className="gf" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
      <div className="gf-row">
        <label className="gf-field">
          <span>Title</span>
          <input id="gf-title" value={title} onChange={(event) => setTitle(event.currentTarget.value)} />
        </label>
        <label className="gf-field gf-field-narrow">
          <span>Level</span>
          <select value={level} onChange={(event) => changeLevel(event.currentTarget.value as GoalLevel)}>
            {LEVELS.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label className="gf-field gf-field-narrow">
          <span>Parent goal (optional)</span>
          <select aria-label="Parent goal" value={parent} disabled={options.length === 0}
                  onChange={(event) => setParent(event.currentTarget.value)}>
            <option value="">No parent</option>
            {options.map((goal) => (
              <option key={goal.goal_id} value={goal.goal_id}>
                {goal.level}: {goal.goal_id} — {goal.title}
              </option>
            ))}
          </select>
        </label>
        <label className="gf-field gf-field-narrow">
          <span>Priority (optional)</span>
          <input type="number" min={0} max={1000} step={1} value={priority}
                 onChange={(event) => setPriority(event.currentTarget.value)} />
        </label>
        <label className="gf-field gf-field-narrow">
          <span>Mandate (optional)</span>
          <input aria-label="Mandate" value={mandate} placeholder="PERSIST"
                 aria-invalid={mandateInvalid}
                 aria-describedby={mandateInvalid ? "gf-mandate-error" : undefined}
                 onChange={(event) => setMandate(event.currentTarget.value)} />
          {mandateInvalid && (
            <small className="gf-hint gf-field-error" id="gf-mandate-error">{MANDATE_ERROR}</small>
          )}
        </label>
      </div>

      <label className="gf-field">
        <span>Outcome</span>
        <textarea rows={3} value={outcome} onChange={(event) => setOutcome(event.currentTarget.value)} />
      </label>

      {/* R4H: optional budgets. Empty fields are omitted from `limits`; the server still owns enforcement. */}
      <fieldset className="gf-limits">
        <legend>Budget and limits (optional)</legend>
        <div className="gf-row">
          {NUMERIC_LIMIT_KEYS.map((key) => (
            <label className="gf-field gf-field-narrow" key={key}>
              <span>{LIMIT_LABELS[key]}</span>
              <input
                aria-label={LIMIT_LABELS[key]}
                type="number"
                min={key === "max_wall_hours" ? undefined : 1}
                max={key === "max_wall_hours" ? MAX_WALL_HOURS : MAX_LIMIT_INTEGER}
                step={key === "max_wall_hours" ? "any" : 1}
                value={limitInputs[key]}
                onChange={(event) => updateLimit(key, event.currentTarget.value)}
              />
            </label>
          ))}
          <label className="gf-field">
            <span>{LIMIT_LABELS.deadline_utc}</span>
            <input
              aria-label={LIMIT_LABELS.deadline_utc}
              value={limitInputs.deadline_utc}
              placeholder="2026-12-31T23:59:59Z"
              onChange={(event) => updateLimit("deadline_utc", event.currentTarget.value)}
            />
            <small className="gf-hint">ISO-8601 UTC, in the future</small>
          </label>
        </div>
      </fieldset>

      <div className="gf-criteria-head">
        <h3 className="gf-section-title">Criteria</h3>
        <button type="button" className="btn" onClick={addRow}>Add criterion</button>
      </div>

      {rows.length === 0 ? (
        <p className="gf-hint">A goal needs at least one evidence criterion.</p>
      ) : (
        <ol className="gf-criteria">
          {rows.map((row, index) => {
            const n = index + 1;
            return (
              <li className="gf-criterion" key={row.key}>
                <div className="gf-criterion-head">
                  <label className="gf-field gf-field-narrow">
                    <span>Kind</span>
                    <select aria-label={`Criterion ${n} kind`} value={row.kind}
                            onChange={(event) => updateRow(row.key, { kind: event.currentTarget.value as CriterionKind })}>
                      {KINDS.map((kind) => <option key={kind.value} value={kind.value}>{kind.label}</option>)}
                    </select>
                  </label>
                  <button type="button" className="btn ghost gf-remove"
                          aria-label={`Remove criterion ${n}`}
                          onClick={() => removeRow(row.key)}>Remove</button>
                </div>

                {row.kind === "task_merged" && (
                  <label className="gf-field">
                    <span>Task</span>
                    <select aria-label={`Criterion ${n} task`} value={row.task}
                            onChange={(event) => updateRow(row.key, { task: event.currentTarget.value })}>
                      <option value="">Select a task…</option>
                      {tasks.map((task) => <option key={task.id} value={task.id}>{task.id}</option>)}
                    </select>
                  </label>
                )}

                {row.kind === "artifact" && (
                  <div className="gf-row">
                    <label className="gf-field">
                      <span>Path</span>
                      <input aria-label={`Criterion ${n} path`} value={row.path}
                             placeholder="relative/path/in/repo"
                             onChange={(event) => updateRow(row.key, { path: event.currentTarget.value })} />
                    </label>
                    <label className="gf-field">
                      <span>SHA-256 (optional)</span>
                      <input aria-label={`Criterion ${n} sha256`} value={row.sha256}
                             onChange={(event) => updateRow(row.key, { sha256: event.currentTarget.value })} />
                    </label>
                  </div>
                )}

                {row.kind === "verify_command" && (
                  <label className="gf-field">
                    <span>Verification name</span>
                    <input aria-label={`Criterion ${n} verification name`} value={row.name}
                           onChange={(event) => updateRow(row.key, { name: event.currentTarget.value })} />
                    <small className="gf-hint">Must be a verification in the owner's allow-list (Settings)</small>
                  </label>
                )}

                {row.kind === "owner_review" && (
                  <label className="gf-field">
                    <span>Question</span>
                    <input aria-label={`Criterion ${n} question`} value={row.question}
                           onChange={(event) => updateRow(row.key, { question: event.currentTarget.value })} />
                  </label>
                )}
              </li>
            );
          })}
        </ol>
      )}

      {/* A pristine form is not an error (native check): Submit is simply disabled until the draft is valid. */}
      {!(title === "" && outcome === "" && rows.length === 0 && limitsEmpty) && formErrors.length > 0 && (
        <ul className="gf-errors" aria-label="Goal form errors">
          {formErrors.map((message, index) => <li key={`${index}-${message}`}>{message}</li>)}
        </ul>
      )}

      {submitError !== null && <p role="alert" className="error gf-submit-error">{submitError}</p>}

      <div className="gf-actions">
        <button type="submit" className="btn primary" disabled={errors.length > 0 || busy || submitting}>
          Create goal
        </button>
      </div>
    </form>
  );
}
