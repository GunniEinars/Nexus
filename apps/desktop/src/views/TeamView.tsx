// Team (SIGNAL_2.md §6): the live AI engineering team as agent INSTANCES — principal, advisor (off unless the owner
// authorizes it, D14), supervisor/dispatcher and worker instances — with principal↔worker relations taken from
// events (delegation, handback, review, correction, integration). The task dependency graph belongs to Plan.
// Animation only for events that arrived live; idle shows a compact "team at rest" roster instead of a big canvas.
import { useEffect, useMemo, useState } from "react";
import type { JSX, ReactNode } from "react";
import { Activity, ArrowUpRight, Bot, BrainCircuit, CheckCircle2, GitMerge, Lightbulb, Radar, RotateCcw, Undo2 } from "lucide-react";
import "./TeamView.css";
import type { DccEvent, RunView, Snapshot } from "../api/types";
import { describeEvent, groupActivity } from "../activity/describe";
import { AgentMark, Empty, Mono, StatusBadge, Timestamp, Unknown, relativeTime } from "../design/primitives";
import { stateVisual } from "../design/states";
import { principalWorking } from "../shell/status";
import { TeamCanvas, supervisorLine, type AgentKey } from "../team/TeamCanvas";
import { RELATIONS, RELATION_META, buildTeam, elapsed, plural, type RelationKind, type WorkerInstance } from "../team/model";
import { workerNodeId } from "./teamLayout";

export { latestRun, teamTopology } from "./teamLayout";

/** Finished worker instances shown on the canvas when the owner asks for them. */
export const RECENT_FINISHED = 6;

function useNow(ms: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(t); }, [ms]);
  return now;
}

/** Workers drawn on the canvas: every running instance, plus recent finished ones on request. Pure (tested). */
export function canvasWorkers(workers: WorkerInstance[], showFinished: boolean): WorkerInstance[] {
  const running = workers.filter((w) => w.running);
  if (!showFinished) return running;
  return [...running, ...workers.filter((w) => !w.running).slice(0, RECENT_FINISHED)];
}

