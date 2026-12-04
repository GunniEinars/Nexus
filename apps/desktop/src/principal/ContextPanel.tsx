// Principal workspace context panel (SIGNAL_2.md §6 Principal): who the principal is and what it is doing, the session,
// what the team is doing right now, recent integrations and the session actions. Everything comes from the snapshot,
// the retained events and the conversation; nothing is inferred beyond what those record.
import { useState } from "react";
import { CircleStop, GitMerge, RotateCcw, Users } from "lucide-react";
import type { CommandKind, ConversationItem, DccEvent, Snapshot, TaskView } from "../api/types";
import { describeEvent } from "../activity/describe";
import { AgentMark, Mono, Timestamp, Unknown } from "../design/primitives";

export interface TeamMember { task: TaskView; model: string | null; latest: DccEvent | null }

/** Running workers from the snapshot, each with its latest worker event (for a human description). */
export function teamNow(snapshot: Snapshot | null, events: DccEvent[]): TeamMember[] {
  if (!snapshot) return [];
  const latest = new Map<string, DccEvent>();
  for (const e of events) if (e.task_id && e.actor_role === "worker") latest.set(e.task_id, e);
  const runModel = new Map<string, string | null>();
  for (const r of snapshot.runs) if (r.task_id && r.role !== "principal") runModel.set(r.task_id, r.model);
  return snapshot.tasks.filter((t) => t.state === "RUNNING")
    .map((t) => ({ task: t, model: runModel.get(t.id) ?? t.model ?? null, latest: latest.get(t.id) ?? null }));
}

/** Integrations (transitions to MERGED), newest first. */
export function recentIntegrations(events: DccEvent[], limit = 5): DccEvent[] {
  const out: DccEvent[] = [];
  for (let i = events.length - 1; i >= 0 && out.length < limit; i--) {
    const e = events[i];
    if (e.kind === "task.transition" && (e.payload as Record<string, unknown>)?.to_state === "MERGED") out.push(e);
  }
  return out;
}

export function ContextPanel({ snapshot, events, working, lastSession, submit }: {
  snapshot: Snapshot | null; events: DccEvent[]; working: boolean; lastSession: ConversationItem | undefined;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
}) {
  const [confirmNew, setConfirmNew] = useState(false);
  const [busy, setBusy] = useState<null | "stop" | "new">(null);
  const team = teamNow(snapshot, events);
  const merged = recentIntegrations(events);
  const supervisorRunning = !!snapshot?.supervisor.running;
  const state = working ? { label: "Working", tone: "violet", live: true }
    : supervisorRunning ? { label: "Idle", tone: "slate", live: false } : { label: "Supervisor not running", tone: "amber", live: false };

  async function run(kind: "stop" | "new") {
    setBusy(kind);
    try {
      if (kind === "stop") await submit("cancel_principal", { reason: "owner stop from workspace" });
      else { await submit("new_principal_session", { reason: "owner request" }); setConfirmNew(false); }
    } finally { setBusy(null); }
  }

  return (
    <div className="pw-ctx">
      <section className={`pw-ctx-card pw-identity ${working ? "is-working" : ""}`} aria-label="Principal identity">
        <div className="pw-id-top">
          <div className="pw-id-mark"><AgentMark role="principal" size={40} /></div>
          <div className="pw-id-text">
            <div className="pside-name">Principal engineer</div>
            <div className="pw-id-model">{lastSession?.model ? <Mono title="observed model of the last activation">{lastSession.model}</Mono>
              : <>model <Unknown what="observed model" /></>}</div>
          </div>
        </div>
        <div className="pw-id-state">
          <span className={`state-chip tone-${state.tone} ${state.live ? "live" : ""}`}>{state.label}</span>
          <span className="pw-id-note">{working ? "holds the activation lease"
            : supervisorRunning ? "woken by messages and handbacks" : "messages wait in the inbox"}</span>
        </div>
        {snapshot?.auth_hold && <p className="pw-hold" role="alert">Activations halted: {snapshot.auth_hold}</p>}
        <dl className="pw-kv">
          <dt>Configured</dt><dd>{snapshot?.configured?.architect_model ? <Mono>{snapshot.configured.architect_model}</Mono> : <Unknown what="configured model" />}</dd>
          <dt>Advisor</dt><dd className="muted">off (not authorized)</dd>
        </dl>
      </section>

      <section className="pw-ctx-card" aria-label="Session">
        <h3 className="pw-ctx-title">Session</h3>
        <dl className="pw-kv">
          <dt>Session</dt><dd>{lastSession?.session_id ? <Mono title={lastSession.session_id}>{lastSession.session_id.slice(0, 13)}…</Mono> : <Unknown what="session" />}</dd>
          <dt>Last activation</dt><dd><Timestamp iso={lastSession?.observed_at_utc} /></dd>
          {working && snapshot?.lease && <><dt>Lease since</dt><dd><Timestamp iso={snapshot.lease.acquired} /></dd></>}
        </dl>
        <div className="pw-actions">
          {working && (
            <button type="button" className="btn danger" disabled={busy === "stop"} onClick={() => void run("stop")}>
              <CircleStop size={14} aria-hidden /> Stop principal
            </button>
          )}
          {!confirmNew ? (
            <button type="button" className="btn" onClick={() => setConfirmNew(true)}>
              <RotateCcw size={14} aria-hidden /> New session
            </button>
          ) : (
            <div className="pw-confirm" role="group" aria-label="Confirm new principal session">
              <p>Start a new principal session? The next activation begins without the current session's context. This history stays here.</p>
              <div className="pw-confirm-row">
                <button type="button" className="btn primary" disabled={busy === "new"} onClick={() => void run("new")}>Start new session</button>
                <button type="button" className="btn ghost" onClick={() => setConfirmNew(false)}>Cancel</button>
              </div>
            </div>
          )}
        </div>
      </section>

      <section className="pw-ctx-card" aria-label="Team now">
        <h3 className="pw-ctx-title"><Users size={14} aria-hidden /> Team now <span className="count-chip tone-blue">{team.length}</span></h3>
        {team.length ? (
          <ul className="pw-team">
            {team.map(({ task, model, latest }) => (
              <li key={task.id} className="pw-team-row">
                <AgentMark role="worker" id={task.id} size={26} />
                <div className="pw-team-main">
                  <div className="pw-team-name">Worker {task.id}{model ? <span className="pw-team-model"> · <Mono>{model}</Mono></span> : null}</div>
                  <div className="pw-team-doing" title={latest?.kind}>{latest ? describeEvent(latest).title : "starting…"}</div>
                </div>
                {latest && <span className="pw-team-time"><Timestamp iso={latest.observed_at_utc} /></span>}
              </li>
            ))}
          </ul>
        ) : <p className="pw-ctx-empty">No worker is running.</p>}
      </section>

      <section className="pw-ctx-card" aria-label="Recent integrations">
        <h3 className="pw-ctx-title"><GitMerge size={14} aria-hidden /> Recent integrations</h3>
        {merged.length ? (
          <ul className="pw-merged">
            {merged.map((e) => (
              <li key={e.seq}><span className="pw-merged-dot" aria-hidden /><span className="pw-merged-title">{describeEvent(e).title}</span>
                <span className="pw-team-time"><Timestamp iso={e.observed_at_utc} /></span></li>
            ))}
          </ul>
        ) : <p className="pw-ctx-empty">No integration in the retained events.</p>}
      </section>
    </div>
  );
}
