import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { Bridge, StreamStatus } from "./api/bridge";
import type { DccEvent, ProjectSummary, Snapshot } from "./api/types";
import { HealthBar } from "./components/HealthBar";
import { ActivityView } from "./views/ActivityView";
import { PlanView } from "./views/PlanView";
import { RunInspector } from "./views/RunInspector";

/** Live event buffer per project; the activity view renders only visible rows, so this can be large. */
const MAX_EVENTS = 10000;

/** Shown for anything DCC does not know. Never replace with a guess. */
export const UNKNOWN = "unknown";

export function fmt(v: unknown): string {
  return v === null || v === undefined || v === "" ? UNKNOWN : String(v);
}

export const VIEWS = ["Dashboard", "Plan", "Runs", "Activity"] as const;
export type ViewName = (typeof VIEWS)[number];

export function App({ bridge }: { bridge: Bridge }) {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () => bridge.projects()
      .then((p) => { if (alive) { setProjects(p); setError(null); } })
      .catch((e) => { if (alive) setError(String(e)); });
    load();
    const t = setInterval(load, 5000);
    return () => { alive = false; clearInterval(t); };
  }, [bridge]);

  useEffect(() => {
    if (!selected && projects && projects.length) setSelected(projects[0].id);
  }, [projects, selected]);

  // API reachability as observed by the project list poll: unknown until the first answer.
  const apiReachable = error ? false : projects === null ? null : true;

  return (
    <div className="app">
      <header className="top">
        <strong>Development Command Center</strong>
        <span className="muted"> read-only view of the actual runtime</span>
        {error && <span role="alert" className="error"> API: {error}</span>}
      </header>
      <div className="body">
        <nav className="projects" aria-label="Projects">
          {projects === null && !error && <p>Loading…</p>}
          {projects?.length === 0 && <p>No registered projects.</p>}
          <ul>
            {projects?.map((p) => (
              <li key={p.id}>
                <button aria-current={p.id === selected} onClick={() => setSelected(p.id)}>
                  {p.name ?? p.id}
                  <span className={p.supervisor.running ? "ok" : "muted"}>
                    {" "}supervisor {p.supervisor.running ? "running" : "not running"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <main>
          {selected ? (
            <ProjectView key={selected} bridge={bridge} projectId={selected} apiReachable={apiReachable} apiError={error} />
          ) : (
            <HealthBar apiReachable={apiReachable} apiError={error} stream={null} snapshot={null} lastEventObservedAt={null} />
          )}
        </main>
      </div>
    </div>
  );
}

/** Keyboard-accessible view switcher (WAI-ARIA tabs: arrows, Home, End; roving tabindex). */
export function ViewTabs({ current, onSelect }: { current: ViewName; onSelect: (v: ViewName) => void }) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const move = (to: ViewName) => { onSelect(to); refs.current[to]?.focus(); };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const i = VIEWS.indexOf(current);
    const n = VIEWS.length;
    if (e.key === "ArrowRight") move(VIEWS[(i + 1) % n]);
    else if (e.key === "ArrowLeft") move(VIEWS[(i - 1 + n) % n]);
    else if (e.key === "Home") move(VIEWS[0]);
    else if (e.key === "End") move(VIEWS[n - 1]);
    else return;
    e.preventDefault();
  };
  return (
    <div role="tablist" aria-label="Views" className="view-tabs" onKeyDown={onKeyDown}>
      {VIEWS.map((v) => (
        <button key={v} id={`tab-${v}`} role="tab" type="button" aria-selected={v === current}
                aria-controls={`panel-${v}`} tabIndex={v === current ? 0 : -1}
                ref={(el) => { refs.current[v] = el; }} onClick={() => onSelect(v)}>
          {v}
        </button>
      ))}
    </div>
  );
}

export function ProjectView({ bridge, projectId, apiReachable = null, apiError = null }:
  { bridge: Bridge; projectId: string; apiReachable?: boolean | null; apiError?: string | null }) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [events, setEvents] = useState<DccEvent[]>([]);
  const [status, setStatus] = useState<StreamStatus>({ state: "connecting", lastSeq: 0 });
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ViewName>("Dashboard");
  const [runId, setRunId] = useState<string | null>(null);
  const seen = useRef(new Set<number>());

  useEffect(() => {
    let alive = true;
    let unsub: (() => void) | null = null;
    const refresh = () => bridge.snapshot(projectId).then((s) => alive && setSnap(s)).catch((e) => alive && setError(String(e)));
    (async () => {
      try {
        const s = await bridge.snapshot(projectId);
        if (!alive) return;
        setSnap(s);
        const head = s.head_seq ?? 0;
        const page = await bridge.events(projectId, Math.max(0, head - 200), 200);
        if (!alive) return;
        page.events.forEach((e) => seen.current.add(e.seq));
        setEvents(page.events);
        unsub = bridge.subscribe(projectId, page.next_after, (e) => {
          if (seen.current.has(e.seq)) return;
          seen.current.add(e.seq);
          setEvents((prev) => [...prev, e].slice(-MAX_EVENTS));
          if (e.kind.startsWith("task.") || e.kind.startsWith("run.") || e.kind.startsWith("legacy.")) refresh();
        }, setStatus);
      } catch (e) {
        if (alive) setError(String(e));
      }
    })();
    const t = setInterval(refresh, 10000); // liveness/lease are not events; refresh them periodically
    return () => { alive = false; clearInterval(t); unsub?.(); };
  }, [bridge, projectId]);

  const byId = useMemo(() => Object.fromEntries((snap?.tasks ?? []).map((t) => [t.id, t])), [snap]);
  const lastEventAt = useMemo(() => {
    let best: DccEvent | null = null;
    for (const e of events) if (!best || e.seq > best.seq) best = e;
    return best ? best.observed_at_utc : null;
  }, [events]);
  const run = useMemo(() => snap?.runs.find((r) => r.run_id === runId) ?? null, [snap, runId]);

  const health = (
    <HealthBar apiReachable={apiReachable} apiError={apiError} stream={status} snapshot={snap}
               lastEventObservedAt={lastEventAt} />
  );

  if (error) return <>{health}<p role="alert" className="error">{error}</p></>;
  if (!snap) return <>{health}<p>Loading {projectId}…</p></>;
  return (
    <div className="project">
      {health}
      <ViewTabs current={view} onSelect={setView} />
      <div role="tabpanel" id={`panel-${view}`} aria-labelledby={`tab-${view}`} className="view-panel">
        {view === "Dashboard" && (
          <>
            <section aria-label="Status" className="status">
              <span>Supervisor: <b>{snap.supervisor.running ? `running (pid ${snap.supervisor.pid})` : "not running"}</b></span>
              <span> · runtime {fmt(snap.supervisor.runtime)}</span>
              <span> · last tick {fmt(snap.supervisor.last_tick)}</span>
              {snap.supervisor.paused && <span className="warn"> · dispatch paused</span>}
              <span> · principal lease {snap.lease ? `${snap.lease.holder} (${snap.lease.mode})` : "free"}</span>
            </section>
            <section aria-label="Tasks">
              <h2>Tasks <small className="muted">({snap.tasks_source})</small></h2>
              <table>
                <thead><tr><th>Task</th><th>State</th><th>Attempts</th><th>Branch</th><th>Depends on</th><th>Model</th></tr></thead>
                <tbody>
                  {snap.tasks.map((t) => (
                    <tr key={t.id}>
                      <td>{t.id}</td><td>{t.state}</td><td>{t.attempts}</td><td>{fmt(t.branch)}</td>
                      <td>{t.depends_on.length ? t.depends_on.map((d) => `${d} (${byId[d]?.state ?? "missing"})`).join(", ") : "—"}</td>
                      <td>{t.model ?? (snap.configured?.worker_model ? `${snap.configured.worker_model} (configured default)` : UNKNOWN)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
            <section aria-label="Recent activity">
              <h2>Recent activity <small className="muted">(last {Math.min(events.length, 300)} of {events.length} events; provider text not shown here)</small></h2>
              <ol className="events">
                {events.slice(-300).reverse().map((e) => (
                  <li key={e.seq}>
                    <code>#{e.seq}</code> {e.observed_at_utc} <b>{e.kind}</b> {e.task_id ?? ""} {e.actor_role}
                    {e.model ? ` · ${e.model}` : ""} <span className="muted">{e.provenance}</span>
                  </li>
                ))}
              </ol>
            </section>
          </>
        )}
        {view === "Plan" && <PlanView snapshot={snap} events={events} />}
        {view === "Runs" && (
          <>
            <section aria-label="Runs">
              <h2>Runs</h2>
              {snap.runs.length === 0 ? <p>No runs recorded.</p> : (
                <table>
                  <thead><tr><th>Run</th><th>Role</th><th>Provider / model</th><th>Started</th><th>Ended</th><th>Exit</th></tr></thead>
                  <tbody>
                    {snap.runs.map((r) => (
                      <tr key={r.run_id}>
                        <td>
                          <button type="button" aria-pressed={r.run_id === runId} onClick={() => setRunId(r.run_id)}>
                            {r.run_id}
                          </button>
                        </td>
                        <td>{fmt(r.role)}</td><td>{fmt(r.provider)} / {fmt(r.model)}</td>
                        <td>{fmt(r.started_utc)}</td><td>{fmt(r.ended_utc)}</td><td>{fmt(r.exit_code)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
            {run ? <RunInspector key={run.run_id} bridge={bridge} projectId={projectId} run={run} />
                 : snap.runs.length > 0 && <p className="muted">Select a run to inspect it.</p>}
          </>
        )}
        {view === "Activity" && <ActivityView events={events} />}
      </div>
    </div>
  );
}
