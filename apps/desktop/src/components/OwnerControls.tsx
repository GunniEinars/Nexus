// Owner controls (DCC-07). Every action is a durable command; the UI shows accepted vs executed truthfully.
import { useEffect, useRef, useState } from "react";
import { OctagonX, Pause, Play, Power, Square, Waves } from "lucide-react";
import type { Bridge } from "../api/bridge";
import { newCommandId } from "../api/bridge";
import type { CommandKind, CommandRecord, CommandState, Snapshot } from "../api/types";
import type { TerminalBridge } from "../terminal/bridge";

export interface Tracked {
  commandId: string;
  kind: CommandKind;
  /** The project the command was submitted to: status is polled there and it is only shown with that project. */
  projectId: string;
  state: CommandState | "submitting" | "error";
  /** ms epoch of the last state change (drives toast expiry; the drawer keeps the full list). */
  changedAt: number;
  detail: string;
}

export const TERMINAL = new Set(["succeeded", "failed", "rejected", "error"]);

/** What `submit` resolves with: the inbox receipt state, `"error"` when the API threw, `null` when no project. */
export type CommandOutcome = CommandState | "error" | null;

/** `submit` keeps returning void for existing fire-and-forget callers, but resolves with the receipt state where a
 *  caller needs it (an emergency stop closes task sandboxes only when the stop was accepted, D90). */
export interface SubmitCommand {
  (kind: CommandKind, args?: Record<string, unknown>): void;
  (kind: CommandKind, args?: Record<string, unknown>): Promise<CommandOutcome>;
}

/** Submit a command and follow it to a terminal state (polling the inbox). */
export function useCommands(bridge: Bridge, projectId: string | null, supervisorRunning: boolean) {
  const [tracked, setTracked] = useState<Tracked[]>([]);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    timer.current = setInterval(async () => {
      const open = tracked.filter((t) => !TERMINAL.has(t.state));
      if (!open.length) return;
      const updates = await Promise.all(open.map((t) => bridge.commandStatus(t.projectId, t.commandId)));
      setTracked((prev) => prev.map((t) => {
        const u = updates.find((x): x is CommandRecord => !!x && x.command_id === t.commandId);
        if (!u) return t;
        const detail = u.state === "accepted" && !supervisorRunning ? "waiting: no supervisor is running"
          : u.result ? summarize(u.result) : u.state;
        return u.state === t.state ? { ...t, detail } : { ...t, state: u.state, detail, changedAt: Date.now() };
      }));
    }, 1000);
    return () => { if (timer.current) clearInterval(timer.current); };
  }, [bridge, projectId, tracked, supervisorRunning]);

  async function submit(kind: CommandKind, args: Record<string, unknown> = {}): Promise<CommandOutcome> {
    if (!projectId) return null;
    const commandId = newCommandId();
    setTracked((p) => [{ commandId, projectId, kind, state: "submitting" as const, detail: "submitting…", changedAt: Date.now() }, ...p].slice(0, 20));
    try {
      const r = await bridge.command(projectId, kind, args, commandId);
      setTracked((p) => p.map((t) => t.commandId === commandId ? { ...t, state: r.state, detail: r.note, changedAt: Date.now() } : t));
      return r.state;
    } catch (e) {
      setTracked((p) => p.map((t) => t.commandId === commandId ? { ...t, state: "error", detail: String(e), changedAt: Date.now() } : t));
      return "error";
    }
  }
  // Only the selected project's commands are shown; others keep being followed in the background. The cast preserves
  // `void` for the many fire-and-forget callers while `OwnerControls` awaits the receipt state.
  return { tracked: tracked.filter((t) => t.projectId === projectId), submit: submit as SubmitCommand };
}

function summarize(r: Record<string, unknown>): string {
  if (typeof r.error === "string") return r.error;
  return Object.entries(r).filter(([, v]) => typeof v !== "object").map(([k, v]) => `${k}: ${v}`).join(" · ") || "done";
}

/** An accepted stop is anything the API did not refuse or fail; `null`/`void` means it was never submitted. */
function stopAccepted(outcome: CommandOutcome | void): boolean {
  return typeof outcome === "string" && outcome !== "rejected" && outcome !== "failed" && outcome !== "error";
}

