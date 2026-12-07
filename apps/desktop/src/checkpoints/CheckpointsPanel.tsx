// R14B (MORN §14–§20, §22, §24): conversation checkpoints for one task.
//
// The panel is metadata-only by construction: the API returns a checkpoint id, harness, session, state, label,
// git head/branch and transcript support/kind, and this view renders every value as React text (never HTML).
// Creation asks the API to anchor a checkpoint; restore and fork have no entry point yet and say so explicitly.
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { FormEvent, JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { CheckpointCreateResult, CheckpointRecord, CheckpointsInfo } from "../api/types";
import { Mono } from "../design/primitives";

/** Shown when the API has no `/v1/projects/{id}/checkpoints` route (an older API). */
export const CHECKPOINTS_UNAVAILABLE = "checkpoints not available";
/** Restore and fork need more validation than this mission offers; the panel says so instead of hiding it. */
export const RESTORE_FORK_UNAVAILABLE = "Restore and fork are not available yet";

/**
 * Human text for every stable `checkpoints.py` refusal code. The code is the contract; its message is untrusted
 * server text shown only after this text, and an unknown code still names the code rather than guessing a cause.
 */
export const REFUSAL_TEXT: Record<string, string> = {
  worktree_changed: "The worktree changed while the checkpoint was being captured; try again.",
  dirty_worktree: "The worktree has uncommitted changes. Commit or discard them, then try again.",
  worktree_dirty: "The worktree has uncommitted changes. Commit or discard them, then try again.",
  transcript_unavailable: "The harness transcript could not be found, so a checkpoint cannot be anchored to it.",
  conversation_ahead: "The live conversation moved past the checkpoint, so it is no longer an exact anchor.",
  worktree_moved: "The worktree's head or branch changed since the checkpoint was captured.",
  run_active: "A run is active for this task. Wait for it to end before creating a checkpoint.",
  snapshot_corrupt: "The stored transcript snapshot does not match its recorded hash.",
  snapshots_disabled: "Transcript snapshots are disabled; only metadata checkpoints are available.",
  harness_version_changed: "The installed harness version differs from the one recorded at capture.",
  session_mismatch: "The current session is not the checkpoint's session.",
  task_merged: "This task is already merged; a new checkpoint would reopen integrated work.",
  principal_fork_unsupported: "Forking a principal checkpoint is not supported.",
  cross_worktree_fork_unqualified: "A Kilo fork into a different worktree is not qualified.",
  fork_artifact_conflict: "The requested task, branch or worktree already exists.",
  command_id_conflict: "A command with this id already exists with a different request; try again.",
  checkpoint_not_found: "That checkpoint no longer exists in this project.",
  checkpoint_not_valid: "That checkpoint is superseded, archived or in an unknown state.",
  confirm_required: "This action needs explicit confirmation.",
  prompt_required: "This action needs the owner's continuation instruction.",
  invalid_input: "The request was rejected as malformed (for example, the label is too long).",
};

/** Human text for a refusal code; an unknown code is surfaced by name, never guessed. */
export function refusalText(code: string, message = ""): string {
  const known = REFUSAL_TEXT[code];
  if (known) return known;
  const detail = message.trim();
  return detail ? `Checkpoint refused (${code}): ${detail}` : `Checkpoint refused (${code}).`;
}

/** Signal 2 tones: nothing unknown is ever shown as success. */
function supportTone(support: string | null | undefined): string {
  if (support === "supported") return "emerald";
  if (support === "partial") return "amber";
  if (support === "unsupported") return "rose";
  return "slate";
}

function stateTone(state: string): string {
  if (state === "valid") return "emerald";
  if (state === "degraded") return "amber";
  return "slate";
}

function timeText(iso: string): string {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? iso : new Date(t).toLocaleString();
}

function shortHead(head: string): string {
  return head.length > 12 ? `${head.slice(0, 12)}…` : head;
}

/** Newest first; equal or unparseable timestamps keep the API's order rather than inventing one. */
export function newestFirst(records: CheckpointRecord[]): CheckpointRecord[] {
  return records
    .map((record, index) => ({ record, index }))
    .sort((a, b) => {
      const ta = Date.parse(a.record.created_utc);
      const tb = Date.parse(b.record.created_utc);
      if (Number.isNaN(ta) || Number.isNaN(tb) || ta === tb) return a.index - b.index;
      return tb - ta;
    })
    .map(({ record }) => record);
}

export interface CheckpointsPanelProps {
  bridge: Bridge;
  projectId: string;
  taskId: string;
  /** The selected task's harness when the caller knows it; otherwise the newest checkpoint's harness is used. */
  harness?: string;
}

export function CheckpointsPanel({ bridge, projectId, taskId, harness }: CheckpointsPanelProps): JSX.Element {
  const labelId = useId();
  const [info, setInfo] = useState<CheckpointsInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.checkpoints(projectId, taskId);
      if (!mounted.current) return;
      setInfo(next);
      setLoaded(true);
      setLoadError(null);
    } catch (err) {
      if (!mounted.current) return;
      setInfo(null);
      setLoaded(true);
      setLoadError(String(err));
    }
  }, [bridge, projectId, taskId]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  const rows = useMemo(() => newestFirst(info?.checkpoints ?? []), [info]);
  const supportEntries = useMemo(() => Object.entries(info?.support ?? {}), [info]);

  // The selected task's harness: an explicit prop wins, else the newest checkpoint records it, else a single-entry
  // support map is unambiguous. When none of these is known the button stays enabled and the server decides.
  const newestHarness = rows[0]?.harness ?? null;
  const activeHarness = harness ?? newestHarness ?? (supportEntries.length === 1 ? supportEntries[0][0] : null);
  const activeSupport = activeHarness ? info?.support?.[activeHarness] ?? null : null;
  const unsupported = activeSupport === "unsupported";

  const create = async (event?: FormEvent) => {
    event?.preventDefault();
    if (busy) return;
    setBusy(true);
    setNotice(null);
    setRefusal(null);
    let result: CheckpointCreateResult;
    try {
      result = await bridge.createCheckpoint(projectId, taskId, label.trim());
    } catch (err) {
      result = { outcome: "failed", message: String(err) };
    }
    if (!mounted.current) return;
    setBusy(false);
    switch (result.outcome) {
      case "created":
        setLabel("");
        setNotice(`Checkpoint created: ${result.checkpoint_id}`);
        await load();
        break;
      case "refused":
        setRefusal(refusalText(result.code, result.message));
        break;
      case "unavailable":
        setRefusal(result.message || CHECKPOINTS_UNAVAILABLE);
        break;
      default:
        setRefusal(`Could not create the checkpoint: ${result.message}`);
    }
  };

  if (!loaded) {
    return (
      <section className="card ri-panel" aria-label="Checkpoints">
        <div className="card-head"><div><h3 className="card-title">Checkpoints</h3></div></div>
        <p role="status" className="ri-side-empty"><span className="spinner" aria-hidden /> Loading checkpoints…</p>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="card ri-panel" aria-label="Checkpoints">
        <div className="card-head"><div><h3 className="card-title">Checkpoints</h3></div></div>
        <p role="alert" className="error">{loadError}</p>
      </section>
    );
  }

  if (info === null) {
    return (
      <section className="card ri-panel" aria-label="Checkpoints">
        <div className="card-head"><div><h3 className="card-title">Checkpoints</h3></div></div>
        <p role="status" className="ri-side-empty">{CHECKPOINTS_UNAVAILABLE}</p>
      </section>
    );
  }

  return (
    <section className="card ri-panel" aria-label="Checkpoints">
      <div className="card-head">
        <div>
          <h3 className="card-title">Checkpoints</h3>
          <div className="card-sub">Anchors for this task&apos;s harness session. Metadata only: transcript content is never shown.</div>
        </div>
      </div>

      {supportEntries.length > 0 && (
        <table aria-label="Checkpoint harness support" className="ri-table">
          <thead><tr><th>Harness</th><th>Support</th></tr></thead>
          <tbody>
            {supportEntries.map(([name, support]) => (
              <tr key={name}>
                <td><Mono>{name}</Mono></td>
                <td><span className={`state-chip tone-${supportTone(support)}`}>{support || "unknown"}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {unsupported && (
        <p role="status" className="ri-truncated">
          Create checkpoint is disabled: the {activeHarness} harness is unsupported for checkpoints.
        </p>
      )}
      {activeSupport === "partial" && (
        <p role="status" className="ri-truncated">
          The {activeHarness} harness has partial checkpoint support: an anchor may miss some conversation details.
        </p>
      )}

      <form className="checks-create" onSubmit={(event) => { void create(event); }}>
        <label htmlFor={labelId}>Label</label>
        <input id={labelId} value={label} maxLength={200} placeholder="before refactor"
               onChange={(event) => setLabel(event.target.value)} />
        <button type="submit" className="btn primary" disabled={busy || unsupported}>
          {busy ? "Creating…" : "Create checkpoint"}
        </button>
      </form>

      {notice && <p role="status" className="muted">{notice}</p>}
      {refusal && <p role="alert" className="error">{refusal}</p>}

      <table aria-label="Checkpoints" className="ri-table">
        <thead>
          <tr><th>Created</th><th>State</th><th>Label</th><th>Head</th><th>Transcript</th><th>Harness</th></tr>
        </thead>
        <tbody>
          {rows.map((checkpoint) => (
            <tr key={checkpoint.checkpoint_id} data-checkpoint-id={checkpoint.checkpoint_id}>
              <td><time dateTime={checkpoint.created_utc}>{timeText(checkpoint.created_utc)}</time></td>
              <td><span className={`state-chip tone-${stateTone(checkpoint.state)}`}>{checkpoint.state}</span></td>
              <td>{checkpoint.label ? checkpoint.label : <span className="muted">no label</span>}</td>
              <td>
                {checkpoint.git?.head
                  ? <Mono title={checkpoint.git.head}>{shortHead(checkpoint.git.head)}</Mono>
                  : <span className="muted">unknown</span>}
              </td>
              <td>
                {checkpoint.transcript
                  ? (
                    <>
                      <span className={`state-chip tone-${supportTone(checkpoint.transcript.support)}`}>
                        {checkpoint.transcript.support ?? "unknown"}
                      </span>
                      {checkpoint.transcript.kind && <span className="muted"> · {checkpoint.transcript.kind}</span>}
                    </>
                  )
                  : <span className="muted">unknown</span>}
              </td>
              <td><Mono>{checkpoint.harness}</Mono></td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr><td colSpan={6} className="muted">No checkpoints recorded for this task.</td></tr>
          )}
        </tbody>
      </table>

      <p className="muted">{RESTORE_FORK_UNAVAILABLE}</p>
    </section>
  );
}
