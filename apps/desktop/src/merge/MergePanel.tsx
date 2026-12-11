// G3 (FINISH_PLAN, R2/R13): bring the team's integration branch into main. This view renders the read-only
// `GET /v1/projects/{id}/merge-status` contract in plain words: how many changes wait on the integration branch,
// how many commits main has that the team has not seen, the files that would conflict, and the server's own reason
// when merging is not possible now. Merging and pushing main are audited owner actions behind confirmations; the
// panel reads the status again after each one. No commit ids, branch internals or raw action names reach the owner.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, GitState, MergeStatus } from "../api/bridge";

/** Shown when the API has no merge-status route (an older NEXUS). */
export const MERGE_UNAVAILABLE = "Merging from the app needs a newer NEXUS";
/** Shown when the status read itself failed; the panel offers no action and stays calm. */
export const MERGE_READ_FAILED = "The merge status could not be read just now.";

/** The team's waiting work, in the owner's words. Branch names are the contract's own labels. */
export function changesReadyText(n: number, integrationBranch: string): string {
  if (n <= 0) return `No changes ready on ${integrationBranch}`;
  return `${n === 1 ? "1 change" : `${n} changes`} ready on ${integrationBranch}`;
}

/** R13: the owner's own commits on main that the team has not seen. */
export function unseenCommitsText(n: number): string {
  return `Your main has ${n === 1 ? "1 commit" : `${n} commits`} the team has not seen`;
}

/** The push confirmation sentence; the remote's name when the repository reports one. */
export function pushNoticeText(remote: string | null): string {
  return `This publishes main to ${remote ?? "its remote"} through your Git sign-in.`;
}

/** MergeStatus does not carry the remote comparison, so main counts as ahead of its remote only when main is the
 *  checked-out branch and `GET /v1/projects/{id}/git-state` says that branch has commits its upstream lacks. */
export function mainAheadOfRemote(status: MergeStatus, state: GitState | null): boolean {
  if (!state || !status.main_checked_out || state.branch !== status.main_branch) return false;
  return (state.ahead ?? 0) > 0;
}

export function MergePanel({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element {
  const [status, setStatus] = useState<MergeStatus | null>(null);
  const [git, setGit] = useState<GitState | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [readFailed, setReadFailed] = useState(false);
  const [confirming, setConfirming] = useState<null | "merge" | "push">(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  /** A merge happened here, so pushing main is offered even if the refreshed status cannot say where the remote is. */
  const [mergedHere, setMergedHere] = useState(false);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const [next, state] = await Promise.all([bridge.mergeStatus(projectId), bridge.gitState(projectId)]);
      if (!mounted.current) return;
      setStatus(next);
      setGit(state);
      setReadFailed(false);
    } catch {
      if (mounted.current) setReadFailed(true);
    } finally {
      if (mounted.current) setLoaded(true);
    }
  }, [bridge, projectId]);

  useEffect(() => {
    mounted.current = true;
    setStatus(null);
    setGit(null);
    setLoaded(false);
    setReadFailed(false);
    setConfirming(null);
    setNotice(null);
    setActionError(null);
    setMergedHere(false);
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  async function run(action: "merge" | "push") {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const result = action === "merge"
        ? await bridge.ownerAction("merge_integration", {}, projectId)
        : await bridge.ownerAction("push_main", { confirmed: true }, projectId);
      if (!mounted.current) return;
      if (result.ok) {
        setConfirming(null);
        if (action === "merge") setMergedHere(true);
        setNotice(result.message || (action === "merge"
          ? "The team's work is now on main."
          : "Main was published."));
      } else {
        setActionError(result.message || "Nothing was changed.");
      }
      // Read the status again: the merge/push may have changed what is ready and what can be pushed.
      await load();
    } catch (err) {
      if (mounted.current) setActionError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  if (!loaded) {
    return (
      <section className="merge-panel" aria-label="Merge to main">
        <p className="muted">Checking whether main can be merged…</p>
      </section>
    );
  }

  if (!status) {
    return (
      <section className="merge-panel" aria-label="Merge to main">
        <h2>Merge to main</h2>
        <p className="muted">{readFailed ? MERGE_READ_FAILED : MERGE_UNAVAILABLE}</p>
      </section>
    );
  }

  // The server decides `can_merge`; the UI also refuses while conflicts or a dirty checkout exist, so a merge can
  // never be started over a conflict or uncommitted owner work.
  const mergeBlocked = !status.can_merge || status.conflicts.length > 0 || status.main_dirty;
  const pushAvailable = mergedHere || mainAheadOfRemote(status, git);
  const remote = git?.remote.name ?? null;

  return (
    <section className="merge-panel" aria-label="Merge to main">
      <h2>Merge to main</h2>

      <p>{changesReadyText(status.ahead, status.integration_branch)}</p>
      {status.behind > 0 && <p>{unseenCommitsText(status.behind)}</p>}

      {status.conflicts.length > 0 && (
        <div className="merge-conflicts" role="status" aria-label="Files in conflict">
          <h3>These files changed both on main and in the team's work</h3>
          <ul>
            {status.conflicts.map((file) => <li key={file}>{file}</li>)}
          </ul>
        </div>
      )}

      {status.problem && <p className="muted" role="status">{status.problem}</p>}

      {confirming === null && (
        <div className="merge-actions">
          <button className="btn primary" onClick={() => setConfirming("merge")} disabled={mergeBlocked || busy}>
            Merge into main
          </button>
          {pushAvailable && (
            <button className="btn" onClick={() => setConfirming("push")} disabled={busy}>
              Push main
            </button>
          )}
        </div>
      )}

      {confirming === "merge" && (
        <div className="confirm" role="alertdialog" aria-label="Confirm merge into main">
          <p>Merge {status.integration_branch} into {status.main_branch}?</p>
          <button className="btn primary" onClick={() => void run("merge")} disabled={busy} autoFocus>
            {busy ? "Merging…" : "Confirm merge"}
          </button>
          <button className="btn ghost" onClick={() => setConfirming(null)} disabled={busy}>Cancel</button>
        </div>
      )}

      {confirming === "push" && (
        <div className="confirm" role="alertdialog" aria-label="Confirm pushing main">
          <p>{pushNoticeText(remote)}</p>
          <button className="btn primary" onClick={() => void run("push")} disabled={busy} autoFocus>
            {busy ? "Pushing…" : "Confirm push"}
          </button>
          <button className="btn ghost" onClick={() => setConfirming(null)} disabled={busy}>Cancel</button>
        </div>
      )}

      {notice && <p className="muted" role="status">{notice}</p>}
      {actionError && <p className="error" role="alert">{actionError}</p>}
    </section>
  );
}
