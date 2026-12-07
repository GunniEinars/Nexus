// Team (mission R15, task R15B): the mobile model and capacity owner controls.
//
// The SETUI audit (docs/product/SETTINGS_AUDIT.md §2–§3) found worker concurrency and model selection missing on
// mobile. This screen reads the project snapshot the mobile client already serves and submits the existing owner
// commands through the same client and permission tiers as ControlsScreen:
//   set_model {role: "worker", model}   -> standard tier, sent with `confirmed: true`
//   set_capacity {max_workers}          -> standard tier, sent with `confirmed: true`
//
// Every change is confirmed first. The 202 receipt is never treated as applied: the screen then follows the command
// record (GET /commands) and shows the server's own outcome or refusal, e.g. an unauthorized provider. A gateway
// 403 for a restricted kind becomes the shared "Use the workstation for this" notice, never a crash.
//
// Model ids, capacity values and server error strings are untrusted display text: React text only, never HTML.
import { useEffect, useRef, useState } from "react";
import type { CommandRecord, Snapshot } from "../api/types";
import { teamSnapshotView, type TeamSnapshotView } from "./client";
import {
  ConfirmSheet, ErrorNotice, Loading, MobileSurface, ScreenHeader, projectPath,
  type MobileClientLike,
} from "./shared";

const POLL_MS = 2000;
const FOLLOW_MS = 30000;
const OUTCOME_PENDING = "Outcome not reported yet — check the command log in Controls or on the desktop.";

type Sheet =
  | { kind: "model"; model: string }
  | { kind: "capacity"; maxWorkers: number };

interface Outcome {
  tone: "success" | "error" | "pending";
  text: string;
}

function recordError(record: CommandRecord): string {
  const error = record.result?.error;
  if (typeof error === "string" && error.trim() !== "") return error;
  return `The workstation returned ${record.state} without a reason.`;
}

