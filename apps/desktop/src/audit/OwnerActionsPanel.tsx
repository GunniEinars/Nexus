// N47 (FINISH_PLAN): the owner's own actions. This view renders the read-only `OwnerActionLog` contract
// (`GET /v1/owner-actions`): what the owner did from the app (merge to main, push, account switch, project setup),
// where, when, and whether it was done or refused. Newest first, at most 20 until "Show all". Plain words only: no
// raw action names, ids or hashes reach the owner; a missing route (an older NEXUS) is a calm one-line notice.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, OwnerActionLog, OwnerActionRecord } from "../api/bridge";
import { humanizeTime } from "../shell/humanize";
import "./OwnerActionsPanel.css";

/** Shown when the API has no `/v1/owner-actions` route (an older NEXUS). */
export const OWNER_ACTIONS_UNAVAILABLE = "Your action history needs a newer NEXUS";
/** Shown when the owner has not acted from the app yet. */
export const OWNER_ACTIONS_EMPTY = "You have not taken any actions from the app yet";
/** Shown when the read itself failed; calm, and the next open tries again. */
export const OWNER_ACTIONS_READ_FAILED = "Your action history could not be read just now.";
/** The project shown when the log does not name one. */
export const OWNER_ACTIONS_NO_PROJECT = "unknown project";
/** How many of the newest actions are shown before "Show all". */
export const OWNER_ACTIONS_SHOWN = 20;

/** The owner's words for each action the app performs. */
const ACTION_LABELS: Record<string, string> = {
  merge_integration: "Merged into main",
  push_main: "Pushed main",
  switch_claude_account: "Switched the principal's Claude account",
  create_project: "Set up a project",
};

/**
 * A plain label for an action. Known actions use their sentence; a future word-like action is humanised
 * ("archive_project" -> "Archive project"); anything else stays "Other action" rather than a raw name.
 */
export function ownerActionLabel(action: string): string {
  if (Object.prototype.hasOwnProperty.call(ACTION_LABELS, action)) return ACTION_LABELS[action];
  if (!/^[A-Za-z][A-Za-z_ -]*$/.test(action)) return "Other action";
  const words = action.split(/[_\s-]+/).filter((w) => w.length > 0);
  if (!words.length) return "Other action";
  return `${words[0].charAt(0).toUpperCase()}${words[0].slice(1)} ${words.slice(1).join(" ")}`.trim();
}

/** The project as plain display text; the contract supplies it, and an empty value says so calmly. */
function projectLabel(project: string): string {
  const text = typeof project === "string" ? project.trim() : "";
  return text || OWNER_ACTIONS_NO_PROJECT;
}

export function OwnerActionsPanel({ bridge }: { bridge: Bridge }): JSX.Element {
  const [log, setLog] = useState<OwnerActionLog | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [readFailed, setReadFailed] = useState(false);
  const [all, setAll] = useState(false);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.ownerActionLog();
      if (!mounted.current) return;
      setLog(next);
      setReadFailed(false);
    } catch {
      if (mounted.current) setReadFailed(true);
    } finally {
      if (mounted.current) setLoaded(true);
    }
  }, [bridge]);

  useEffect(() => {
    mounted.current = true;
    setLog(null);
    setLoaded(false);
    setReadFailed(false);
    setAll(false);
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  if (!loaded) {
    return (
      <section className="owner-actions-panel" aria-label="Your actions">
        <p className="muted">Checking your recent actions…</p>
      </section>
    );
  }

  if (!log) {
    return (
      <section className="owner-actions-panel" aria-label="Your actions">
        <h2>Your actions</h2>
        <p className="muted">{readFailed ? OWNER_ACTIONS_READ_FAILED : OWNER_ACTIONS_UNAVAILABLE}</p>
      </section>
    );
  }

  // The contract is newest first; only the number shown is limited here.
  const actions: OwnerActionRecord[] = log.actions ?? [];
  const shown = all ? actions : actions.slice(0, OWNER_ACTIONS_SHOWN);

  return (
    <section className="owner-actions-panel" aria-label="Your actions">
      <h2>Your actions</h2>

      {actions.length === 0 ? (
        <p className="muted" role="status">{OWNER_ACTIONS_EMPTY}</p>
      ) : (
        <>
          <ul className="owner-actions-list" aria-label="Your recent actions">
            {shown.map((record, index) => (
              <li className="owner-action" key={`${record.time_utc}-${index}`} data-ok={record.ok}>
                <span className="owner-action-label">{ownerActionLabel(record.action)}</span>
                <span className="owner-action-project">{projectLabel(record.project)}</span>
                <time className="owner-action-time" dateTime={record.time_utc}>
                  {humanizeTime(record.time_utc)}
                </time>
                <span className="owner-action-outcome">
                  {record.ok
                    ? <span className="owner-action-ok" role="img" aria-label="Done" title="Done">✓</span>
                    : <span className="owner-action-refused" role="status">
                        {record.message?.trim() || "Not done"}
                      </span>}
                </span>
              </li>
            ))}
          </ul>
          {actions.length > OWNER_ACTIONS_SHOWN && (
            <button type="button" className="btn ghost owner-actions-more" onClick={() => setAll((v) => !v)}>
              {all ? "Show fewer" : `Show all ${actions.length} actions`}
            </button>
          )}
        </>
      )}
    </section>
  );
}
