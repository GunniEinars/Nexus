import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Bot, ChartColumn, FolderKanban, LayoutDashboard, MessagesSquare, Moon, Network, Settings, Sun,
  Users } from "lucide-react";
import type { Bridge } from "./api/bridge";
import type { ProjectSummary } from "./api/types";
import { HealthBar } from "./components/HealthBar";
import { CommandLog, OwnerControls, useCommands } from "./components/OwnerControls";
import { Empty, Kbd, Mono, StatusBadge, Timestamp } from "./design/primitives";
import { usePreferences, type Shortcut } from "./shell/preferences";
import { useProject } from "./shell/useProject";
import { ActivityView } from "./views/ActivityView";
import { MissionControl } from "./views/MissionControl";
import { PlanView } from "./views/PlanView";
import { PrincipalWorkspace } from "./views/PrincipalWorkspace";
import { QualityView } from "./views/QualityView";
import { RunInspector } from "./views/RunInspector";
import { SettingsView } from "./views/SettingsView";
import { TeamView } from "./views/TeamView";
import "./shell/layout.css";

/** Shown for anything DCC does not know. Never replace with a guess. */
export const UNKNOWN = "unknown";
export function fmt(v: unknown): string {
  return v === null || v === undefined || v === "" ? UNKNOWN : String(v);
}

export const SECTIONS = [
  { id: "mission", label: "Mission Control", icon: LayoutDashboard },
  { id: "principal", label: "Principal", icon: MessagesSquare },
  { id: "plan", label: "Plan", icon: Network },
  { id: "runs", label: "Agents & runs", icon: Bot },
  { id: "activity", label: "Activity", icon: Activity },
  { id: "projects", label: "Projects", icon: FolderKanban },
  { id: "team", label: "Team", icon: Users },
  { id: "quality", label: "Quality", icon: ChartColumn },
  { id: "settings", label: "Settings", icon: Settings },
] as const;
export type SectionId = (typeof SECTIONS)[number]["id"];

/** The App owns the shortcut list; the Settings view only renders it. Keep in sync with onKey below. */
export const SHORTCUTS: Shortcut[] = [
  ...SECTIONS.map((s, i) => ({ keys: ["Alt", String(i + 1)], action: `Open ${s.label}` })),
  { keys: ["Ctrl", "Shift", "L"], action: "Toggle light/dark theme" },
  { keys: ["Ctrl", "Enter"], action: "Send the message to the principal" },
];

