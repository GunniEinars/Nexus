// R13 conflict guidance (FINISH_PLAN): when main and the team's integration branch have drifted apart, explain what
// happened in the owner's words and offer one safe next step: ask the principal to bring the team's branch up to
// date with main. This view renders only the read-only `GET /v1/projects/{id}/merge-status` contract; it never
// offers to overwrite main, merge, or push. The ask goes through the ordinary owner-message inbox path
// (`bridge.command`), behind a confirmation; nothing about the branches changes from the app itself.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, MergeStatus } from "../../api/bridge";

/** Shown when the API has no merge-status route (an older NEXUS). */
export const CONFLICT_UNAVAILABLE = "Comparing main with the team's branch needs a newer NEXUS";
/** Shown when the status read itself failed; the guide offers no action and stays calm. */
export const CONFLICT_READ_FAILED = "Main and the team's branch could not be compared just now.";

/** The explanation the owner reads when files changed on both sides. */
export function bothSidesText(): string {
  return "You changed main while the team worked; these files changed on both sides:";
}

/** The explanation when main is simply ahead of the team's branch, without a file conflict. */
export function behindText(integrationBranch: string): string {
  return `You changed main while the team worked; ${integrationBranch} does not have your latest changes yet.`;
}

/** The owner message the principal receives. The conflict files are listed exactly as the contract names them. */
export function updateRequestText(status: MergeStatus): string {
  const base = `Please bring ${status.integration_branch} up to date with ${status.main_branch}`;
  return status.conflicts.length > 0 ? `${base} and resolve: ${status.conflicts.join(", ")}` : `${base}.`;
}

export function ConflictGuide({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element | null {
  const [status, setStatus] = useState<MergeStatus | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [readFailed, setReadFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.mergeStatus(projectId);
      if (!mounted.current) return;
      setStatus(next);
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
    setLoaded(false);
    setReadFailed(false);
    setConfirming(false);
    setSent(false);
    setActionError(null);
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  async function ask() {
    if (!status) return;
    setBusy(true);
    setActionError(null);
    try {
      await bridge.command(projectId, "owner_message", { text: updateRequestText(status), mode: "mission" });
      if (!mounted.current) return;
      setConfirming(false);
      setSent(true);
    } catch (err) {
      if (mounted.current) setActionError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  if (!loaded) return null;

  if (!status) {
    return (
      <section className="conflict-guide" aria-label="Main and the team's branch">
        <p className="muted">{readFailed ? CONFLICT_READ_FAILED : CONFLICT_UNAVAILABLE}</p>
      </section>
    );
  }

  const hasConflicts = status.conflicts.length > 0;
  if (!hasConflicts && status.behind <= 0) return null;

  return (
    <section className="conflict-guide" aria-label="Main and the team's branch">
      <h2>Main and the team's branch have drifted apart</h2>

      <p>{hasConflicts ? bothSidesText() : behindText(status.integration_branch)}</p>

      {hasConflicts && (
        <ul aria-label="Files that changed on both sides">
          {status.conflicts.map((file) => <li key={file}>{file}</li>)}
        </ul>
      )}

      {!sent && !confirming && (
        <div className="conflict-actions">
          <button className="btn" onClick={() => setConfirming(true)} disabled={busy}>
            Ask the principal to update the team's branch
          </button>
        </div>
      )}

      {confirming && (
        <div className="confirm" role="alertdialog" aria-label="Confirm asking the principal">
          <p>Ask the principal to bring {status.integration_branch} up to date with {status.main_branch}?</p>
          <p>The principal updates the team's branch and resolves the files that changed on both sides. Main is not
            overwritten.</p>
          <button className="btn primary" onClick={() => void ask()} disabled={busy} autoFocus>
            {busy ? "Asking…" : "Ask the principal"}
          </button>
          <button className="btn ghost" onClick={() => setConfirming(false)} disabled={busy}>Cancel</button>
        </div>
      )}

      {sent && <p className="muted" role="status">Asked the principal to update the team's branch.</p>}
      {actionError && <p className="error" role="alert">{actionError}</p>}
    </section>
  );
}
