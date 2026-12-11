// G3: the owner reviews the integration branch before it reaches main. This view renders exactly the
// `GET /v1/projects/{id}/integration-diff` contract: the changed files with a unified diff, the totals and a
// bound notice. Two owner actions: approve hands the merge panel the decision (it merges nothing here) and a
// rejection is a message to the principal. Plain words only: paths and statuses, never commit ids.
import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX } from "react";
import { DiffModeEnum, DiffView } from "@git-diff-view/react";
import "@git-diff-view/react/styles/diff-view.css";
import type { Bridge, IntegrationDiff, IntegrationDiffFile } from "../api/bridge";
import "./ReviewPanel.css";

/** Shown when the API has no `/v1/integration-diff` route (an older NEXUS). */
export const REVIEW_UNAVAILABLE = "Reviewing changes needs a newer NEXUS";
export const NOTHING_TO_REVIEW = "Nothing to review";
export const REVIEW_TRUNCATED = "These changes are large, so only part of them is shown.";
export const REJECTION_SENT = "Sent to the principal — accepted, not yet answered";

const STATUS_ICON: Record<IntegrationDiffFile["status"], string> = {
  added: "+", modified: "~", deleted: "−", renamed: "→",
};
const STATUS_LABEL: Record<IntegrationDiffFile["status"], string> = {
  added: "Added", modified: "Modified", deleted: "Deleted", renamed: "Renamed",
};

/** The unified-diff lines of one file, from its first hunk (the git headers above it are not diff content). */
export function hunksOf(patch: string): string[] {
  const lines = patch.split("\n");
  const start = lines.findIndex((line) => line.startsWith("@@"));
  return start < 0 ? [] : [lines.slice(start).join("\n")];
}

/** Added and removed lines in the hunks; file headers such as `+++`/`---` are outside every hunk. */
export function countPatch(patch: string): { additions: number; deletions: number } {
  let additions = 0;
  let deletions = 0;
  let inHunk = false;
  for (const line of patch.split("\n")) {
    if (line.startsWith("@@")) {
      inHunk = true;
    } else if (inHunk && line.startsWith("+")) {
      additions += 1;
    } else if (inHunk && line.startsWith("-")) {
      deletions += 1;
    }
  }
  return { additions, deletions };
}

export function diffTotals(files: IntegrationDiffFile[]): { additions: number; deletions: number } {
  return files.reduce((total, file) => {
    const counts = countPatch(file.patch);
    return { additions: total.additions + counts.additions, deletions: total.deletions + counts.deletions };
  }, { additions: 0, deletions: 0 });
}

export function totalsLabel(files: IntegrationDiffFile[]): string {
  const totals = diffTotals(files);
  return `${files.length} ${files.length === 1 ? "file" : "files"}, +${totals.additions} −${totals.deletions}`;
}

