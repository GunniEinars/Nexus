// Mobile goal controls (mission G4, task G4D; D53/D60).
//
// Read-only inspection plus the three commands the gateway permits remotely (goal_pause, goal_resume, goal_review).
// Create, edit and cancel are restricted tiers (403 remotely) and are deliberately absent. Every command goes through
// the shared confirmation sheet and is sent only from its confirm, with `{confirmed: true}`. A submit means
// "accepted by NEXUS", never "done"; completion stays with the supervisor's evidence gate, so there is no completion
// control anywhere. Goal titles, blocked reasons and criterion specs are untrusted gateway text rendered as React
// text only.
import { useEffect, useMemo, useState } from "react";
import type { Goal, GoalCriterion, GoalsInfo } from "../api/types";
import {
  goalTree, limitFields, progressText, stateTone, usageFields, type GoalNode,
} from "../goals/model";
import type { CommandReceipt } from "./client";
import {
  ConfirmSheet, EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  projectPath, type MobileClientLike,
} from "./shared";

type Sheet =
  | { kind: "pause"; goal: Goal }
  | { kind: "resume"; goal: Goal }
  | { kind: "review"; goal: Goal; criterion: GoalCriterion; decision: "accept" | "reject" };

interface FlatGoal {
  goal: Goal;
  depth: number;
}

function flattenGoals(nodes: GoalNode[]): FlatGoal[] {
  const out: FlatGoal[] = [];
  const walk = (list: GoalNode[], depth: number) => {
    for (const node of list) {
      out.push({ goal: node.goal, depth });
      walk(node.children, depth + 1);
    }
  };
  walk(nodes, 0);
  return out;
}

function specText(spec: Record<string, unknown> | null | undefined, key: string): string {
  const value = spec?.[key];
  return typeof value === "string" ? value : "";
}

function kindLabel(kind: GoalCriterion["kind"]): string {
  switch (kind) {
    case "task_merged":
      return "task merged";
    case "verify_command":
      return "verification";
    case "artifact":
      return "artifact";
    case "owner_review":
      return "owner review";
    default:
      return "criterion";
  }
}

/** Plain words for a criterion spec. Untrusted values are only ever concatenated into a string, never HTML. */
function criterionPlain(criterion: GoalCriterion): string {
  const spec = criterion.spec;
  switch (criterion.kind) {
    case "task_merged":
      return `Task ${specText(spec, "task") || "unknown"} merged`;
    case "verify_command":
      return `Verification ${specText(spec, "name") || "unknown"} passes`;
    case "artifact": {
      const sha = specText(spec, "sha256");
      return `Artifact ${specText(spec, "path") || "unknown"}${sha ? ` (sha256 ${sha})` : ""}`;
    }
    case "owner_review":
      return `Question: ${specText(spec, "question") || "unknown"}`;
    default:
      return "Criterion details unknown";
  }
}

function isReviewable(goal: Goal, criterion: GoalCriterion): boolean {
  if (criterion.kind !== "owner_review" || criterion.state === "satisfied") return false;
  return goal.state !== "complete" && goal.state !== "cancelled";
}

/** Same accessible name desktop uses (`GoalInspector.titleOf`) so both surfaces address the block identically. */
function goalTitle(goal: Goal): string {
  return typeof goal.title === "string" && goal.title.trim() !== "" ? goal.title : "unknown";
}

/**
 * R8D: limits and consumption parity with the desktop `GoalInspector` budget block (R4H/R4I), reusing the same
 * `goals/model.ts` helpers, labels and "not reported by the API" wording. The mobile bundle may import the model
 * helpers because that module imports only `../api/types` (no views, Tauri or desktop CSS).
 *
 * Decision for absent limits: the desktop shows a "No limits set" placeholder, while this task's spec says to show
 * nothing for limits. The rows are therefore omitted when no limit is present (no placeholder), and the usage rows
 * always render exactly as desktop does, stating "not reported by the API" for each missing field. Limit and usage
 * values are untrusted gateway text, bounded by the model and rendered as React text only; CSS wraps them.
 */
