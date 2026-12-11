// 4.3 (FINISH_PLAN audit, 2026-12-10): show the owner where the work landed. This renders the read-only
// `merge-status` contract in plain words: the branch NEXUS's finished work is on, how many commits main does not
// have yet, and the repository folder from the project list (`git-state` carries no path). Copying the folder changes
// nothing in NEXUS, so it is a one-click action with no confirmation. A null status is an older NEXUS, not an error.
import { useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, MergeStatus } from "../../api/bridge";
import { Panel } from "../../design/primitives";
import "./LandedCard.css";

/** Shown when the API has no merge-status route (an older NEXUS). */
export const LANDED_UNAVAILABLE = "Where your work landed needs a newer NEXUS";
/** Shown when the read itself failed; the card stays calm and claims nothing. */
export const LANDED_READ_FAILED = "Where the work landed could not be read just now.";
const COPY_FEEDBACK_MS = 1800;

/** The branch NEXUS's finished work lands on. A project that merges straight into main reports main as its
 *  integration branch; an empty name falls back to main rather than showing nothing. */
export function landedBranch(status: MergeStatus): string {
  const branch = status.integration_branch?.trim();
  if (!branch) return status.main_branch?.trim() || "main";
  return branch;
}

/** True when the project's own work goes straight onto main, so there is no separate branch to merge. */
export function goesStraightToMain(status: MergeStatus): boolean {
  return landedBranch(status) === (status.main_branch?.trim() || "main");
}

/** Commits on that branch that main does not have yet, in the owner's words. */
export function commitsWaitingText(n: number, straight: boolean): string {
  if (straight) return "NEXUS adds its finished work directly to main";
  if (n <= 0) return "Nothing new is waiting for main";
  if (n === 1) return "1 commit that main does not have yet";
  return `${n} commits that main does not have yet`;
}

/** The plain sentence under the card. `folder` is the project's repository path; null means it was not recorded. */
export function landedSentence(branch: string, folder: string | null, straight: boolean): string {
  const where = folder ?? "an unknown folder";
  if (straight) {
    return `NEXUS's finished work goes straight onto ${branch} in ${where}; there is no separate branch to merge.`;
  }
  return `NEXUS's finished work is on ${branch} in ${where}; merge it to main below when you are happy.`;
}

export function LandedCard({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element {
  const [status, setStatus] = useState<MergeStatus | null>(null);
  const [repo, setRepo] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const copyTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => { if (copyTimer.current) clearTimeout(copyTimer.current); }, []);

  useEffect(() => {
    let active = true;
    setLoaded(false);
    setFailed(false);
    setStatus(null);
    setRepo(null);
    setCopyState("idle");
    // `git-state` has no path, so the folder comes from the project list next to the branch read.
    const load = async () => {
      try {
        const [next, projects] = await Promise.all([bridge.mergeStatus(projectId), bridge.projects()]);
        if (!active) return;
        setStatus(next);
        setRepo(projects.find((p) => p.id === projectId)?.repo ?? null);
      } catch {
        if (active) setFailed(true);
      } finally {
        if (active) setLoaded(true);
      }
    };
    void load();
    return () => { active = false; };
  }, [bridge, projectId]);

  async function copyPath() {
    if (!repo) return;
    let ok = false;
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(repo);
        ok = true;
      }
    } catch {
      ok = false;
    }
    setCopyState(ok ? "copied" : "failed");
    if (copyTimer.current) clearTimeout(copyTimer.current);
    copyTimer.current = setTimeout(() => setCopyState("idle"), COPY_FEEDBACK_MS);
  }

  if (!loaded) {
    return (
      <Panel title="Where your work landed" className="landed-card">
        <p className="muted">Checking where the work landed…</p>
      </Panel>
    );
  }

  if (failed) {
    return (
      <Panel title="Where your work landed" className="landed-card">
        <p className="warn" role="status">{LANDED_READ_FAILED}</p>
      </Panel>
    );
  }

  if (!status) {
    return (
      <Panel title="Where your work landed" className="landed-card">
        <p className="muted">{LANDED_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const branch = landedBranch(status);
  const straight = goesStraightToMain(status);
  return (
    <Panel title="Where your work landed" className="landed-card">
      <dl className="kv">
        <dt>Branch</dt>
        <dd>{branch}</dd>
        <dt>Commits waiting</dt>
        <dd>{commitsWaitingText(status.ahead, straight)}</dd>
        <dt>Repository folder</dt>
        <dd>
          <span className="mono" title={repo ?? undefined}>{repo ?? "not known"}</span>
          {repo && (
            <button type="button" className="btn" onClick={() => void copyPath()}>
              Copy path
            </button>
          )}
          {copyState !== "idle" && (
            <span className={copyState === "failed" ? "warn" : "muted"} role="status" aria-live="polite">
              {copyState === "copied" ? "Copied" : "Could not copy the path"}
            </span>
          )}
        </dd>
      </dl>
      <p>{landedSentence(branch, repo, straight)}</p>
    </Panel>
  );
}
