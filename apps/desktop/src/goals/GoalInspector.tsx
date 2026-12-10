// Persistent goal inspector (mission G4, task G4B; DECISIONS D53, D60).
//
// Read-only presentation of `Bridge.goals` plus the small set of owner commands that act on a goal. Every string
// that comes from the store (titles, outcomes, blocked reasons, criterion specs and evidence, including
// `output_tail`) is untrusted display data and is rendered as React text only. A submit means "accepted by NEXUS",
// never "done": completion is decided by the supervisor's evidence gate, and this view offers no completion control.

import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, Goal, GoalCriterion, GoalState, GoalsInfo, GoalTreeInfo, TaskView } from "../api/types";
import {
  criteriaProgressText,
  goalNodesFromServerTree,
  goalTree,
  limitFields,
  specFields,
  stateTone,
  usageFields,
  type GoalNode,
} from "./model";
import "./GoalInspector.css";

const POLL_MS = 5_000;
const PENDING_MS = 30_000;
const MAX_EDIT_TEXT = 4000;

const PENDING_TEXT = "Accepted by NEXUS — waiting for the supervisor";
const NO_PROJECT_TEXT = "Select a project to inspect goals.";
const PRE_V4_TEXT = "This project's store predates goals; goals are not available yet.";
/** H2: with automatic activation off the supervisor cannot continue goals; saved is not worked on. */
const AUTOMATION_OFF_TEXT = "Goals are saved but will not be worked on automatically while continuation is off "
  + "(Settings → Runtime).";

type View =
  | { kind: "none" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; info: GoalsInfo };

interface PendingMark {
  version: number;
  state: GoalState;
  updated_utc: string;
}

interface EditDraft {
  goalId: string;
  title: string;
  outcome: string;
  priority: string;
  originalTitle: string;
  originalOutcome: string;
  originalPriority: string;
}

/** Compatible with the command arguments the backend expects (`goal_edit` carries only changed fields). */
function errorText(err: unknown): string {
  if (err instanceof Error) return err.message;
  return String(err);
}

function textLength(value: string): number {
  return Array.from(value).length;
}

