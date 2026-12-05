// Owner controls (mission R2, task R2-B; D52 tiers, D50 effort).
//
// Emergency tier (pause, drain, stop, emergency stop): sent on the tap, never `confirmed`. Emergency stop alone uses
// the one-second hold. Standard tier (resume, set_execution): a short confirmation sheet, then `confirmed: true`.
// The effort control shows only what the gateway returned and never claims an effective value (D50).
import { useEffect, useState } from "react";
import { Pause, Play, Square, Waves } from "lucide-react";
import type { ExecutionInfo, ExecutionRole } from "../api/types";
import type { CommandReceipt } from "./client";
import {
  BottomNav, ConfirmSheet, ErrorNotice, HoldButton, Loading, MobileSurface, ScreenHeader,
  projectPath, type MobileClientLike, type NavTarget,
} from "./shared";

type Role = "principal" | "worker";
type Sheet = { kind: "resume" } | { kind: "effort"; role: Role; value: string | null };
type Retry = { kind: string; args: Record<string, unknown>; confirmed: boolean };

const ROLE_LABEL: Record<Role, string> = { principal: "Principal", worker: "Worker" };

function acceptanceLabel(kind: string): string {
  if (kind === "set_execution") return "Accepted — not yet applied. NEXUS does not report a confirmed effective value.";
  if (kind === "emergency_stop") return "Emergency stop accepted — not yet executed";
  return "Accepted — not yet executed";
}

function EffortRole({ role, roleInfo, onChoose }: {
  role: Role;
  roleInfo: ExecutionRole;
  onChoose: (role: Role, value: string | null) => void;
}) {
  const eff = roleInfo.reasoning_effort;
  const current = eff.current?.value ?? null;
  const supported = eff.options.length > 0;
  const takeEffect = eff.change_in_session === "next_activation"
    ? "from the next activation"
    : eff.change_in_session === "next_dispatch"
      ? "for work dispatched from now on"
      : "as the workstation applies it";
  return (
    <div className="mt-role" aria-label={`${ROLE_LABEL[role]} reasoning effort`}>
      <div className="mt-role-head">
        <span className="mt-role-name">{ROLE_LABEL[role]}</span>
        <span className="mt-mono mt-muted">{roleInfo.model_configured ?? "model unknown"}</span>
      </div>
      {roleInfo.harness && (
        <p className="mt-honest">
          {roleInfo.harness}{roleInfo.harness_version_tested ? ` ${roleInfo.harness_version_tested}` : ""}
        </p>
      )}
      <p className="mt-effort-current">
        Current override: <b>{current ?? "Model default"}</b>
        {eff.current && <> · origin {eff.current.origin} · {eff.current.level}</>}
      </p>
      <p className="mt-effort-current">Model default: {eff.model_default ?? "the harness's own default"}</p>
      {!supported ? (
        <p className="mt-muted mt-small">This harness/model declares no reasoning-effort control.</p>
      ) : (
        <div className="mt-options" role="group" aria-label={`${ROLE_LABEL[role]} reasoning effort options`}>
          <button type="button" className={`mt-option mt-touch ${current === null ? "is-current" : ""}`}
                  aria-pressed={current === null} onClick={() => onChoose(role, null)}>
            Model default
          </button>
          {eff.options.map((value) => (
            <button key={value} type="button" className={`mt-option mt-touch ${current === value ? "is-current" : ""}`}
                    aria-pressed={current === value} onClick={() => onChoose(role, value)}>
              {value}
              <span className="mt-option-token">token</span>
            </button>
          ))}
        </div>
      )}
      {eff.options.map((value) => eff.warnings[value] ? (
        <p key={`warn-${value}`} className="mt-option-warning">{value}: {eff.warnings[value]}</p>
      ) : null)}
      <p className="mt-honest">Takes effect {takeEffect}. NEXUS never reports a confirmed effective value.</p>
    </div>
  );
}