function GoalBudget({ goal }: { goal: Goal }) {
  const limits = limitFields(goal);
  const usage = usageFields(goal);
  const title = goalTitle(goal);
  return (
    <section className="mt-budget" aria-label={`Budget and limits for ${title}`}>
      <h4 className="mt-budget-title">Budget and limits</h4>
      {limits.length > 0 && (
        <dl className="mt-budget-list">
          {limits.map((field) => (
            <div className="mt-budget-row" key={field.key} data-limit-key={field.key}>
              <dt>{field.label}</dt>
              <dd className="mt-mono">{field.value}</dd>
            </div>
          ))}
        </dl>
      )}
      <dl className="mt-budget-list mt-budget-usage" aria-label={`Consumption for ${title}`}>
        {usage.map((field) => (
          <div className="mt-budget-row" key={field.key} data-usage-key={field.key}>
            <dt>{field.label}</dt>
            <dd className={field.value === null ? "mt-budget-none" : "mt-mono"}>
              {field.value === null ? "not reported by the API" : field.value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function GoalsScreen({ client, projectId, onBack, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  onBack?: () => void;
  onPairAgain?: () => void;
}) {
  // undefined = loading; a failed fetch is kept separately in `loadError`.
  const [info, setInfo] = useState<GoalsInfo | undefined>(undefined);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [commandError, setCommandError] = useState<unknown>(null);

  useEffect(() => {
    let alive = true;
    setInfo(undefined);
    setLoadError(null);
    client.get<GoalsInfo>(projectPath(projectId, "/goals"))
      .then((result) => { if (alive) setInfo(result); })
      .catch((e) => { if (alive) setLoadError(e); });
    return () => { alive = false; };
  }, [client, projectId, reload]);

  const flat = useMemo(() => flattenGoals(goalTree(info?.goals ?? [])), [info]);

  async function runConfirmed(kind: string, args: Record<string, unknown>): Promise<CommandReceipt | null> {
    if (busy) return null; // one command per confirmation
    setBusy(true);
    setCommandError(null);
    setNotice(null);
    try {
      const receipt = await client.command(projectId, kind, args, { confirmed: true });
      setNotice("Accepted — not yet executed");
      return receipt;
    } catch (e) {
      setCommandError(e);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function confirmSheet() {
    const target = sheet;
    if (!target) return;
    let receipt: CommandReceipt | null = null;
    if (target.kind === "pause") {
      receipt = await runConfirmed("goal_pause", { goal: target.goal.goal_id });
    } else if (target.kind === "resume") {
      receipt = await runConfirmed("goal_resume", { goal: target.goal.goal_id });
    } else {
      const args: Record<string, unknown> = {
        goal: target.goal.goal_id,
        criterion: target.criterion.criterion_id,
        decision: target.decision,
      };
      const trimmed = note.trim();
      if (trimmed !== "") args.note = trimmed;
      receipt = await runConfirmed("goal_review", args);
    }
    setSheet(null);
    setNote("");
    if (receipt) setReload((n) => n + 1);
  }

  function openPause(goal: Goal) {
    setNote("");
    setSheet({ kind: "pause", goal });
  }

  function openResume(goal: Goal) {
    setNote("");
    setSheet({ kind: "resume", goal });
  }

  function openReview(goal: Goal, criterion: GoalCriterion, decision: "accept" | "reject") {
    setNote("");
    setSheet({ kind: "review", goal, criterion, decision });
  }

  const sheetTitle = sheet === null
    ? ""
    : sheet.kind === "pause"
      ? "Pause goal?"
      : sheet.kind === "resume"
        ? "Resume goal?"
        : sheet.decision === "accept"
          ? "Accept criterion?"
          : "Reject criterion?";

  const sheetConfirmLabel = sheet === null
    ? "Confirm"
    : sheet.kind === "pause"
      ? "Pause"
      : sheet.kind === "resume"
        ? "Resume"
        : sheet.decision === "accept"
          ? "Accept"
          : "Reject";

  const sheetBody = sheet === null ? null : sheet.kind === "review" ? (
    <>
      <p style={{ margin: 0 }}>
        {sheet.decision === "accept" ? "Accept" : "Reject"} the owner-review criterion for{" "}
        <b>{sheet.goal.title}</b>. Completion is still decided by NEXUS's evidence gate.
      </p>
      <label className="mt-field" style={{ marginTop: "var(--s-3)" }}>
        <span>Note (optional)</span>
        <input
          className="mt-input"
          aria-label="Review note"
          value={note}
          maxLength={2000}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>
    </>
  ) : sheet.kind === "pause" ? (
    <>Pause <b>{sheet.goal.title}</b>? It stays paused until you resume it.</>
  ) : (
    <>Resume <b>{sheet.goal.title}</b>? NEXUS may continue work toward its criteria.</>
  );

  return (
    <MobileSurface>
      <ScreenHeader title="Goals" subtitle={projectId} onBack={onBack} />

      <div className="mt-main is-notabbed">
        {notice && <p role="status" className="mt-notice">{notice}</p>}
        {commandError != null && <ErrorNotice error={commandError} onPairAgain={onPairAgain} />}

        {loadError != null ? (
          <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : info === undefined ? (
          <Loading label="Loading goals…" />
        ) : info.schema === "pre-v4" ? (
          <EmptyState title="Goals are not available for this project yet" />
        ) : (
          <>
            <div className="mt-card-head">
              <h2 className="mt-card-title">Goals</h2>
              <button type="button" className="mt-btn mt-touch" disabled={busy}
                      onClick={() => setReload((n) => n + 1)}>
                Refresh
              </button>
            </div>

            {flat.length === 0 ? (
              <p className="mt-muted mt-small">No goals yet</p>
            ) : (
              <ul className="mt-list">
                {flat.map(({ goal, depth }) => (
                  <li key={goal.goal_id} style={{ marginLeft: `calc(${depth} * var(--s-4))` }}>
                    <article className="mt-card" aria-label={`Goal ${goal.goal_id}`}>
                      <div className="mt-card-head">
                        <div>
                          <h3 className="mt-card-title">{goal.title}</h3>
                          <span className="mt-mono mt-muted">{goal.goal_id}</span>
                        </div>
                        <span className={`mt-state mt-tone-${stateTone(goal.state)}`}>{goal.state}</span>
                      </div>

                      <p className="mt-small mt-muted" style={{ margin: 0 }}>{progressText(goal)}</p>
                      {goal.blocked_reason && (
                        <p className="mt-warning" style={{ marginTop: "var(--s-2)" }}>{goal.blocked_reason}</p>
                      )}

                      <GoalBudget goal={goal} />

                      {goal.criteria.length > 0 && (
                        <div aria-label={`Criteria for ${goal.goal_id}`}>
                          {goal.criteria.map((criterion) => (
                            <div key={criterion.criterion_id} className="mt-role">
                              <div className="mt-role-head">
                                <span className="mt-role-name">{kindLabel(criterion.kind)}</span>
                                <span className={`mt-state mt-tone-${stateTone(criterion.state)}`}>
                                  {criterion.state}
                                </span>
                              </div>
                              <p className="mt-row-sub">{criterionPlain(criterion)}</p>
                              {isReviewable(goal, criterion) && (
                                <div className="mt-options" style={{ marginTop: "var(--s-2)" }}>
                                  <button type="button" className="mt-btn mt-touch" disabled={busy}
                                          onClick={() => openReview(goal, criterion, "accept")}>
                                    Accept
                                  </button>
                                  <button type="button" className="mt-btn mt-touch" disabled={busy}
                                          onClick={() => openReview(goal, criterion, "reject")}>
                                    Reject
                                  </button>
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {(goal.state === "active" || goal.state === "paused" || goal.state === "blocked") && (
                        <div className="mt-options" style={{ marginTop: "var(--s-3)" }}>
                          {goal.state === "active" && (
                            <button type="button" className="mt-btn mt-touch" disabled={busy}
                                    onClick={() => openPause(goal)}>
                              Pause
                            </button>
                          )}
                          {(goal.state === "paused" || goal.state === "blocked") && (
                            <button type="button" className="mt-btn mt-touch" disabled={busy}
                                    onClick={() => openResume(goal)}>
                              Resume
                            </button>
                          )}
                        </div>
                      )}
                    </article>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>

      <ConfirmSheet
        open={sheet !== null}
        title={sheetTitle}
        body={sheetBody}
        confirmLabel={sheetConfirmLabel}
        busy={busy}
        onConfirm={() => void confirmSheet()}
        onCancel={() => { if (!busy) { setSheet(null); setNote(""); } }}
      />
    </MobileSurface>
  );
}