export function TeamView(props: {
  snapshot: Snapshot;
  liveSeqs: Set<number>;
  events: DccEvent[];
  onOpenRun: (runId: string) => void;
}): JSX.Element {
  const { snapshot, liveSeqs, events, onOpenRun } = props;
  const team = useMemo(() => buildTeam(snapshot, events), [snapshot, events]);
  const running = team.workers.filter((w) => w.running);
  const finished = team.workers.filter((w) => !w.running);
  const pWorking = principalWorking(snapshot);
  const idle = running.length === 0 && !pWorking;
  const now = useNow(running.length ? 1000 : 30000);

  const [showFinished, setShowFinished] = useState(false);
  const [hovered, setHovered] = useState<AgentKey | null>(null);
  const [selected, setSelected] = useState<AgentKey | null>(null);
  const onCanvas = useMemo(() => canvasWorkers(team.workers, showFinished), [team.workers, showFinished]);
  const byKey = useMemo(() => new Map(team.workers.map((w) => [workerNodeId(w.taskId), w])), [team.workers]);
  const effective: AgentKey = selected && (byKey.has(selected) || !selected.startsWith("worker:"))
    ? selected : running[0] ? workerNodeId(running[0].taskId) : "principal";
  const feed = useMemo(() => groupActivity(events, { includeLow: false, limit: 9 }), [events]);

  const statusLine = running.length
    ? `${plural(running.length, ["worker", "workers"])} running in parallel · principal ${pWorking ? "working" : "idle until a handback"}`
    : pWorking ? "Principal working · no worker running" : "Team at rest · no worker running";

  return (
    <div className="team-view">
      <header className="team-strip">
        <div className={`team-status tone-${running.length ? "blue" : pWorking ? "violet" : "emerald"}`}>
          <span className="pulse-dot" aria-hidden />
          <span className="team-status-text">{statusLine}</span>
          {team.queued.length > 0 && (
            <span className="muted small"> · {plural(team.queued.length, ["task waits", "tasks wait"])} for a worker (see Plan)</span>
          )}
        </div>
        <div className="team-strip-right">
          <ul className="team-legend" aria-label="Relation legend">
            {RELATIONS.map((k) => (
              <li key={k} className={`tone-${RELATION_META[k].tone}`}><span className="team-legend-line" aria-hidden />{RELATION_META[k].label.toLowerCase()}</li>
            ))}
          </ul>
          {finished.length > 0 && (
            <label className="team-toggle">
              <input type="checkbox" checked={showFinished} onChange={(e) => setShowFinished(e.target.checked)} />
              <span className="team-toggle-track" aria-hidden><span /></span>
              Show recently finished workers
            </label>
          )}
        </div>
      </header>

      <div className="team-layout">
        <div className="team-main">
          <section className={`card team-stage${onCanvas.length ? "" : " is-compact"}`} aria-label="Team topology">
            <TeamCanvas snapshot={snapshot} workers={onCanvas} principalWorking={pWorking} principalLast={team.principalLast}
                        liveSeqs={liveSeqs} now={now} hovered={hovered} selected={effective}
                        onHover={setHovered} onSelect={setSelected} />
            {onCanvas.length === 0 && (
              <p className="team-stage-note muted small">
                {snapshot.supervisor.running
                  ? "No worker is running. Workers appear here, wired to the principal, the moment the supervisor dispatches one."
                  : "The supervisor is not running, so nothing is dispatched."}
              </p>
            )}
          </section>

          {onCanvas.length === 0 && (
            <AtRest idle={idle} team={team} snapshot={snapshot} now={now} selected={effective} onSelect={setSelected} onHover={setHovered} />
          )}
        </div>

        <aside className="team-side">
          <AgentDetails agent={effective} team={team} snapshot={snapshot} principalWorking={pWorking} now={now} onOpenRun={onOpenRun} />
          <Roster team={team} snapshot={snapshot} principalWorking={pWorking} hovered={hovered} onHover={setHovered} onOpenRun={onOpenRun} />
          <section className="card team-log" aria-label="Team activity">
            <header className="card-head">
              <div><h2 className="card-title">Team activity</h2><div className="card-sub">Delegations, handbacks, reviews and results, newest first</div></div>
              <Activity size={16} className="muted" aria-hidden />
            </header>
            {feed.length ? (
              <ol className="team-log-list">
                {feed.map((x) => (
                  <li key={x.key} className={`team-log-item tone-${x.tone}${x.raw.some((e) => liveSeqs.has(e.seq)) ? " signal" : ""}`}>
                    <span className="dot" aria-hidden />
                    <AgentMark role={x.actorRole} id={x.raw[0]?.task_id} size={20} />
                    <span className="team-log-main">
                      <span className="team-log-title" title={x.raw.map((e) => e.kind).join(", ")}>{x.title}</span>
                      {x.detail && <span className="team-log-detail">{x.detail}</span>}
                    </span>
                    <span className="team-log-time" title={x.at}>{relativeTime(x.at, now) ?? ""}</span>
                  </li>
                ))}
              </ol>
            ) : <p className="team-log-empty muted small">No team events in the retained history yet.</p>}
          </section>
        </aside>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div className="team-fact"><dt>{label}</dt><dd>{children}</dd></div>;
}

function RelationCounts({ counts }: { counts: Record<RelationKind, number> }) {
  const present = RELATIONS.filter((k) => counts[k] > 0);
  if (!present.length) return <span className="muted small">none in the retained events</span>;
  return (
    <span className="team-rel-counts">
      {present.map((k) => <span key={k} className={`tc-rel tone-${RELATION_META[k].tone}`}>{plural(counts[k], RELATION_META[k].noun)}</span>)}
    </span>
  );
}

function AgentDetails({ agent, team, snapshot, principalWorking: pWorking, now, onOpenRun }: {
  agent: AgentKey; team: ReturnType<typeof buildTeam>; snapshot: Snapshot; principalWorking: boolean; now: number;
  onOpenRun: (runId: string) => void;
}) {
  let head: ReactNode, body: ReactNode, run: RunView | null = null, tone = "slate";
  if (agent === "principal") {
    tone = "violet";
    run = team.principalRun;
    const last = team.principalLast;
    head = <><span className="team-det-avatar tc-hex-mini"><BrainCircuit size={18} aria-hidden /></span>
      <div className="team-det-id"><div className="team-det-name">Principal</div><div className="team-det-role">Plans, delegates, reviews and integrates</div></div>
      <span className="state-chip tone-violet">{pWorking ? "Working" : "Idle"}</span></>;
    body = <dl className="team-facts">
      <Fact label="Model">{last?.model ? <><Mono>{last.model}</Mono> <span className="tc-tag">observed</span></>
        : snapshot.configured?.architect_model ? <><Mono>{snapshot.configured.architect_model}</Mono> <span className="tc-tag">configured</span></> : <Unknown what="model" />}</Fact>
      <Fact label="Last activity">{last ? <>{describeEvent(last).title} · <Timestamp iso={last.observed_at_utc} /></> : <span className="muted">none retained</span>}</Fact>
      <Fact label="Relations">{<RelationCounts counts={team.relationTotals} />}</Fact>
    </dl>;
  } else if (agent === "advisor") {
    head = <><span className="team-det-avatar is-off"><Lightbulb size={18} aria-hidden /></span>
      <div className="team-det-id"><div className="team-det-name">Advisor</div><div className="team-det-role">Second opinion for the principal</div></div>
      <span className="state-chip tone-slate">Off</span></>;
    body = <p className="team-det-note muted small">off — not authorized (D14). The principal does not consult an advisor; enabling one is a billed
      route that needs the owner's explicit authorization.</p>;
  } else if (agent === "supervisor") {
    const s = snapshot.supervisor;
    tone = s.running && !s.paused ? "cyan" : "amber";
    const runningCount = team.workers.filter((w) => w.running).length;
    head = <><span className="team-det-avatar"><Radar size={18} aria-hidden /></span>
      <div className="team-det-id"><div className="team-det-name">Supervisor</div><div className="team-det-role">Dispatches workers and wakes the principal</div></div>
      <span className={`state-chip tone-${tone}`}>{!s.running ? "Offline" : s.paused ? "Paused" : "Running"}</span></>;
    body = <dl className="team-facts">
      <Fact label="Dispatch">{supervisorLine(snapshot, runningCount)}</Fact>
      <Fact label="Last tick">{s.running ? <Timestamp iso={s.last_tick} /> : <span className="muted">not running</span>}</Fact>
      <Fact label="Worker slots">{snapshot.configured?.max_workers != null
        ? <>{snapshot.configured.max_workers} <span className="tc-tag">configured</span></> : <Unknown what="worker slots" />}</Fact>
    </dl>;
  } else {
    const w = team.workers.find((x) => workerNodeId(x.taskId) === agent);
    if (!w) return null;
    const v = stateVisual(w.task.state);
    tone = v.tone;
    run = w.run;
    const el = w.running ? elapsed(w.startedIso, now) : null;
    head = <><span className="team-det-avatar is-round"><Bot size={18} aria-hidden /></span>
      <div className="team-det-id"><div className="team-det-name">Worker <Mono>{w.taskId}</Mono></div>
        <div className="team-det-role">{w.running ? "Building its assignment" : "Finished its assignment"}</div></div>
      <StatusBadge state={w.task.state} /></>;
    body = <dl className="team-facts">
      <Fact label="Assignment"><Mono>{w.taskId}</Mono>{w.task.attempts > 1 && <span className="muted"> · attempt {w.task.attempts}</span>}</Fact>
      <Fact label="Branch">{w.task.branch ? <Mono>{w.task.branch}</Mono> : <Unknown what="branch" />}</Fact>
      <Fact label="Model">{w.model.value === null ? <Unknown what="model" />
        : <><Mono>{w.model.value}</Mono> <span className="tc-tag">{w.model.source}</span></>}</Fact>
      <Fact label={w.running ? "Elapsed" : "Ended"}>{w.running ? (el ?? <Unknown what="start time" />)
        : w.endedIso ? <Timestamp iso={w.endedIso} /> : <Unknown what="end time" />}</Fact>
      <Fact label="Latest activity">{w.lastEvent ? <>{describeEvent(w.lastEvent).title} · <Timestamp iso={w.lastEvent.observed_at_utc} /></>
        : <span className="muted">none retained</span>}</Fact>
      <Fact label="Relations"><RelationCounts counts={w.relationCounts} /></Fact>
      <Fact label="Runs recorded">{w.runCount}</Fact>
    </dl>;
  }
  return (
    <section className={`card team-details tone-${tone}`} aria-label="Agent details">
      <header className="team-det-head">{head}</header>
      {body}
      {agent !== "advisor" && agent !== "supervisor" && (
        <div className="team-det-actions">
          <button type="button" className="btn primary" disabled={!run} onClick={() => run && onOpenRun(run.run_id)}>
            {run ? <>Open latest run <Mono>{run.run_id}</Mono> <ArrowUpRight size={13} aria-hidden /></> : "No run recorded"}
          </button>
        </div>
      )}
    </section>
  );
}

function Roster({ team, snapshot, principalWorking: pWorking, hovered, onHover, onOpenRun }: {
  team: ReturnType<typeof buildTeam>; snapshot: Snapshot; principalWorking: boolean; hovered: AgentKey | null;
  onHover: (k: AgentKey | null) => void; onOpenRun: (runId: string) => void;
}) {
  const runningCount = team.workers.filter((w) => w.running).length;
  const s = snapshot.supervisor;
  const queued = team.queued.slice(0, 6);
  return (
    <section className="card team-members" aria-label="Team members">
      <header className="card-head">
        <div><h2 className="card-title">Team members</h2>
          <div className="card-sub">{plural(team.workers.length, ["worker instance", "worker instances"])} · select a worker to open its latest run</div></div>
        <span className="count-chip tone-blue">{runningCount}</span>
      </header>
      <ul className="team-roster">
        <li className={`team-row tone-violet${hovered === "principal" ? " is-hot" : ""}`}>
          <span className="team-row-mark tc-hex-mini"><BrainCircuit size={14} aria-hidden /></span>
          <span className="team-row-main"><span className="team-row-name">Principal</span>
            <span className="team-row-sub">{pWorking ? "working" : "idle"}{team.principalLast ? ` · ${describeEvent(team.principalLast).title}` : ""}</span></span>
          <span className={`dot${pWorking ? "" : " dot-off"}`} aria-hidden />
        </li>
        <li className="team-row is-off">
          <span className="team-row-mark is-off"><Lightbulb size={14} aria-hidden /></span>
          <span className="team-row-main"><span className="team-row-name">Advisor</span>
            <span className="team-row-sub">off — not authorized (D14)</span></span>
          <span className="dot dot-off" aria-hidden />
        </li>
        <li className={`team-row tone-${s.running && !s.paused ? "cyan" : "amber"}`}>
          <span className="team-row-mark"><Radar size={14} aria-hidden /></span>
          <span className="team-row-main"><span className="team-row-name">Supervisor</span>
            <span className="team-row-sub">{supervisorLine(snapshot, runningCount)}</span></span>
          <span className={`dot${s.running ? "" : " dot-off"}`} aria-hidden />
        </li>
        {team.workers.map((w) => {
          const visual = stateVisual(w.task.state);
          const run = w.run;
          const key = workerNodeId(w.taskId);
          return (
            <li key={w.taskId} className={`team-row team-member tone-${visual.tone}${hovered === key ? " is-hot" : ""}`}>
              <button type="button" className="team-member-button"
                      aria-label={`${w.taskId}, ${visual.label}, ${run ? `latest run ${run.run_id}` : "no run recorded"}`}
                      aria-disabled={run ? undefined : true}
                      onMouseEnter={() => onHover(key)} onMouseLeave={() => onHover(null)}
                      onFocus={() => onHover(key)} onBlur={() => onHover(null)}
                      onClick={() => { if (run) onOpenRun(run.run_id); }}>
                <span className="team-row-mark is-round"><Bot size={14} aria-hidden />{w.running && <span className="team-row-live" aria-hidden />}</span>
                <span className="team-row-main">
                  <span className="team-row-head"><Mono>{w.taskId}</Mono><StatusBadge state={w.task.state} /></span>
                  <span className="team-row-sub">
                    <span>model{" "}{w.model.value === null ? <Unknown what="model" />
                      : <Mono>{`${w.model.value}${w.model.source === "configured" ? " (configured)" : ""}`}</Mono>}</span>
                    <span>attempts {w.task.attempts}</span>
                  </span>
                  <span className="team-row-sub">
                    <span className={run ? "" : "muted"}>{run ? <>latest run <Mono>{run.run_id}</Mono></> : "no run recorded"}</span>
                  </span>
                </span>
                {run && <ArrowUpRight size={14} className="team-row-go" aria-hidden />}
              </button>
            </li>
          );
        })}
      </ul>
      {team.queued.length > 0 && (
        <div className="team-queue">
          <div className="team-queue-label">Awaiting a worker</div>
          <ul className="team-queue-list">
            {queued.map((t) => <li key={t.id}><Mono>{t.id}</Mono><StatusBadge state={t.state} /></li>)}
            {team.queued.length > queued.length && <li className="muted small">+{team.queued.length - queued.length} more in Plan</li>}
          </ul>
        </div>
      )}
    </section>
  );
}

function AtRest({ idle, team, snapshot, now, selected, onSelect, onHover }: {
  idle: boolean; team: ReturnType<typeof buildTeam>; snapshot: Snapshot; now: number; selected: AgentKey;
  onSelect: (k: AgentKey) => void; onHover: (k: AgentKey | null) => void;
}) {
  const recent = team.workers.filter((w) => !w.running).slice(0, 8);
  const t = team.relationTotals;
  const stats: { label: string; value: number; sub: string; tone: string; icon: ReactNode }[] = [
    { label: "Worker runs completed", value: team.stats.workerRunsCompleted, sub: `of ${team.stats.workerRunsRecorded} recorded runs`, tone: "blue", icon: <Bot size={15} aria-hidden /> },
    { label: "Tasks integrated", value: team.stats.tasksIntegrated, sub: "merged into the base branch", tone: "emerald", icon: <GitMerge size={15} aria-hidden /> },
    { label: "Handbacks", value: t.handback, sub: "in the retained events", tone: "cyan", icon: <Undo2 size={15} aria-hidden /> },
    { label: "Corrections", value: t.correction, sub: "requested after review, retained events", tone: "amber", icon: <RotateCcw size={15} aria-hidden /> },
  ];
  return (
    <section className={`card team-rest${idle ? " is-idle" : ""}`} aria-label={idle ? "Team at rest" : "Recent contributions"}>
      <header className="card-head">
        <div><h2 className="card-title">{idle ? "Team at rest" : "Recent contributions"}</h2>
          <div className="card-sub">{idle
            ? snapshot.supervisor.running ? "Nobody is working right now. The supervisor wakes the team when there is work." : "The supervisor is offline."
            : "What the workers delivered most recently"}</div></div>
        {idle && <CheckCircle2 size={18} className="ok" aria-hidden />}
      </header>
      <div className="team-rest-stats">
        {stats.map((s) => (
          <div key={s.label} className={`team-stat tone-${s.tone}`}>
            <span className="team-stat-icon">{s.icon}</span>
            <span className="team-stat-value">{s.value}</span>
            <span className="team-stat-label">{s.label}</span>
            <span className="team-stat-sub">{s.sub}</span>
          </div>
        ))}
      </div>
      {snapshot.tasks.length === 0 ? (
        <Empty title="No tasks yet" detail="The principal, the supervisor and the unconsulted advisor are the whole team until the project has tasks." />
      ) : recent.length === 0 ? (
        <p className="team-rest-empty muted small">No worker has finished an assignment yet.</p>
      ) : (
        <ul className="team-contrib" aria-label="Recent worker contributions">
          {recent.map((w) => {
            const v = stateVisual(w.task.state);
            const key = workerNodeId(w.taskId);
            const when = relativeTime(w.endedIso ?? w.lastEvent?.observed_at_utc, now);
            return (
              <li key={w.taskId}>
                <button type="button" className={`team-contrib-card tone-${v.tone}${selected === key ? " is-selected" : ""}`}
                        aria-pressed={selected === key} aria-label={`Worker ${w.taskId}, ${v.label}, show details`}
                        onClick={() => onSelect(key)} onMouseEnter={() => onHover(key)} onMouseLeave={() => onHover(null)}>
                  <span className="team-contrib-avatar"><Bot size={16} aria-hidden /></span>
                  <span className="team-contrib-main">
                    <span className="team-contrib-head"><span className="mono team-contrib-id">{w.taskId}</span><StatusBadge state={w.task.state} compact /></span>
                    <span className="team-contrib-sub">{v.label} · {plural(w.runCount, ["run", "runs"])}{when ? ` · ${when}` : ""}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