export function TeamScreen({ client, projectId, onBack, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  onBack?: () => void;
  onPairAgain?: () => void;
}) {
  const [team, setTeam] = useState<TeamSnapshotView | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  const [maxInput, setMaxInput] = useState("");

  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [commandError, setCommandError] = useState<unknown>(null);
  const [retry, setRetry] = useState<{ kind: string; args: Record<string, unknown> } | null>(null);

  const mounted = useRef(true);
  const followTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (followTimer.current !== null) {
        clearTimeout(followTimer.current);
        followTimer.current = null;
      }
    };
  }, []);

  useEffect(() => {
    let alive = true;
    setTeam(null);
    setLoadError(null);
    client
      .get<Snapshot>(projectPath(projectId, "/snapshot"))
      .then((snapshot) => {
        if (!alive) return;
        const view = teamSnapshotView(snapshot);
        setTeam(view);
        setMaxInput(view.max_workers === null ? "" : String(view.max_workers));
      })
      .catch((error) => { if (alive) setLoadError(error); });
    return () => { alive = false; };
  }, [client, projectId, reload]);

  const workerModel = team?.worker_model ?? null;
  const choices = team?.authorized_worker_models ?? [];
  const maxText = maxInput.trim();
  const maxNumber = maxText === "" ? null : Number(maxText);
  const maxValid = maxNumber !== null && Number.isInteger(maxNumber) && maxNumber >= 1 && maxNumber <= 16;
  const capacityChanged = maxValid && maxNumber !== team?.max_workers;

  async function runCommand(kind: string, args: Record<string, unknown>) {
    if (busy) return;
    setBusy(true);
    setCommandError(null);
    setNotice(null);
    setOutcome(null);
    setRetry(null);
    try {
      const receipt = await client.command(projectId, kind, args, { confirmed: true });
      setNotice(
        `Accepted — not yet applied (${receipt.state}). The supervisor executes it on its next tick; ` +
        "this screen follows the command record for the result.",
      );
      followOutcome(receipt.command_id);
    } catch (error) {
      setCommandError(error);
      setRetry({ kind, args });
    } finally {
      setBusy(false);
    }
  }

  /**
   * The 202 receipt is not proof of execution (D35). Follow this exact command id through the read-only command
   * record so a server-side refusal (for example a provider outside `allowed_worker_providers`) is shown verbatim.
   */
  function followOutcome(commandId: string) {
    if (followTimer.current !== null) {
      clearTimeout(followTimer.current);
      followTimer.current = null;
    }
    const deadline = Date.now() + FOLLOW_MS;
    const tick = async () => {
      if (!mounted.current) return;
      let finished = false;
      try {
        const data = await client.get<{ commands?: CommandRecord[] }>(projectPath(projectId, "/commands"));
        if (!mounted.current) return;
        const record = (data?.commands ?? []).find((item) => item.command_id === commandId);
        if (record?.state === "succeeded") {
          setOutcome({ tone: "success", text: "Applied by the workstation." });
          setReload((n) => n + 1);
          finished = true;
        } else if (record && (record.state === "rejected" || record.state === "failed")) {
          setOutcome({ tone: "error", text: recordError(record) });
          finished = true;
        }
      } catch {
        // A read failure is not an outcome: keep following until the deadline.
      }
      if (finished || !mounted.current) return;
      if (Date.now() >= deadline) {
        setOutcome({ tone: "pending", text: OUTCOME_PENDING });
        return;
      }
      followTimer.current = setTimeout(() => { void tick(); }, POLL_MS);
    };
    void tick();
  }

  async function confirmSheet() {
    const target = sheet;
    if (!target) return;
    if (target.kind === "model") {
      await runCommand("set_model", { role: "worker", model: target.model });
    } else {
      await runCommand("set_capacity", { max_workers: target.maxWorkers });
    }
    setSheet(null);
  }

  const sheetTitle = sheet?.kind === "model"
    ? "Set the worker model?"
    : sheet?.kind === "capacity"
      ? "Change the worker capacity?"
      : "";
  const sheetBody = sheet?.kind === "model"
    ? <>Set the worker model to <b>{sheet.model}</b>. It applies to tasks dispatched from now on; running work keeps
        its model.</>
    : sheet?.kind === "capacity"
      ? <>Set the maximum number of workers to <b>{sheet.maxWorkers}</b>
          {team?.max_workers != null ? ` (currently ${team.max_workers})` : ""}. It applies from the next scheduling
          tick; running work is unaffected.</>
      : null;

  return (
    <MobileSurface>
      <ScreenHeader title="Team" subtitle="Models and capacity" onBack={onBack} />

      <div className="mt-main is-notabbed">
        {loadError != null ? (
          <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : team === null ? (
          <Loading label="Loading the team configuration…" />
        ) : (
          <>
            {notice && <p role="status" className="mt-notice">{notice}</p>}
            {outcome && (
              <p role={outcome.tone === "error" ? "alert" : "status"}
                 className={outcome.tone === "error" ? "mt-warning" : "mt-notice"}>
                {outcome.text}
              </p>
            )}
            {commandError != null && (
              <ErrorNotice
                error={commandError}
                onRetry={retry ? () => void runCommand(retry.kind, retry.args) : undefined}
                onPairAgain={onPairAgain}
              />
            )}

            <section className="mt-card" aria-label="Models">
              <div className="mt-card-head">
                <div>
                  <h2 className="mt-card-title">Models</h2>
                  <span className="mt-card-sub">Configured, not observed</span>
                </div>
              </div>

              <div className="mt-role" aria-label="Principal model">
                <div className="mt-role-head">
                  <span className="mt-role-name">Principal</span>
                  <span className="mt-mono mt-muted">{team.principal_model ?? "not configured"}</span>
                </div>
                <p className="mt-honest">Read-only on mobile; change the principal model on the desktop.</p>
              </div>

              <div className="mt-role" aria-label="Worker model">
                <div className="mt-role-head">
                  <span className="mt-role-name">Worker</span>
                  <span className="mt-mono mt-muted">{team.worker_model ?? "not configured"}</span>
                </div>
                {choices.length === 0 ? (
                  <p className="mt-warning">
                    The snapshot lists no worker model, so there is no authorized choice to send.
                  </p>
                ) : (
                  <>
                    <p className="mt-honest">
                      Only the models this project snapshot lists as authorized. A provider outside the owner's
                      allowed worker routes is refused by the workstation.
                    </p>
                    <div className="mt-options" role="group" aria-label="Worker model options">
                      {choices.map((model) => (
                        <button
                          key={model}
                          type="button"
                          className={`mt-option mt-touch ${model === workerModel ? "is-current" : ""}`}
                          aria-pressed={model === workerModel}
                          disabled={model === workerModel || busy}
                          onClick={() => setSheet({ kind: "model", model })}
                        >
                          {model}
                          {model === workerModel && <span className="mt-option-token">current</span>}
                        </button>
                      ))}
                    </div>
                    {choices.length === 1 && (
                      <p className="mt-honest">
                        The snapshot lists no other authorized worker model; use the desktop Team Builder to change it.
                      </p>
                    )}
                  </>
                )}
              </div>
            </section>

            <section className="mt-card" aria-label="Capacity">
              <div className="mt-card-head">
                <div>
                  <h2 className="mt-card-title">Capacity</h2>
                  <span className="mt-card-sub">Project workers</span>
                </div>
              </div>

              <dl className="mt-usage-totals">
                <div className="mt-usage-row">
                  <dt>Max workers</dt>
                  <dd className="mt-mono">{team.max_workers ?? "not reported"}</dd>
                </div>
                <div className="mt-usage-row">
                  <dt>Local workers</dt>
                  <dd className="mt-mono">{team.local_max_workers ?? "not reported"}</dd>
                </div>
              </dl>

              <div className="mt-field">
                <label htmlFor="team-max-workers">Maximum workers (1–16)</label>
                <input
                  id="team-max-workers"
                  className="mt-input"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={16}
                  step={1}
                  value={maxInput}
                  disabled={busy}
                  onChange={(event) => setMaxInput(event.target.value)}
                />
              </div>
              <button
                type="button"
                className="mt-btn mt-touch is-block mt-primary"
                disabled={!maxValid || !capacityChanged || busy}
                onClick={() => {
                  if (maxNumber !== null && maxValid) setSheet({ kind: "capacity", maxWorkers: maxNumber });
                }}
              >
                Change capacity
              </button>
              <p className="mt-honest">
                Changes apply from the next scheduling tick; running work is unaffected.
              </p>
            </section>

            <p className="mt-honest">{team.source}.</p>
          </>
        )}
      </div>

      <ConfirmSheet
        open={sheet !== null}
        title={sheetTitle}
        body={sheetBody}
        confirmLabel={sheet?.kind === "model" ? "Set model" : "Change capacity"}
        busy={busy}
        onConfirm={() => void confirmSheet()}
        onCancel={() => setSheet(null)}
      />
    </MobileSurface>
  );
}