export function ReviewPanel(props: {
  bridge: Bridge;
  projectId: string;
  /** The merge panel takes over; this view merges nothing. */
  onApprove?: () => void;
}): JSX.Element {
  const { bridge, projectId, onApprove } = props;

  // undefined = loading, null = older NEXUS without the route.
  const [diff, setDiff] = useState<IntegrationDiff | null | undefined>(undefined);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState<null | "approve" | "reject">(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setDiff(undefined);
    setLoadError(null);
    setNote("");
    setConfirming(null);
    setBusy(false);
    setActionError(null);
    setSent(false);
    bridge.integrationDiff(projectId).then((next) => {
      if (!cancelled) setDiff(next);
    }).catch((err) => {
      if (!cancelled) setLoadError(String(err instanceof Error ? err.message : err).slice(0, 300));
    });
    return () => { cancelled = true; };
  }, [bridge, projectId]);

  const files = useMemo(() => diff?.files ?? [], [diff]);

  async function reject() {
    const text = note.trim();
    if (text === "" || busy) return;
    setBusy(true);
    setActionError(null);
    try {
      await bridge.command(projectId, "owner_message", { text: `Rejected: ${text}`, mode: "message" });
      if (!mounted.current) return;
      setConfirming(null);
      setNote("");
      setSent(true);
    } catch (err) {
      if (mounted.current) setActionError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  function approve() {
    setConfirming(null);
    onApprove?.();
  }

  const head = (
    <div className="review-head">
      <h2 className="card-title">Review changes</h2>
      <div className="card-sub">Approved work on the integration branch, before it reaches your main branch.</div>
    </div>
  );

  if (loadError !== null) {
    return (
      <section className="review-panel card" aria-label="Integration review">
        {head}
        <p className="error" role="alert">{loadError}</p>
      </section>
    );
  }

  if (diff === undefined) {
    return (
      <section className="review-panel card" aria-label="Integration review">
        {head}
        <p className="review-loading muted"><span className="spinner" aria-hidden /> Loading changes…</p>
      </section>
    );
  }

  if (diff === null) {
    return (
      <section className="review-panel card" aria-label="Integration review">
        {head}
        <p className="muted">{REVIEW_UNAVAILABLE}</p>
      </section>
    );
  }

  if (files.length === 0) {
    return (
      <section className="review-panel card" aria-label="Integration review">
        {head}
        <p className="review-empty">{NOTHING_TO_REVIEW}</p>
      </section>
    );
  }

  return (
    <section className="review-panel card" aria-label="Integration review">
      {head}

      <div className="review-summary">
        <span className="review-totals">{totalsLabel(files)}</span>
        {diff.truncated && <p className="review-truncated" role="status">{REVIEW_TRUNCATED}</p>}
      </div>

      <div className="review-body">
        <nav className="review-files" aria-label="Changed files">
          <ul className="review-file-list">
            {files.map((file, index) => (
              <li key={`${file.path}:${index}`} className="review-file"
                  aria-label={`${STATUS_LABEL[file.status]} ${file.path}`}
                  data-status={file.status}>
                <span className={`review-status review-status-${file.status}`} aria-hidden>
                  {STATUS_ICON[file.status]}
                </span>
                <span className="review-path mono">{file.path}</span>
              </li>
            ))}
          </ul>
        </nav>

        <div className="review-diffs">
          {files.map((file, index) => {
            const hunks = hunksOf(file.patch);
            return (
              <section key={`${file.path}:${index}`} className="review-file-diff"
                       aria-label={`Changes in ${file.path}`}>
                <div className="review-file-head">
                  <span className={`review-status review-status-${file.status}`} aria-hidden>
                    {STATUS_ICON[file.status]}
                  </span>
                  <span className="review-file-label">{STATUS_LABEL[file.status]}</span>
                  <span className="review-path mono">{file.path}</span>
                </div>
                {hunks.length > 0 ? (
                  <DiffView
                    data={{
                      oldFile: { fileName: file.path, content: "" },
                      newFile: { fileName: file.path, content: "" },
                      hunks,
                    }}
                    diffViewMode={DiffModeEnum.Unified}
                    diffViewTheme="light"
                  />
                ) : (
                  <p className="review-no-text muted">No line changes to show.</p>
                )}
              </section>
            );
          })}
        </div>
      </div>

      <div className="review-actions">
        <div className="review-note">
          <label htmlFor="review-rejection-note">Rejection note</label>
          <textarea id="review-rejection-note" rows={3} value={note}
                    placeholder="What should the principal change?"
                    onChange={(event) => { setNote(event.currentTarget.value); setSent(false); }} />
        </div>
        <div className="review-buttons">
          {onApprove && (
            <button type="button" className="btn primary" disabled={busy}
                    onClick={() => setConfirming("approve")}>
              Approve
            </button>
          )}
          <button type="button" className="btn danger" disabled={busy || note.trim() === ""}
                  onClick={() => setConfirming("reject")}>
            Reject with a note
          </button>
        </div>
      </div>

      {confirming === "approve" && (
        <div className="review-confirm" role="alertdialog" aria-label="Continue to approval">
          <p>Approve these changes?</p>
          <p>Nothing is merged yet. The merge panel takes over so you can finish the merge.</p>
          <button type="button" className="btn primary" onClick={approve} autoFocus>
            Continue to merge
          </button>
          <button type="button" className="btn ghost" onClick={() => setConfirming(null)}>Cancel</button>
        </div>
      )}

      {confirming === "reject" && (
        <div className="review-confirm" role="alertdialog" aria-label="Reject these changes?">
          <p>Reject these changes?</p>
          <p>Your note is sent to the principal: “{note.trim()}”</p>
          <button type="button" className="btn danger" onClick={() => void reject()} disabled={busy} autoFocus>
            {busy ? "Sending…" : "Confirm rejection"}
          </button>
          <button type="button" className="btn ghost" onClick={() => setConfirming(null)} disabled={busy}>
            Cancel
          </button>
        </div>
      )}

      {actionError !== null && <p className="error" role="alert">{actionError}</p>}
      {sent && note === "" && <p className="review-sent" role="status">{REJECTION_SENT}</p>}
    </section>
  );
}