export function OwnerControls({ bridge, projectId, snapshot, submit, terminal }: {
  bridge: Bridge; projectId: string; snapshot: Snapshot | null;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => void | Promise<CommandOutcome>;
  /** App injects the terminal bridge (D90): an accepted emergency stop closes this project's task sandboxes only. */
  terminal?: TerminalBridge;
}) {
  const [confirm, setConfirm] = useState<null | "stop" | "emergency_stop">(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [closedCount, setClosedCount] = useState<number | null>(null);
  const [closeError, setCloseError] = useState<string | null>(null);
  const running = !!snapshot?.supervisor.running;
  const paused = !!snapshot?.supervisor.paused;

  async function lifecycle(action: "supervisor_start" | "supervisor_stop") {
    setBusy(action);
    try { await bridge.control(action, projectId); } catch { /* the snapshot shows the truth */ }
    setBusy(null);
  }

  // The closed count is a short notice, like the command toasts; the tracked command keeps its own state.
  useEffect(() => {
    if (closedCount === null || closedCount === 0) return;
    const t = setTimeout(() => setClosedCount(null), 6000);
    return () => clearTimeout(t);
  }, [closedCount]);

  async function confirmCommand(kind: "stop" | "emergency_stop") {
    setConfirm(null);
    setClosedCount(null);
    setCloseError(null);
    const outcome = await submit(kind);
    // Only an accepted emergency stop may close sessions, and only `task-low`: owner shells are the owner's own.
    if (kind !== "emergency_stop" || !terminal || !stopAccepted(outcome)) return;
    try {
      setClosedCount(await terminal.closeProject(projectId, "task-low"));
    } catch (err) {
      setCloseError(`Could not close task sandbox terminals: ${String(err)}`);
    }
  }

  return (
    <>
    <div className="controls" role="toolbar" aria-label="Owner controls">
      {!running && (
        <button className="btn primary" onClick={() => lifecycle("supervisor_start")} disabled={busy !== null}
                title="Start this project's supervisor on the promoted runtime">
          <Power size={14} aria-hidden /> {busy === "supervisor_start" ? "Starting…" : "Start supervisor"}
        </button>
      )}
      {paused
        ? <button className="btn" onClick={() => submit("resume")}><Play size={14} aria-hidden /> Resume</button>
        : <button className="btn" onClick={() => submit("pause")} title="No new dispatch; running work continues">
            <Pause size={14} aria-hidden /> Pause</button>}
      <button className="btn" onClick={() => submit("drain")} title="Pause dispatch and let running work finish">
        <Waves size={14} aria-hidden /> Drain</button>
      {confirm === null && (
        <>
          <button className="btn" onClick={() => setConfirm("stop")} disabled={!running}
                  title="Stop the supervisor after this tick; running workers continue">
            <Square size={13} aria-hidden /> Stop</button>
          <button className="btn danger" onClick={() => setConfirm("emergency_stop")}
                  title="Pause, cancel running workers and the principal, stop the supervisor">
            <OctagonX size={14} aria-hidden /> Emergency stop</button>
        </>
      )}
      {confirm !== null && (
        <span className="confirm" role="alertdialog" aria-label="Confirm">
          {confirm === "stop" ? "Stop the supervisor?" : "Cancel all running work and stop?"}
          <button className="btn danger" onClick={() => void confirmCommand(confirm)} autoFocus>Confirm</button>
          <button className="btn ghost" onClick={() => setConfirm(null)}>Keep running</button>
        </span>
      )}
    </div>
    {closedCount !== null && closedCount > 0 && (
      <p className="muted small" role="status">
        {closedCount === 1 ? "1 task sandbox terminal closed" : `${closedCount} task sandbox terminals closed`}
      </p>
    )}
    {closeError && <p className="error small" role="alert">{closeError}</p>}
    </>
  );
}

export function CommandLog({ tracked }: { tracked: Tracked[] }) {
  if (!tracked.length) return null;
  return (
    <ul className="cmdlog" aria-label="Recent commands" aria-live="polite">
      {tracked.slice(0, 4).map((t) => (
        <li key={t.commandId} className={`cmd cmd-${t.state}`}>
          <span className="cmd-kind">{t.kind.replace("_", " ")}</span>
          <span className="cmd-state">{t.state === "accepted" ? "accepted (not yet executed)" : t.state}</span>
          <span className="cmd-detail">{t.detail}</span>
        </li>
      ))}
    </ul>
  );
}

/** Toast stack: commands still in flight, plus finished ones for `holdMs` after they finished. The Operations
 *  drawer keeps the full history; a toast never covers the workspace indefinitely. */
export function CommandToasts({ tracked, holdMs = 6000 }: { tracked: Tracked[]; holdMs?: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const visible = tracked.filter((t) => !TERMINAL.has(t.state) || now - t.changedAt < holdMs);
  return <CommandLog tracked={visible} />;
}
