// Mission Control (UX mandate §5). Every figure is computed from the snapshot or retained events; no estimates.
import { useMemo } from "react";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { AgentMark, Empty, Mono, Panel, StatusBadge, Timestamp } from "../design/primitives";
import { STATE_ORDER, stateVisual, type UiState } from "../design/states";
import { criticalPath } from "./PlanView";
import { humanizeKind } from "../shell/humanize";

export function stateCounts(tasks: TaskView[]): [UiState, number][] {
  const c = new Map<UiState, number>();
  for (const t of tasks) c.set(stateVisual(t.state).ui, (c.get(stateVisual(t.state).ui) ?? 0) + 1);
  return STATE_ORDER.filter((s) => c.has(s)).map((s) => [s, c.get(s)!]);
}

const SAMPLE_STATE: Record<UiState, string> = {
  active: "RUNNING", waiting: "READY", blocked: "HOLD", reviewing: "REVIEWING", submitted: "WORKER_DONE",
  correction: "CONTINUE", accepted: "ACCEPTED", integrated: "MERGED", failed: "WORKER_FAILED", cancelled: "CANCELLED",
  unknown: "?",
};

export function MissionControl({ snapshot, events, liveSeqs, onOpen }: {
  snapshot: Snapshot; events: DccEvent[]; liveSeqs: Set<number>;
  onOpen: (view: "principal" | "plan" | "runs" | "activity") => void;
}) {
  const tasks = snapshot.tasks;
  const counts = useMemo(() => stateCounts(tasks), [tasks]);
  const path = useMemo(() => criticalPath(tasks), [tasks]);
  const running = tasks.filter((t) => t.state === "RUNNING");
  const lease = snapshot.lease;
  const principalWorking = !!lease && lease.holder.startsWith("headless-runner");
  const lastPrincipal = useMemo(() => [...events].reverse().find((e) => e.actor_role === "principal"), [events]);
  const mission = useMemo(() => [...events].reverse().find((e) => e.kind === "owner.instruction"), [events]);
  const merges = useMemo(() => events.filter((e) => e.kind === "task.transition" &&
    (e.payload as Record<string, unknown>).to_state === "MERGED").slice(-6).reverse(), [events]);
  const attention = [
    ...tasks.filter((t) => stateVisual(t.state).ui === "failed").map((t) => ({ key: t.id, state: t.state, text: `${t.id} failed — needs principal review` })),
    ...tasks.filter((t) => stateVisual(t.state).ui === "blocked").map((t) => ({ key: t.id, state: t.state, text: `${t.id} is ${t.state.toLowerCase()}` })),
    ...(snapshot.auth_hold ? [{ key: "auth", state: "HOLD", text: `Principal activations halted: ${snapshot.auth_hold}` }] : []),
    ...(snapshot.drift && snapshot.drift.length ? [{ key: "drift", state: "HOLD", text: `State drift: ${snapshot.drift.join(", ")}` }] : []),
  ];
  const recent = events.slice(-14).reverse();

  return (
    <div className="mc">
      <div className="mc-hero">
        <div>
          <div className="eyebrow">Mission</div>
          <h1 className="mc-title">{mission ? <>Owner {String((mission.payload as Record<string, unknown>).mode ?? "mission")} <Mono>{String((mission.payload as Record<string, unknown>).message_id)}</Mono></>
            : "No mission delivered yet"}</h1>
          <div className="muted">{mission ? <>delivered <Timestamp iso={mission.observed_at_utc} /></> : "Send a mission from the Principal workspace."}</div>
        </div>
        <div className="mc-counts" aria-label="Tasks by state">
          {counts.length ? counts.map(([s, n]) => (
            <span key={s} className="mc-count"><StatusBadge state={SAMPLE_STATE[s]} /><b>{n}</b></span>
          )) : <span className="muted">no tasks</span>}
        </div>
      </div>

      <div className="mc-grid">
        <Panel title="Team" className="mc-team" actions={<button className="btn ghost" onClick={() => onOpen("principal")}>Open principal</button>}>
          <div className="member">
            <AgentMark role="principal" size={30} />
            <div className="member-main">
              <div className="member-name">Principal engineer</div>
              <div className="muted">{principalWorking ? "working on an activation" : snapshot.supervisor.running ? "idle — woken by handbacks and owner messages" : "supervisor not running"}</div>
            </div>
            <div className="member-side">{lastPrincipal ? <Timestamp iso={lastPrincipal.observed_at_utc} /> : <span className="muted">no activity</span>}</div>
          </div>
          <div className="member">
            <AgentMark role="advisor" size={30} />
            <div className="member-main"><div className="member-name">Advisor</div><div className="muted">off — consultation not authorized</div></div>
          </div>
          {running.map((t) => (
            <div className="member" key={t.id}>
              <AgentMark role="worker" id={t.id} size={30} />
              <div className="member-main">
                <div className="member-name">{t.id} <span className="muted">· {t.branch}</span></div>
                <div className="muted"><Mono>{t.model ?? snapshot.configured?.worker_model ?? "model unknown"}</Mono> · attempt {t.attempts}</div>
              </div>
              <div className="member-side"><StatusBadge state={t.state} /></div>
            </div>
          ))}
          {!running.length && <div className="muted member-empty">No worker is running.</div>}
        </Panel>

        <Panel title="Critical path" className="mc-path" actions={<button className="btn ghost" onClick={() => onOpen("plan")}>Plan</button>}>
          {path.length ? (
            <ol className="path">
              {path.map((id) => { const t = tasks.find((x) => x.id === id); return (
                <li key={id}><StatusBadge state={t?.state} compact /> <Mono>{id}</Mono> <span className="muted">{t?.branch}</span></li>); })}
            </ol>
          ) : <Empty title="Nothing outstanding" detail="Every task is merged or there are no tasks." />}
        </Panel>

        <Panel title="Needs attention" className="mc-attn">
          {attention.length ? (
            <ul className="attn">{attention.map((a) => <li key={a.key}><StatusBadge state={a.state} compact /> {a.text}</li>)}</ul>
          ) : <Empty title="Nothing needs you" detail="No failures, holds or drift." />}
        </Panel>

        <Panel title="Integrated" className="mc-merged">
          {merges.length ? (
            <ul className="merged">{merges.map((e) => <li key={e.seq}><StatusBadge state="MERGED" compact /> <Mono>{e.task_id}</Mono> <Timestamp iso={e.observed_at_utc} /></li>)}</ul>
          ) : <Empty title="No integrations recorded yet" />}
        </Panel>

        <Panel title="Live activity" className="mc-live" actions={<button className="btn ghost" onClick={() => onOpen("activity")}>All activity</button>}>
          {recent.length ? (
            <ul className="live">
              {recent.map((e) => (
                <li key={e.seq} className={liveSeqs.has(e.seq) ? "signal tone-blue" : ""}>
                  <AgentMark role={e.actor_role} id={e.task_id} size={18} />
                  <span className="live-kind" title={e.kind}>{humanizeKind(e.kind)}</span>
                  <span className="muted">{e.task_id ?? ""}</span>
                  <Timestamp iso={e.observed_at_utc} />
                </li>
              ))}
            </ul>
          ) : <Empty title="No events yet" />}
        </Panel>
      </div>
    </div>
  );
}