function asText(value: unknown): string {
  if (value === null || value === undefined) return "unknown";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function isTerminal(goal: Goal): boolean {
  return goal.state === "complete" || goal.state === "cancelled";
}

function titleOf(goal: Goal): string {
  return typeof goal.title === "string" && goal.title.trim() !== "" ? goal.title : "unknown";
}

const EVIDENCE_FIELDS: Record<string, string[]> = {
  task_merged: ["task", "check", "state_seen"],
  artifact: ["path", "base", "sha256", "check"],
  verify_command: ["name", "exit_code", "duration_s", "check"],
};

function specPlain(criterion: GoalCriterion): string {
  const spec = criterion.spec ?? {};
  switch (criterion.kind) {
    case "task_merged":
      return `Task ${asText(spec.task)} merged`;
    case "artifact": {
      const sha = typeof spec.sha256 === "string" && spec.sha256 !== "" ? ` (sha256 ${spec.sha256})` : "";
      return `Artifact ${asText(spec.path)}${sha}`;
    }
    case "verify_command":
      return `Verification ${asText(spec.name)} passes`;
    case "owner_review":
      return asText(spec.question);
    default:
      return "Criterion";
  }
}

/** Supervisor-measured evidence. `output_tail` is untrusted and stays collapsed inside a `<details>` as text. */
function Evidence({ criterion }: { criterion: GoalCriterion }) {
  const evidence = criterion.evidence;
  if (evidence === null || typeof evidence !== "object" || Array.isArray(evidence)) {
    return <p className="gi-evidence-none">No evidence yet</p>;
  }
  const record = evidence as Record<string, unknown>;
  const known = EVIDENCE_FIELDS[criterion.kind] ?? [];
  const hasOutput = criterion.kind === "verify_command"
    && Object.prototype.hasOwnProperty.call(record, "output_tail");
  const extras = Object.keys(record).filter((key) => !known.includes(key) && !(hasOutput && key === "output_tail"));
  const rows: [string, unknown][] = [
    ...known.map((key) => [key, record[key]] as [string, unknown]),
    ...extras.map((key) => [key, record[key]] as [string, unknown]),
  ];

  return (
    <div className="gi-evidence">
      <dl className="gi-evidence-list">
        {rows.map(([key, value]) => (
          <div className="gi-evidence-row" key={key}>
            <dt>{key}</dt>
            <dd className="mono">{asText(value)}</dd>
          </div>
        ))}
      </dl>
      {hasOutput && (
        <details className="gi-output">
          <summary>Output (untrusted output)</summary>
          {/* Untrusted output, rendered as text: never as HTML. */}
          <pre className="gi-output-text">{asText(record.output_tail)}</pre>
        </details>
      )}
    </div>
  );
}

/**
 * R4H: "Budget and limits". Limits are shown as labelled text only for keys the goal actually carries. Consumption
 * fields (continuations used, cooldown, no-progress limit/streak, next eligible time) are optional API fields: a
 * missing value is stated as "not reported by the API" rather than guessed.
 */
function Budget({ goal }: { goal: Goal }) {
  const limits = limitFields(goal);
  const usage = usageFields(goal);
  return (
    <section className="gi-budget" aria-label={`Budget and limits for ${titleOf(goal)}`}>
      <h4 className="gi-budget-title">Budget and limits</h4>
      {limits.length === 0 ? (
        <p className="gi-budget-empty">No limits set</p>
      ) : (
        <dl className="gi-budget-list">
          {limits.map((field) => (
            <div className="gi-budget-row" key={field.key} data-limit-key={field.key}>
              <dt>{field.label}</dt>
              <dd className="mono">{field.value}</dd>
            </div>
          ))}
        </dl>
      )}
      <dl className="gi-budget-list gi-budget-usage" aria-label={`Consumption for ${titleOf(goal)}`}>
        {usage.map((field) => (
          <div className="gi-budget-row" key={field.key} data-usage-key={field.key}>
            <dt>{field.label}</dt>
            <dd className={field.value === null ? "gi-budget-none" : "mono"}>
              {field.value === null ? "not reported by the API" : field.value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function GoalInspector(props: {
  bridge: Bridge;
  projectId: string | null;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
  tasks: TaskView[];
  /** H2: the project's automatic principal setting; `undefined`/`null` is unknown and shows no claim. */
  autoPrincipal?: boolean | null;
}): JSX.Element {
  const { bridge, projectId, submit, tasks, autoPrincipal } = props;

  const [view, setView] = useState<View>({ kind: projectId === null ? "none" : "loading" });
  const [serverTree, setServerTree] = useState<GoalTreeInfo | null>(null);
  const [generation, setGeneration] = useState(0);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [pending, setPending] = useState<Record<string, PendingMark>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [pauseReasons, setPauseReasons] = useState<Record<string, string>>({});
  const [actionErrors, setActionErrors] = useState<Record<string, string>>({});
  const [cancelGoalId, setCancelGoalId] = useState<string | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [editDraft, setEditDraft] = useState<EditDraft | null>(null);
  const [busyGoal, setBusyGoal] = useState<string | null>(null);

  const inFlight = useRef(false);
  const pendingTimers = useRef(new Map<string, ReturnType<typeof setTimeout>>());

  const taskState = useMemo(() => {
    const map = new Map<string, string>();
    for (const task of Array.isArray(tasks) ? tasks : []) {
      if (task && typeof task.id === "string") map.set(task.id, task.state);
    }
    return map;
  }, [tasks]);

  // Clear per-project UI state and pending timers whenever the selected project changes (and on unmount).
  useEffect(() => {
    setCollapsed({});
    setPending({});
    setReviewNotes({});
    setPauseReasons({});
    setActionErrors({});
    setCancelGoalId(null);
    setCancelReason("");
    setEditDraft(null);
    setServerTree(null);
    for (const timer of pendingTimers.current.values()) clearTimeout(timer);
    pendingTimers.current.clear();
  }, [projectId]);

  useEffect(() => {
    return () => {
      for (const timer of pendingTimers.current.values()) clearTimeout(timer);
      pendingTimers.current.clear();
    };
  }, []);

  // Load and poll goals every 5 s while mounted. A project change or Retry starts a fresh load.
  useEffect(() => {
    if (projectId === null) {
      setView({ kind: "none" });
      return;
    }
    let cancelled = false;
    setView({ kind: "loading" });

    const load = async () => {
      try {
        // R1B: the server builds the bounded, cycle-safe hierarchy; goals() still supplies criteria and actions.
        const [info, tree] = await Promise.all([
          bridge.goals(projectId),
          bridge.goalTree(projectId).catch(() => null),
        ]);
        if (cancelled) return;
        setView({ kind: "ready", info });
        setServerTree(tree);
        const known = Array.isArray(info.goals) ? info.goals : [];
        // A pending line ends as soon as the supervisor's next write shows up (or after PENDING_MS).
        setPending((prev) => {
          let changed = false;
          const next = { ...prev };
          for (const id of Object.keys(prev)) {
            const goal = known.find((candidate) => candidate.goal_id === id);
            const mark = prev[id];
            if (!goal || goal.version !== mark.version || goal.state !== mark.state
                || goal.updated_utc !== mark.updated_utc) {
              delete next[id];
              changed = true;
              const timer = pendingTimers.current.get(id);
              if (timer) {
                clearTimeout(timer);
                pendingTimers.current.delete(id);
              }
            }
          }
          return changed ? next : prev;
        });
      } catch (err) {
        if (!cancelled) setView({ kind: "error", message: errorText(err) });
      }
    };

    void load();
    const timer = setInterval(() => { void load(); }, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [bridge, projectId, generation]);

  const markPending = (goal: Goal) => {
    const existing = pendingTimers.current.get(goal.goal_id);
    if (existing) clearTimeout(existing);
    const timer = setTimeout(() => {
      pendingTimers.current.delete(goal.goal_id);
      setPending((prev) => {
        if (!(goal.goal_id in prev)) return prev;
        const next = { ...prev };
        delete next[goal.goal_id];
        return next;
      });
    }, PENDING_MS);
    pendingTimers.current.set(goal.goal_id, timer);
    setPending((prev) => ({
      ...prev,
      [goal.goal_id]: { version: goal.version, state: goal.state, updated_utc: goal.updated_utc },
    }));
  };

  const clearActionError = (goalId: string) => {
    setActionErrors((prev) => {
      if (!(goalId in prev)) return prev;
      const next = { ...prev };
      delete next[goalId];
      return next;
    });
  };

  /** One command at a time: a click burst cannot produce two submissions. Inputs are kept when the submit rejects. */
  const runAction = async (
    kind: CommandKind,
    args: Record<string, unknown>,
    goal: Goal,
    onSuccess?: () => void,
  ) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusyGoal(goal.goal_id);
    clearActionError(goal.goal_id);
    try {
      await submit(kind, args);
      markPending(goal);
      onSuccess?.();
    } catch (err) {
      setActionErrors((prev) => ({ ...prev, [goal.goal_id]: errorText(err) }));
    } finally {
      inFlight.current = false;
      setBusyGoal(null);
    }
  };

  const review = (goal: Goal, criterion: GoalCriterion, decision: "accept" | "reject") => {
    const note = (reviewNotes[criterion.criterion_id] ?? "").trim();
    const args: Record<string, unknown> = {
      goal: goal.goal_id,
      criterion: criterion.criterion_id,
      decision,
    };
    if (note !== "") args.note = note;
    void runAction("goal_review", args, goal, () => {
      setReviewNotes((prev) => {
        if (!(criterion.criterion_id in prev)) return prev;
        const next = { ...prev };
        delete next[criterion.criterion_id];
        return next;
      });
    });
  };

  const toggleEdit = (goal: Goal) => {
    clearActionError(goal.goal_id);
    if (editDraft?.goalId === goal.goal_id) {
      setEditDraft(null);
      return;
    }
    setEditDraft({
      goalId: goal.goal_id,
      title: goal.title,
      outcome: goal.outcome,
      priority: String(goal.priority),
      originalTitle: goal.title,
      originalOutcome: goal.outcome,
      originalPriority: String(goal.priority),
    });
  };

  const editArgs = (goal: Goal, draft: EditDraft): Record<string, unknown> | null => {
    const titleChanged = draft.title !== draft.originalTitle;
    const outcomeChanged = draft.outcome !== draft.originalOutcome;
    const priorityChanged = draft.priority !== draft.originalPriority;
    const titleValid = draft.title.trim() !== "" && textLength(draft.title) <= MAX_EDIT_TEXT;
    const outcomeValid = draft.outcome.trim() !== "" && textLength(draft.outcome) <= MAX_EDIT_TEXT;
    const priorityRaw = draft.priority.trim();
    const priority = priorityRaw === "" ? Number.NaN : Number(priorityRaw);
    const priorityValid = Number.isInteger(priority) && priority >= 0 && priority <= 1000;
    if ((titleChanged && !titleValid) || (outcomeChanged && !outcomeValid)
        || (priorityChanged && !priorityValid)) {
      return null;
    }
    const args: Record<string, unknown> = { goal: goal.goal_id, version: goal.version };
    if (titleChanged) args.title = draft.title;
    if (outcomeChanged) args.outcome = draft.outcome;
    if (priorityChanged) args.priority = priority;
    return titleChanged || outcomeChanged || priorityChanged ? args : null;
  };

  if (view.kind === "none") return <p className="gi-state">{NO_PROJECT_TEXT}</p>;
  if (view.kind === "loading") {
    return <p className="gi-loading"><span className="spinner" aria-hidden /> Loading goals…</p>;
  }
  if (view.kind === "error") {
    return (
      <div className="gi-state-error">
        <p role="alert" className="error">{view.message}</p>
        <button type="button" className="btn" onClick={() => setGeneration((value) => value + 1)}>Retry</button>
      </div>
    );
  }

  const info = view.info;
  if (info.schema === "pre-v4") return <p className="gi-state">{PRE_V4_TEXT}</p>;
  const goals = Array.isArray(info.goals) ? info.goals : [];
  if (goals.length === 0) return <p className="gi-state">No goals yet</p>;

  const roots = (() => {
    let result = goalTree(goals);
    let truncated = false;
    if (serverTree !== null && serverTree.schema === "v4" && serverTree.tree.length > 0) {
      const fromServer = goalNodesFromServerTree(serverTree.tree, goals);
      if (fromServer !== null) {
        result = fromServer;
        truncated = serverTree.truncated;
      }
    }
    return { roots: result, truncated };
  })();

  const renderGoal = (node: GoalNode): JSX.Element => {
    const goal = node.goal;
    const id = goal.goal_id;
    const terminal = isTerminal(goal);
    const busy = busyGoal !== null;
    const pendingMark = pending[id];
    const hasChildren = node.children.length > 0;
    const isCollapsed = collapsed[id] === true;
    const draft = editDraft?.goalId === id ? editDraft : null;
    const saving = draft !== null ? editArgs(goal, draft) : null;
    const pauseReason = pauseReasons[id] ?? "";
    const criteria = Array.isArray(goal.criteria) ? goal.criteria : [];
    const spec = specFields(goal);

    return (
      <li className="gi-goal-item" key={id}>
        <article className="gi-goal" data-goal-id={id} data-state={goal.state}>
          <header className="gi-goal-head">
            {hasChildren ? (
              <button type="button" className="gi-toggle" aria-expanded={!isCollapsed}
                      aria-label={`${isCollapsed ? "Expand" : "Collapse"} ${titleOf(goal)}`}
                      onClick={() => setCollapsed((prev) => ({ ...prev, [id]: !isCollapsed }))}>
                <span aria-hidden>{isCollapsed ? "▸" : "▾"}</span>
              </button>
            ) : <span className="gi-toggle-spacer" aria-hidden />}
            <h3 className="gi-goal-title">{titleOf(goal)}</h3>
            <span className={`badge tone-${stateTone(goal.state)}`}>{goal.state ?? "unknown"}</span>
            <span className="badge gi-level-badge">{goal.level ?? "unknown"}</span>
          </header>

          <div className="gi-goal-meta">
            <span className="mono gi-goal-id">{id}</span>
            <span>Level: {goal.level ?? "unknown"}</span>
            <span className="gi-progress">{criteriaProgressText(goal)}</span>
            <span>Priority: {typeof goal.priority === "number" ? goal.priority : "unknown"}</span>
          </div>

          {spec.length > 0 && (
            <dl className="gi-spec" aria-label={`Spec for ${titleOf(goal)}`}>
              {spec.map((field) => (
                <div className="gi-spec-row" key={field.key} data-spec-key={field.key}>
                  <dt>{field.label}</dt>
                  <dd className={field.key === "mandate" ? "mono" : undefined}>{field.value}</dd>
                </div>
              ))}
            </dl>
          )}

          <Budget goal={goal} />

          {goal.state === "blocked" && (
            <p className="gi-blocked">
              <strong>Blocked:</strong> {typeof goal.blocked_reason === "string" && goal.blocked_reason !== ""
                ? goal.blocked_reason : "unknown"}
            </p>
          )}

          <p className="gi-depends">
            Depends on: {Array.isArray(goal.depends_on)
              ? (goal.depends_on.length > 0 ? <span className="mono">{goal.depends_on.join(", ")}</span> : "none")
              : "unknown"}
          </p>

          {pendingMark && <p className="gi-pending" role="status">{PENDING_TEXT}</p>}
          {actionErrors[id] !== undefined && <p role="alert" className="error gi-action-error">{actionErrors[id]}</p>}

          {criteria.length > 0 && (
            <ul className="gi-criteria" aria-label={`Criteria for ${titleOf(goal)}`}>
              {criteria.map((criterion) => (
                <li className="gi-criterion" key={criterion.criterion_id} data-criterion-id={criterion.criterion_id}>
                  <div className="gi-criterion-head">
                    <span className="gi-criterion-kind">{criterion.kind}</span>
                    <span className={`badge tone-${stateTone(criterion.state)}`}>{criterion.state ?? "unknown"}</span>
                    <span className="gi-evaluated">Evaluated: {criterion.evaluated_utc || "unknown"}</span>
                  </div>
                  <p className="gi-criterion-spec">{specPlain(criterion)}</p>
                  {criterion.kind === "task_merged" && (
                    <p className="gi-task-state">
                      Task state:{" "}
                      <span className="mono">
                        {typeof criterion.spec?.task === "string" ? (taskState.get(criterion.spec.task) ?? "unknown") : "unknown"}
                      </span>
                    </p>
                  )}
                  <Evidence criterion={criterion} />
                  {criterion.kind === "owner_review" && criterion.state !== "satisfied" && !terminal && (
                    <div className="gi-review">
                      <label className="gi-field">
                        <span>Note (optional)</span>
                        <input aria-label={`Note for ${criterion.criterion_id}`}
                               value={reviewNotes[criterion.criterion_id] ?? ""}
                               onChange={(event) => {
                                 const value = event.currentTarget.value;
                                 setReviewNotes((prev) => ({ ...prev, [criterion.criterion_id]: value }));
                               }} />
                      </label>
                      <button type="button" className="btn primary" disabled={busy}
                              onClick={() => review(goal, criterion, "accept")}>Accept</button>
                      <button type="button" className="btn danger" disabled={busy}
                              onClick={() => review(goal, criterion, "reject")}>Reject</button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}

          {!terminal && (
            <div className="gi-actions">
              <label className="gi-field gi-pause-field">
                <span>Pause reason (optional)</span>
                <input aria-label={`Pause reason for ${id}`} value={pauseReason}
                       onChange={(event) => {
                         const value = event.currentTarget.value;
                         setPauseReasons((prev) => ({ ...prev, [id]: value }));
                       }} />
              </label>
              <button type="button" className="btn" disabled={busy}
                      onClick={() => {
                        const reason = pauseReason.trim();
                        const args: Record<string, unknown> = { goal: id };
                        if (reason !== "") args.reason = reason;
                        void runAction("goal_pause", args, goal, () => {
                          setPauseReasons((prev) => {
                            if (!(id in prev)) return prev;
                            const next = { ...prev };
                            delete next[id];
                            return next;
                          });
                        });
                      }}>Pause</button>
              {(goal.state === "paused" || goal.state === "blocked") && (
                <button type="button" className="btn" disabled={busy}
                        onClick={() => void runAction("goal_resume", { goal: id }, goal)}>Resume</button>
              )}
              <button type="button" className="btn danger" disabled={busy}
                      onClick={() => {
                        setCancelGoalId(id);
                        setCancelReason("");
                        clearActionError(id);
                      }}>Cancel goal</button>
              <button type="button" className="btn ghost" aria-expanded={draft !== null}
                      onClick={() => toggleEdit(goal)}>Edit</button>
            </div>
          )}

          {draft !== null && (
            <form className="gi-edit" onSubmit={(event) => {
              event.preventDefault();
              if (saving === null) return;
              void runAction("goal_edit", saving, goal, () => setEditDraft(null));
            }}>
              <label className="gi-field">
                <span>Title</span>
                <input aria-label={`Edit title for ${id}`} value={draft.title}
                       onChange={(event) => setEditDraft({ ...draft, title: event.currentTarget.value })} />
              </label>
              <label className="gi-field">
                <span>Outcome</span>
                <textarea aria-label={`Edit outcome for ${id}`} rows={3} value={draft.outcome}
                          onChange={(event) => setEditDraft({ ...draft, outcome: event.currentTarget.value })} />
              </label>
              <label className="gi-field">
                <span>Priority</span>
                <input aria-label={`Edit priority for ${id}`} type="number" min={0} max={1000} step={1}
                       value={draft.priority}
                       onChange={(event) => setEditDraft({ ...draft, priority: event.currentTarget.value })} />
              </label>
              <div className="gi-edit-actions">
                <button type="submit" className="btn primary" disabled={saving === null || busy}>Save changes</button>
                <button type="button" className="btn ghost" onClick={() => setEditDraft(null)}>Discard</button>
              </div>
            </form>
          )}

          {cancelGoalId === id && (
            <div className="gi-dialog-backdrop">
              <div className="gi-dialog" role="dialog" aria-modal="true" aria-label={`Cancel goal ${id}`}>
                <h4 className="gi-dialog-title">Cancel this goal?</h4>
                <p className="gi-dialog-text">
                  NEXUS will record the cancellation. This is a request; the supervisor applies it.
                </p>
                <label className="gi-field">
                  <span>Reason (optional)</span>
                  <input aria-label={`Cancel reason for ${id}`} value={cancelReason}
                         onChange={(event) => setCancelReason(event.currentTarget.value)} />
                </label>
                <div className="gi-dialog-actions">
                  <button type="button" className="btn danger" disabled={busy}
                          onClick={() => {
                            const reason = cancelReason.trim();
                            const args: Record<string, unknown> = { goal: id };
                            if (reason !== "") args.reason = reason;
                            void runAction("goal_cancel", args, goal, () => {
                              setCancelGoalId(null);
                              setCancelReason("");
                            });
                          }}>Confirm cancel</button>
                  <button type="button" className="btn" onClick={() => setCancelGoalId(null)}>Dismiss</button>
                </div>
              </div>
            </div>
          )}
        </article>

        {hasChildren && !isCollapsed && (
          <ul className="gi-children">
            {node.children.map((child) => renderGoal(child))}
          </ul>
        )}
      </li>
    );
  };

  return (
    <div className="gi">
      {autoPrincipal === false && (
        <p className="gi-inactive-notice" role="status">{AUTOMATION_OFF_TEXT}</p>
      )}
      {roots.truncated && (
        <p className="gi-truncated" role="status">
          The hierarchy is large: showing at most 500 goals and 6 nesting levels.
        </p>
      )}
      <ul className="gi-tree">
        {roots.roots.map((root) => renderGoal(root))}
      </ul>
    </div>
  );
}