export function App({ bridge }: { bridge: Bridge }) {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [section, setSection] = useState<SectionId>("mission");
  const { theme, setTheme, motion, setMotion } = usePreferences();
  const [runId, setRunId] = useState<string | null>(null);
  const [apiStarting, setApiStarting] = useState(false);

  const project = useProject(bridge, selected);
  const { tracked, submit } = useCommands(bridge, selected, !!project.snap?.supervisor.running);

  useEffect(() => {
    let alive = true;
    const load = () => bridge.projects()
      .then((p) => { if (alive) { setProjects(p); setApiError(null); } })
      .catch((e) => { if (alive) setApiError(String(e)); });
    load();
    const t = setInterval(load, 5000);
    return () => { alive = false; clearInterval(t); };
  }, [bridge]);

  useEffect(() => {
    if (!selected && projects && projects.length) {
      const running = projects.find((p) => p.supervisor.running);
      setSelected((running ?? projects[0]).id);
    }
  }, [projects, selected]);

  const onKey = useCallback((e: KeyboardEvent) => {
    if (e.altKey && /^[1-9]$/.test(e.key) && Number(e.key) <= SECTIONS.length) {
      setSection(SECTIONS[Number(e.key) - 1].id); e.preventDefault();
    }
    if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "l") { setTheme(theme === "dark" ? "light" : "dark"); e.preventDefault(); }
  }, [theme, setTheme]);
  useEffect(() => { window.addEventListener("keydown", onKey); return () => window.removeEventListener("keydown", onKey); }, [onKey]);

  const apiReachable = apiError ? false : projects === null ? null : true;
  const snap = project.snap;
  const lastEvent = project.events.length ? project.events[project.events.length - 1].observed_at_utc : null;
  const newestSeq = useMemo(
    () => project.events.reduce<number | null>((max, e) => (max === null || e.seq > max ? e.seq : max), null),
    [project.events],
  );
  const selectedProject = projects?.find((p) => p.id === selected) ?? null;
  const current = SECTIONS.find((s) => s.id === section)!;

  async function startApi() {
    setApiStarting(true);
    try { await bridge.control("api_start"); } catch (e) { setApiError(String(e)); }
    setTimeout(() => setApiStarting(false), 4000);
  }

  return (
    <div className="shell">
      <nav className="rail" aria-label="Sections">
        <div className="brand" title="Development Command Center">DCC</div>
        {SECTIONS.map((s, i) => {
          const Icon = s.icon;
          return (
            <button key={s.id} className="rail-btn" aria-current={section === s.id ? "page" : undefined}
                    title={`${s.label} (Alt+${i + 1})`} aria-label={s.label} onClick={() => setSection(s.id)}>
              <Icon size={18} aria-hidden />
            </button>
          );
        })}
        <div className="rail-spacer" />
        <button className="rail-btn" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                aria-label="Toggle theme (Ctrl+Shift+L)" title="Toggle theme (Ctrl+Shift+L)">
          {theme === "dark" ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
        </button>
      </nav>

      <div className="main-col">
        <header className="topbar">
          <div className="topbar-left">
            <h1 className="section-title">{current.label}</h1>
            {projects && projects.length > 0 && (
              <select className="project-select" aria-label="Project" value={selected ?? ""}
                      title={selectedProject ? selectedProject.name ?? selectedProject.id : undefined}
                      onChange={(e) => { setSelected(e.target.value); setRunId(null); }}>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.name ?? p.id}{p.supervisor.running ? " ●" : ""}</option>)}
              </select>
            )}
          </div>
          {selected && <OwnerControls bridge={bridge} projectId={selected} snapshot={snap} submit={submit} />}
        </header>
        <HealthBar apiReachable={apiReachable} apiError={apiError} stream={selected ? project.status : null}
                   snapshot={snap} lastEventObservedAt={lastEvent} newestSeq={newestSeq} />
        <CommandLog tracked={tracked} />

        <main className="content" id="content">
          {apiReachable === false && (
            <Empty title="The DCC local API is not reachable"
                   detail={<>The desktop reads runtime state only through it. <button className="btn" onClick={startApi} disabled={apiStarting}>
                     {apiStarting ? "Starting…" : "Start local API"}</button></>} />
          )}
          {apiReachable !== false && !selected && projects?.length === 0 && (
            <Empty title="No registered projects" detail={<>Register one with <Mono>dcc project init</Mono>.</>} />
          )}
          {selected && !snap && !project.error && apiReachable !== false && <div className="loading">Loading {selected}…</div>}
          {project.error && <p role="alert" className="error">{project.error}</p>}
          {selected && snap && (
            <>
              {section === "mission" && <MissionControl snapshot={snap} events={project.events} liveSeqs={project.liveSeqs}
                                                        onOpen={(v) => setSection(v)} />}
              {section === "principal" && <PrincipalWorkspace bridge={bridge} projectId={selected} snapshot={snap}
                                                              liveTick={project.status.lastSeq} submit={submit} />}
              {section === "plan" && <div className="pad"><PlanView snapshot={snap} events={project.events} /></div>}
              {section === "runs" && (
                <div className="runs-split">
                  <ul className="run-list" aria-label="Runs">
                    {[...snap.runs].reverse().map((r) => (
                      <li key={r.run_id}>
                        <button aria-current={runId === r.run_id} onClick={() => setRunId(r.run_id)}>
                          <span className="run-id"><Mono>{r.run_id}</Mono></span>
                          <span className="muted">{r.role ?? UNKNOWN} · {r.model ?? UNKNOWN}</span>
                          <Timestamp iso={r.started_utc} />
                        </button>
                      </li>
                    ))}
                    {!snap.runs.length && <li><Empty title="No runs recorded" /></li>}
                  </ul>
                  <div className="run-detail">
                    {runId ? (() => { const run = snap.runs.find((r) => r.run_id === runId);
                      return run ? <RunInspector key={run.run_id} bridge={bridge} projectId={selected} run={run} /> : null; })()
                      : <Empty title="Select a run" detail="Every worker run and principal activation, with observed model and session." />}
                  </div>
                </div>
              )}
              {section === "activity" && <div className="pad"><ActivityView events={project.events} /></div>}
              {section === "team" && <TeamView snapshot={snap} events={project.events} liveSeqs={project.liveSeqs}
                                               onOpenRun={(id) => { setRunId(id); setSection("runs"); }} />}
              {section === "quality" && <div className="pad"><QualityView events={project.events} snapshot={snap} /></div>}
            </>
          )}
          {section === "settings" && (
            <SettingsView theme={theme} onTheme={setTheme} motion={motion} onMotion={setMotion}
                          snapshot={selected ? snap : null} shortcuts={SHORTCUTS} />
          )}
          {section === "projects" && projects && (
            <div className="pad">
              <table>
                <thead><tr><th>Project</th><th>Repository</th><th>Supervisor</th><th>Runtime</th><th>Events</th><th /></tr></thead>
                <tbody>
                  {projects.map((p) => (
                    <tr key={p.id}>
                      <td><b>{p.name ?? p.id}</b> <span className="muted"><Mono>{p.id}</Mono></span></td>
                      <td className="muted">{p.repo ?? UNKNOWN}</td>
                      <td><StatusBadge state={p.supervisor.running ? "RUNNING" : "HOLD"} /> {p.supervisor.running ? `pid ${p.supervisor.pid}` : "not running"}</td>
                      <td><Mono>{p.supervisor.runtime ?? UNKNOWN}</Mono></td>
                      <td>{p.head_seq ?? UNKNOWN}</td>
                      <td>{p.supervisor.running
                        ? <button className="btn" onClick={() => setSelected(p.id)}>Open</button>
                        : <button className="btn" onClick={() => bridge.control("supervisor_start", p.id)}>Start supervisor</button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="muted">Shortcuts: <Kbd>Alt</Kbd>+<Kbd>1</Kbd>…<Kbd>{SECTIONS.length}</Kbd> sections · <Kbd>Ctrl</Kbd>+<Kbd>Shift</Kbd>+<Kbd>L</Kbd> theme · <Kbd>Ctrl</Kbd>+<Kbd>Enter</Kbd> send</p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
