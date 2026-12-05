// Goal creation form (mission G4, task G4B; DECISIONS D53, D60).
//
// A pure form: it validates a draft with `validateGoalDraft`, renders the criteria builder and calls
// `onSubmit(draft)` once with a clean `GoalDraft`. It never generates a goal id and never submits a command itself;
// the caller (G4C) owns `goal_create` after this returns.

import { useRef, useState } from "react";
import type { JSX } from "react";
import type { CriterionKind, CriterionSpec, GoalLevel, TaskView } from "../api/types";
import { validateGoalDraft, type GoalDraft } from "./model";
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

function buildDraft(title: string, outcome: string, level: GoalLevel, priority: string, rows: Row[]): GoalDraft {
  const draft: GoalDraft = { title, outcome, level, criteria: rows.map(rowSpec) };
  const raw = priority.trim();
  if (raw !== "") draft.priority = Number(raw);
  return draft;
}

export function GoalForm(props: {
  tasks: TaskView[];
  onSubmit: (draft: GoalDraft) => Promise<void> | void;
  busy?: boolean;
}): JSX.Element {
  const { tasks, onSubmit, busy = false } = props;

  const [title, setTitle] = useState("");
  const [outcome, setOutcome] = useState("");
  const [level, setLevel] = useState<GoalLevel>("mission");
  const [priority, setPriority] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const nextKey = useRef(1);
  const inFlight = useRef(false);

  const draft = buildDraft(title, outcome, level, priority, rows);
  const errors = validateGoalDraft(draft);

  const addRow = () => {
    setRows((prev) => [...prev, newRow(nextKey.current++)]);
  };

  const removeRow = (key: number) => {
    setRows((prev) => prev.filter((row) => row.key !== key));
  };

  const updateRow = (key: number, patch: Partial<Row>) => {
    setRows((prev) => prev.map((row) => (row.key === key ? { ...row, ...patch } : row)));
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
      setPriority("");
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
          <select value={level} onChange={(event) => setLevel(event.currentTarget.value as GoalLevel)}>
            {LEVELS.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label className="gf-field gf-field-narrow">
          <span>Priority (optional)</span>
          <input type="number" min={0} max={1000} step={1} value={priority}
                 onChange={(event) => setPriority(event.currentTarget.value)} />
        </label>
      </div>

      <label className="gf-field">
        <span>Outcome</span>
        <textarea rows={3} value={outcome} onChange={(event) => setOutcome(event.currentTarget.value)} />
      </label>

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
      {!(title === "" && outcome === "" && rows.length === 0) && errors.length > 0 && (
        <ul className="gf-errors" aria-label="Goal form errors">
          {errors.map((message, index) => <li key={`${index}-${message}`}>{message}</li>)}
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
