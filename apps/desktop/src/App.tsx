import { useEffect, useMemo, useRef, useState } from "react";
import type { Bridge, StreamStatus } from "./api/bridge";
import type { DccEvent, ProjectSummary, Snapshot } from "./api/types";

const MAX_EVENTS = 2000;

/** Shown for anything DCC does not know. Never replace with a guess. */
export const UNKNOWN = "unknown";

export function fmt(v: unknown): string {
  return v === null || v === undefined || v === "" ? UNKNOWN : String(v);
}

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
        <main>{selected ? <ProjectView key={selected} bridge={bridge} projectId={selected} /> : null}</main>
      </div>
    </div>
  );
}

export function ProjectView({ bridge, projectId }: { bridge: Bridge; projectId: string }) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [events, setEvents] = useState<DccEvent[]>([]);
  const [status, setStatus] = useState<StreamStatus>({ state: "connecting", lastSeq: 0 });
  const [error, setError] = useState<string | null>(null);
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

  if (error) return <p role="alert" className="error">{error}</p>;
  if (!snap) return <p>Loading {projectId}…</p>;
  return (
    <div className="project">
      <section aria-label="Status" className="status">
        <span>Supervisor: <b>{snap.supervisor.running ? `running (pid ${snap.supervisor.pid})` : "not running"}</b></span>
        <span> · runtime {fmt(snap.supervisor.runtime)}</span>
        <span> · last tick {fmt(snap.supervisor.last_tick)}</span>
        {snap.supervisor.paused && <span className="warn"> · dispatch paused</span>}
        <span> · principal lease {snap.lease ? `${snap.lease.holder} (${snap.lease.mode})` : "free"}</span>
        <span> · stream {status.state}</span>
        {snap.drift && snap.drift.length > 0 && <span className="warn"> · projection drift: {snap.drift.join(", ")}</span>}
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
      <section aria-label="Runs">
        <h2>Runs</h2>
        <table>
          <thead><tr><th>Run</th><th>Role</th><th>Provider / model</th><th>Session</th><th>Started</th><th>Ended</th><th>Exit</th></tr></thead>
          <tbody>
            {snap.runs.map((r) => (
              <tr key={r.run_id}>
                <td>{r.run_id}</td><td>{fmt(r.role)}</td><td>{fmt(r.provider)} / {fmt(r.model)}</td>
                <td>{fmt(r.session_id)}</td><td>{fmt(r.started_utc)}</td><td>{fmt(r.ended_utc)}</td><td>{fmt(r.exit_code)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section aria-label="Activity">
        <h2>Activity <small className="muted">(last {events.length} events; provider text not shown here)</small></h2>
        <ol className="events">
          {events.slice(-300).reverse().map((e) => (
            <li key={e.seq}>
              <code>#{e.seq}</code> {e.observed_at_utc} <b>{e.kind}</b> {e.task_id ?? ""} {e.actor_role}
              {e.model ? ` · ${e.model}` : ""} <span className="muted">{e.provenance}</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