export function ControlsScreen({ client, projectId, onNavigate, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  onNavigate?: (target: NavTarget) => void;
  onPairAgain?: () => void;
}) {
  const [execution, setExecution] = useState<ExecutionInfo | null>(null);
  const [effortError, setEffortError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [commandError, setCommandError] = useState<unknown>(null);
  const [retry, setRetry] = useState<Retry | null>(null);

  useEffect(() => {
    let alive = true;
    setExecution(null);
    setEffortError(null);
    client.get<ExecutionInfo>(projectPath(projectId, "/execution"))
      .then((info) => { if (alive) setExecution(info); })
      .catch((e) => { if (alive) setEffortError(e); });
    return () => { alive = false; };
  }, [client, projectId, reload]);

  async function runCommand(kind: string, args: Record<string, unknown>, confirmed: boolean) {
    if (busy) return;
    setBusy(true);
    setCommandError(null);
    setNotice(null);
    try {
      const receipt: CommandReceipt = confirmed
        ? await client.command(projectId, kind, args, { confirmed: true })
        : await client.command(projectId, kind, args);
      setNotice(acceptanceLabel(kind));
      setRetry(null);
      if (kind === "set_execution") setReload((n) => n + 1);
      return receipt;
    } catch (e) {
      setCommandError(e);
      setRetry({ kind, args, confirmed });
      return null;
    } finally {
      setBusy(false);
    }
  }

  function chooseEffort(role: Role, value: string | null) {
    setSheet({ kind: "effort", role, value });
  }

  async function confirmSheet() {
    const target = sheet;
    if (!target) return;
    if (target.kind === "resume") {
      await runCommand("resume", {}, true);
    } else {
      const args: Record<string, unknown> = { role: target.role, control: "reasoning_effort" };
      if (target.value !== null) args.value = target.value;
      await runCommand("set_execution", args, true);
    }
    setSheet(null);
  }

  const sheetTitle = sheet?.kind === "resume"
    ? "Resume work?"
    : sheet?.kind === "effort"
      ? `Set ${ROLE_LABEL[sheet.role]} reasoning effort?`
      : "";
  const sheetBody = sheet?.kind === "resume"
    ? "Resume lets the supervisor dispatch new work again."
    : sheet?.kind === "effort"
      ? <>Set it to <b>{sheet.value ?? "Model default"}</b>. The workstation applies it; NEXUS will not claim it is effective.</>
      : null;

  return (
    <MobileSurface>
      <ScreenHeader title="Controls" subtitle="Owner commands" />

      <div className="mt-main">
        {notice && <p role="status" className="mt-notice">{notice}</p>}
        {commandError != null && (
          <ErrorNotice
            error={commandError}
            onRetry={retry ? () => void runCommand(retry.kind, retry.args, retry.confirmed) : undefined}
            onPairAgain={onPairAgain}
          />
        )}

        <section className="mt-card" aria-label="Emergency stop">
          <div className="mt-card-head">
            <div>
              <h2 className="mt-card-title">Emergency stop</h2>
              <span className="mt-card-sub">Press and hold for one second.</span>
            </div>
          </div>
          <HoldButton label="Emergency stop" holdingLabel="Keep holding to stop…"
                      onConfirm={() => void runCommand("emergency_stop", {}, false)} disabled={busy} />
        </section>

        <section className="mt-card" aria-label="Owner controls">
          <div className="mt-card-head">
            <h2 className="mt-card-title">Work</h2>
            <span className="mt-card-sub">Emergency tier is immediate; Resume asks first.</span>
          </div>
          <div className="mt-controls">
            <button type="button" className="mt-btn mt-touch" disabled={busy}
                    onClick={() => void runCommand("pause", {}, false)}>
              <Pause size={16} aria-hidden /> Pause
            </button>
            <button type="button" className="mt-btn mt-touch" disabled={busy}
                    onClick={() => void runCommand("drain", {}, false)}>
              <Waves size={16} aria-hidden /> Drain
            </button>
            <button type="button" className="mt-btn mt-touch mt-danger" disabled={busy}
                    onClick={() => void runCommand("stop", {}, false)}>
              <Square size={15} aria-hidden /> Stop
            </button>
            <button type="button" className="mt-btn mt-touch mt-wide" disabled={busy}
                    onClick={() => setSheet({ kind: "resume" })}>
              <Play size={16} aria-hidden /> Resume
            </button>
          </div>
        </section>

        <section className="mt-card" aria-label="Reasoning effort">
          <div className="mt-card-head">
            <h2 className="mt-card-title">Reasoning effort</h2>
            <span className="mt-card-sub">Declared options only</span>
          </div>
          {effortError != null ? (
            <ErrorNotice error={effortError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
          ) : execution === null ? (
            <Loading label="Loading execution options…" />
          ) : (
            <>
              <EffortRole role="principal" roleInfo={execution.roles.principal} onChoose={chooseEffort} />
              <EffortRole role="worker" roleInfo={execution.roles.worker} onChoose={chooseEffort} />
            </>
          )}
        </section>
      </div>

      <ConfirmSheet
        open={sheet !== null}
        title={sheetTitle}
        body={sheetBody}
        confirmLabel={sheet?.kind === "resume" ? "Resume" : "Set effort"}
        busy={busy}
        onConfirm={() => void confirmSheet()}
        onCancel={() => setSheet(null)}
      />

      <BottomNav active="controls" onNavigate={onNavigate ?? (() => undefined)} />
    </MobileSurface>
  );
}
