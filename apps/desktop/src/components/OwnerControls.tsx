// Owner controls (DCC-07). Every action is a durable command; the UI shows accepted vs executed truthfully.
import { useEffect, useRef, useState } from "react";
import { OctagonX, Pause, Play, Power, Square, Waves } from "lucide-react";
import type { Bridge } from "../api/bridge";
import { newCommandId } from "../api/bridge";
import type { CommandKind, CommandRecord, CommandState, Snapshot } from "../api/types";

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

  async function submit(kind: CommandKind, args: Record<string, unknown> = {}) {
    if (!projectId) return;
    const commandId = newCommandId();
    setTracked((p) => [{ commandId, projectId, kind, state: "submitting" as const, detail: "submitting…", changedAt: Date.now() }, ...p].slice(0, 20));
    try {
      const r = await bridge.command(projectId, kind, args, commandId);
      setTracked((p) => p.map((t) => t.commandId === commandId ? { ...t, state: r.state, detail: r.note, changedAt: Date.now() } : t));
    } catch (e) {
      setTracked((p) => p.map((t) => t.commandId === commandId ? { ...t, state: "error", detail: String(e), changedAt: Date.now() } : t));
    }
  }
  // Only the selected project's commands are shown; others keep being followed in the background.
  return { tracked: tracked.filter((t) => t.projectId === projectId), submit };
}

function summarize(r: Record<string, unknown>): string {
  if (typeof r.error === "string") return r.error;
  return Object.entries(r).filter(([, v]) => typeof v !== "object").map(([k, v]) => `${k}: ${v}`).join(" · ") || "done";
}

export function OwnerControls({ bridge, projectId, snapshot, submit }: {
  bridge: Bridge; projectId: string; snapshot: Snapshot | null;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => void;
}) {
  const [confirm, setConfirm] = useState<null | "stop" | "emergency_stop">(null);
  const [busy, setBusy] = useState<string | null>(null);
  const running = !!snapshot?.supervisor.running;
  const paused = !!snapshot?.supervisor.paused;

  async function lifecycle(action: "supervisor_start" | "supervisor_stop") {
    setBusy(action);
    try { await bridge.control(action, projectId); } catch { /* the snapshot shows the truth */ }
    setBusy(null);
  }

  return (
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
          <button className="btn danger" onClick={() => { submit(confirm); setConfirm(null); }} autoFocus>Confirm</button>
          <button className="btn ghost" onClick={() => setConfirm(null)}>Keep running</button>
        </span>
      )}
    </div>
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
