import { GettingStarted } from "./guide/GettingStarted";
import { reportHeartbeat } from "./shell/heartbeat";
import { AutonomyBanner, useAutonomy } from "./shell/AutonomyBanner";
import { GateBanner } from "./shell/GateBanner";
import { CreditBanner } from "./shell/CreditBanner";
import { AlertBanner } from "./shell/AlertBanner";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, BookOpen, Bot, ChartColumn, CirclePlay, FolderKanban, Gauge, LayoutDashboard, MessagesSquare, Moon, Network, OctagonX,
  Pause, PanelLeft, Plug, Play, Power, RotateCcw, ScanEye, Settings, Square, SquareTerminal, Sunrise, Users, UsersRound, Waves } from "lucide-react";
import type { Bridge } from "./api/bridge";
import type { ProjectSummary } from "./api/types";
import { HealthBar } from "./components/HealthBar";
import { CommandLog, CommandToasts, OwnerControls, useCommands } from "./components/OwnerControls";
import { GoalNotifications } from "./goals/GoalNotifications";
import { Empty, Mono, StatusBadge, Timestamp } from "./design/primitives";
import { stateVisual } from "./design/states";
import { PRODUCT } from "./brand/brand";
import { BrandMark } from "./shell/BrandMark";
import { AboutDialog, Splash } from "./shell/Startup";
import { CommandPalette, type PaletteItem } from "./shell/CommandPalette";
import { Drawer, DrawerSection, StatusPill } from "./shell/Operations";
import { loadApiAutostart, saveApiAutostart, usePreferences, type Shortcut } from "./shell/preferences";
import { loadCollapsed, saveCollapsed, Sidebar } from "./shell/Sidebar";
import { operationalStatus, principalWorking } from "./shell/status";
import { useProject } from "./shell/useProject";
import { ActivityView } from "./views/ActivityView";
import { ConnectionsView } from "./views/ConnectionsView";
import { sectionShortcutKeys, sectionShortcutLabel } from "./shell/shortcuts";
import { MissionControl } from "./views/MissionControl";
import { PlanView } from "./views/PlanView";
import { PrincipalWorkspace } from "./views/PrincipalWorkspace";
import { ProjectsView } from "./views/ProjectsView";
import { GitCard } from "./projects/gitcard/GitCard";
import { MergePanel } from "./merge/MergePanel";
import { SetupWizard } from "./setup/SetupWizard";
import { TodayStrip } from "./shell/today/TodayStrip";
import { DiscoveryNotice } from "./shell/discovery/useAutoDiscovery";
import { MissionReadiness } from "./principal/readiness/MissionReadiness";
import { LandedCard } from "./projects/landed/LandedCard";
import { ReviewPanel } from "./review2/ReviewPanel";
import { OwnerActionsPanel } from "./audit/OwnerActionsPanel";
import { MorningView } from "./views/morning/MorningView";
import { AutopilotScreen, type AutopilotPlan } from "./autopilot/AutopilotScreen";
import { LastRunCard } from "./autopilot/LastRunCard";
import { PrincipalSessionCard } from "./principal/PrincipalSessionCard";
import { ConsoleControls } from "./principal/ConsoleControls";
import { WorkProfileSwitch } from "./shell/status/WorkProfileSwitch";
import { ReportProblem } from "./shell/ReportProblem";
import { HonestStatusBar } from "./shell/status/HonestStatusBar";
import type { HonestStatus, ResumeTarget } from "./api/bridge";
import { LivenessPanel } from "./liveness/LivenessPanel";
import { AccountsPanel } from "./accounts/AccountsPanel";
import { DeepSeekBalance } from "./connections/balance/DeepSeekBalance";
import { QualityView } from "./views/QualityView";
import { RunsView } from "./views/RunsView";  // R14B/D111: RunInspector plus the task's checkpoints
import { SettingsView } from "./views/SettingsView";
import { TeamBuilder } from "./views/TeamBuilder";
import { TeamView } from "./views/TeamView";
import { VisualView } from "./views/VisualView";
import { UsageView } from "./usage/UsageView";
import { TauriTerminalBridge } from "./terminal/bridge";
import { TerminalView } from "./terminal/TerminalView";
import "./shell/layout.css";
import "./shell/signal2.css";

/** Shown for anything DCC does not know. Never replace with a guess. */
export const UNKNOWN = "unknown";
export function fmt(v: unknown): string {
  return v === null || v === undefined || v === "" ? UNKNOWN : String(v);
}

export const SECTIONS = [
  { id: "mission", label: "Mission Control", icon: LayoutDashboard, group: "Operate", subtitle: "The state of the operation at a glance" },
  { id: "principal", label: "Principal", icon: MessagesSquare, group: "Operate", subtitle: "Direct the principal engineer" },
  { id: "team", label: "Team", icon: Users, group: "Operate", subtitle: "Who is working on what, live" },
  { id: "activity", label: "Activity", icon: Activity, group: "Operate", subtitle: "Everything that happened, in plain language" },
  { id: "plan", label: "Plan", icon: Network, group: "Engineer", subtitle: "Tasks, dependencies and the critical path" },
  { id: "runs", label: "Runs & review", icon: Bot, group: "Engineer", subtitle: "Every worker run and principal activation, with evidence" },
  { id: "visual", label: "Visual feedback", icon: ScanEye, group: "Engineer", subtitle: "Capture the running build, annotate, send to the principal" },
  { id: "quality", label: "Quality", icon: ChartColumn, group: "Engineer", subtitle: "Tests, reviews and integration evidence" },
  { id: "projects", label: "Projects", icon: FolderKanban, group: "Workspace", subtitle: "Registered projects and onboarding" },
  { id: "connections", label: "Connections", icon: Plug, group: "Workspace", subtitle: "Harnesses, local runtimes and this computer" },
  { id: "teambuilder", label: "Team Builder", icon: UsersRound, group: "Workspace", subtitle: "Models, effort and capacity per role" },
  { id: "settings", label: "Settings", icon: Settings, group: "Workspace", subtitle: "Appearance, models, policies and shortcuts" },
  // Appended so Alt+1…9 keep pointing at the same existing sections; the sidebar groups it with Engineer.
  { id: "terminal", label: "Terminal", icon: SquareTerminal, group: "Engineer", subtitle: "Owner shell or a Low clone of one task" },
  // Appended for the same reason; the sidebar groups it with Operate.
  { id: "usage", label: "Usage", icon: Gauge, group: "Operate", subtitle: "Tokens and reported cost, per run, task and provider" },
  // Appended likewise (owner request GETTING STARTED); the sidebar groups it with Workspace.
  { id: "guide", label: "Getting started", icon: BookOpen, group: "Workspace", subtitle: "First steps, good goals, overnight runs and the morning check" },
  { id: "morning", label: "Handback", icon: Sunrise, group: "Operate", subtitle: "What waits for you and what happened overnight" },
  // D187: appended so the Alt+number shortcuts keep their sections; the sidebar groups it with Operate.
  { id: "autopilot", label: "Autopilot", icon: Play, group: "Operate", subtitle: "Start unattended work with a limit, after a check" },
] as const;
export type SectionId = (typeof SECTIONS)[number]["id"];

/** The App owns the shortcut list; the Settings view only renders it. Keep in sync with onKey below. */
export const SHORTCUTS: Shortcut[] = [
  { keys: ["Ctrl", "K"], action: "Open the command palette" },
  ...SECTIONS.flatMap((s, i) => { const keys = sectionShortcutKeys(s.id, i); return keys ? [{ keys, action: `Open ${s.label}` }] : []; }),
  { keys: ["Ctrl", "Shift", "L"], action: "Toggle light/dark theme" },
  { keys: ["Ctrl", "B"], action: "Collapse or expand the sidebar" },
  { keys: ["Ctrl", "."], action: "Open operations and diagnostics" },
  { keys: ["Ctrl", "Enter"], action: "Send the message to the principal" },
];

export function App({ bridge }: { bridge: Bridge }) {
  const [autonomy, refreshAutonomy] = useAutonomy(bridge);  // D139
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [section, setSection] = useState<SectionId>("mission");
  const { theme, setTheme, motion, setMotion } = usePreferences();
  const [runId, setRunId] = useState<string | null>(null);
  const [apiStarting, setApiStarting] = useState(false);
  const [apiRestarting, setApiRestarting] = useState(false);
  const [autoStarting, setAutoStarting] = useState(false);
  const [autostart, setAutostart] = useState<boolean>(loadApiAutostart);
  const autoStartTried = useRef(false);
  const [collapsed, setCollapsedState] = useState(loadCollapsed);
  const [opsOpen, setOpsOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  useEffect(() => { document.title = PRODUCT.windowTitle; }, []);

  const project = useProject(bridge, selected);
  // D175: one honest status for Mission Control (never "ready" while work waits); refreshed every 15 s.
  const [honest, setHonest] = useState<HonestStatus | null>(null);
  useEffect(() => {
    if (!selected) { setHonest(null); return; }
    let alive = true;
    const load = () => bridge.honestStatus(selected).then((h) => { if (alive) setHonest(h); }).catch(() => undefined);
    load();
    const t = setInterval(load, 15000);
    return () => { alive = false; clearInterval(t); };
  }, [bridge, selected]);
  // D178: Resume acts on the cause the status names, never a fixed action.
  const resumePrincipal = useCallback((target: ResumeTarget) => {
    if (!selected) return;
    const reason = "owner Resume from the app";
    if (target === "autonomy") void bridge.control("autonomy_resume").catch(() => undefined);
    else if (target === "project") void bridge.command(selected, "resume", {});
    else if (target === "principal_paused") void bridge.command(selected, "set_activation_allowance", { paused: false, reason });
    else void bridge.command(selected, "resume_principal", { reason });
  }, [bridge, selected]);
  // D184: only information alerts offer Dismiss; the server refuses any other severity.
  const dismissAlert = useCallback((id: string) => {
    const pid = selected ?? projects?.[0]?.id;
    if (pid) void bridge.command(pid, "dismiss_alert", { id }).catch(() => undefined);
  }, [bridge, selected, projects]);
  // The terminal is its own Tauri IPC surface (D90); it is not part of the read-only `Bridge`.
  const terminalBridge = useMemo(() => new TauriTerminalBridge(), []);
  const { tracked, submit } = useCommands(bridge, selected, !!project.snap?.supervisor.running);
  // D188: Autopilot's Start is the owner command autopilot_start (one mission + a run limit the supervisor records
  // and, for a timed run, enforces); "I'm back" ends the run.
  const startAutopilot = useCallback(async (plan: AutopilotPlan) => {
    // D191: a budget run carries its DeepSeek budget (whole cents) and/or principal wake-ups (AP4's fields).
    const b = plan as AutopilotPlan & { budgetUsd?: number; maxActivations?: number };
    await submit("autopilot_start", { mission: plan.mission, run_until: plan.runUntil,
      ...(plan.runUntil === "hours" && plan.hours ? { hours: plan.hours } : {}),
      ...(plan.runUntil === "budget" && b.budgetUsd ? { budget_cents: Math.round(b.budgetUsd * 100) } : {}),
      ...(plan.runUntil === "budget" && b.maxActivations ? { max_activations: b.maxActivations } : {}) });
  }, [submit]);
  const [endConfirm, setEndConfirm] = useState(false);
  const endAutopilot = useCallback(() => {
    setEndConfirm(false);
    void submit("autopilot_end", { reason: "you are back" });
  }, [submit]);
  const setCollapsed = useCallback((v: boolean) => { setCollapsedState(v); saveCollapsed(v); }, []);
  const toggleTheme = useCallback(() => setTheme(theme === "dark" ? "light" : "dark"), [theme, setTheme]);

  useEffect(() => {
    let alive = true;
    const load = () => bridge.projects()
      .then((p) => { if (alive) { setProjects(p); setApiError(null); void reportHeartbeat(p.length); } })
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
    if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "l") { toggleTheme(); e.preventDefault(); }
    if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === "k") { setPaletteOpen((v) => !v); e.preventDefault(); }
    if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === "b") { setCollapsed(!collapsed); e.preventDefault(); }
    if (e.ctrlKey && e.key === ".") { setOpsOpen((v) => !v); e.preventDefault(); }
    if (e.ctrlKey && !e.shiftKey && !e.altKey && e.key === ",") { setSection("settings"); e.preventDefault(); }
  }, [toggleTheme, collapsed, setCollapsed]);
  useEffect(() => { window.addEventListener("keydown", onKey); return () => window.removeEventListener("keydown", onKey); }, [onKey]);

  const apiReachable = apiError ? false : projects === null ? null : true;
  const snap = project.snap;
  const status = operationalStatus(apiReachable, selected ? snap : null);
  const lastEvent = project.events.length ? project.events[project.events.length - 1].observed_at_utc : null;
  const newestSeq = useMemo(
    () => project.events.reduce<number | null>((max, e) => (max === null || e.seq > max ? e.seq : max), null),
    [project.events],
  );
  const selectedProject = projects?.find((p) => p.id === selected) ?? null;
  const current = SECTIONS.find((s) => s.id === section)!;
  const running = snap ? snap.tasks.filter((t) => t.state === "RUNNING").length : 0;
  const attention = snap ? snap.tasks.filter((t) => ["failed", "blocked"].includes(stateVisual(t.state).ui)).length
    + (snap.auth_hold ? 1 : 0) + (snap.drift?.length ? 1 : 0) : 0;

  async function startApi(auto = false) {
    setApiStarting(true);
    if (auto) setAutoStarting(true);
    try { await bridge.control("api_start"); } catch (e) { setApiError(String(e)); }
    setTimeout(() => { setApiStarting(false); if (auto) setAutoStarting(false); }, 4000);
  }
  async function restartApi() {
    setApiRestarting(true);
    try { await bridge.control("api_restart"); } catch (e) { setApiError(String(e)); }
    setTimeout(() => setApiRestarting(false), 4000);
  }
  const toggleAutostart = () => setAutostart((on) => { saveApiAutostart(!on); return !on; });

  // SECDEC §7: one automatic start per app launch, only when the API is first seen unreachable. The ref latches on
  // the first known answer, so a failed start, a later outage or a re-render can never trigger a retry; after this
  // the manual "Start local API" control is the only path.
  useEffect(() => {
    if (autoStartTried.current || apiReachable === null) return;
    autoStartTried.current = true;
    if (apiReachable === false && autostart) void startApi(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiReachable, autostart]);

  const openProject = (id: string) => { setSelected(id); setRunId(null); };

  const paletteItems = useMemo<PaletteItem[]>(() => {
    const items: PaletteItem[] = SECTIONS.map((s, i) => {
      const Icon = s.icon;
      return { id: `go-${s.id}`, group: "Go to", label: s.label, hint: sectionShortcutLabel(s.id, i) ?? undefined, icon: <Icon size={15} aria-hidden />,
               keywords: s.subtitle, run: () => setSection(s.id) };
    });
    for (const p of projects ?? []) {
      if (p.id === selected) continue;
      items.push({ id: `proj-${p.id}`, group: "Switch project", label: p.name ?? p.id, hint: p.supervisor.running ? "supervised" : "offline",
                   icon: <FolderKanban size={15} aria-hidden />, keywords: p.id, run: () => openProject(p.id) });
    }
    if (selected && snap) {
      const sup = snap.supervisor;
      if (!sup.running) items.push({ id: "c-start", group: "Operate", label: "Start supervisor", icon: <Power size={15} aria-hidden />,
        run: () => { void bridge.control("supervisor_start", selected).catch(() => undefined); } });
      if (sup.paused) items.push({ id: "c-resume", group: "Operate", label: "Resume dispatch", icon: <Play size={15} aria-hidden />, run: () => void submit("resume") });
      else items.push({ id: "c-pause", group: "Operate", label: "Pause dispatch", hint: "running work continues", icon: <Pause size={15} aria-hidden />, run: () => void submit("pause") });
      items.push({ id: "c-drain", group: "Operate", label: "Drain", hint: "let running work finish", icon: <Waves size={15} aria-hidden />, run: () => void submit("drain") });
      items.push({ id: "c-stop", group: "Operate", label: "Stop supervisor", confirm: "Stop the supervisor after this tick?", icon: <Square size={14} aria-hidden />, run: () => void submit("stop") });
      if (!autonomy?.paused) items.push({ id: "c-pause-all", group: "Operate", label: "Pause all autonomy",
        hint: "every project and principal", confirm: "Pause all autonomy? No principal wake-ups, no new dispatch and no goal continuation in any project until you resume.",
        icon: <Pause size={15} aria-hidden />, run: () => void bridge.control("autonomy_pause").then(() => refreshAutonomy()) });
      items.push({ id: "c-emergency", group: "Operate", label: "Emergency stop", confirm: "Cancel all running work and stop?", icon: <OctagonX size={15} aria-hidden />, run: () => void submit("emergency_stop") });
      if (principalWorking(snap)) items.push({ id: "c-cancel-principal", group: "Operate", label: "Stop the principal's activation", confirm: "Interrupt the principal now?",
        icon: <OctagonX size={15} aria-hidden />, run: () => void submit("cancel_principal", { reason: "owner stop from command palette" }) });
      items.push({ id: "c-new-session", group: "Principal", label: "Start a new principal session", confirm: "Next activation starts a fresh session — confirm?",
        hint: "context resets", icon: <RotateCcw size={15} aria-hidden />, run: () => void submit("new_principal_session", { reason: "owner request" }) });
      for (const t of snap.tasks) {
        if (t.state === "RUNNING") items.push({ id: `cancel-${t.id}`, group: "Operate", label: `Cancel task ${t.id}`, confirm: `Cancel ${t.id}? Its worker is terminated by NEXUS.`,
          icon: <OctagonX size={15} aria-hidden />, keywords: t.branch ?? "", run: () => void submit("cancel_task", { task: t.id, reason: "owner cancel from command palette" }) });
        items.push({ id: `task-${t.id}`, group: "Tasks", label: `${t.id}`, hint: stateVisual(t.state).label, keywords: `${t.branch ?? ""} task`,
          icon: <Network size={15} aria-hidden />, run: () => setSection("plan") });
      }
      for (const r of [...snap.runs].reverse().slice(0, 40)) {
        items.push({ id: `run-${r.run_id}`, group: "Runs", label: r.run_id, hint: `${r.role ?? "run"}${r.model ? ` · ${r.model}` : ""}`, keywords: "run inspect",
          icon: <CirclePlay size={15} aria-hidden />, run: () => { setRunId(r.run_id); setSection("runs"); } });
      }
    }
    items.push({ id: "about", group: "View", label: `About ${PRODUCT.name}`, icon: <Settings size={15} aria-hidden />, run: () => setAboutOpen(true) });
    items.push({ id: "ops", group: "View", label: "Operations and diagnostics", hint: "Ctrl+.", icon: <Activity size={15} aria-hidden />, run: () => setOpsOpen(true) });
    items.push({ id: "theme", group: "View", label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme", hint: "Ctrl+Shift+L", icon: <Moon size={15} aria-hidden />, run: toggleTheme });
    items.push({ id: "sidebar", group: "View", label: collapsed ? "Expand sidebar" : "Collapse sidebar", hint: "Ctrl+B", icon: <PanelLeft size={15} aria-hidden />, run: () => setCollapsed(!collapsed) });
    items.push({ id: "api-autostart", group: "View", label: autostart ? "Turn off automatic API start" : "Turn on automatic API start",
                 icon: <Power size={15} aria-hidden />, run: toggleAutostart });
    // Reachable: restarting fixes a stale runtime. Unreachable: the existing one-shot start is the only path.
    if (apiReachable === true) items.push({ id: "api-restart", group: "Operate", label: "Restart local API", icon: <RotateCcw size={15} aria-hidden />, run: () => void restartApi() });
    if (apiReachable === false) items.push({ id: "api", group: "Operate", label: "Start local API", icon: <Power size={15} aria-hidden />, run: () => void startApi() });
    return items;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projects, selected, snap, theme, collapsed, apiReachable, autostart, submit, bridge, toggleTheme, setCollapsed, autonomy, refreshAutonomy]);

  return (
    <div className={`shell2 ${collapsed ? "sb-collapsed" : ""}`}>
      <Sidebar sections={SECTIONS} current={section} onSelect={(id) => setSection(id as SectionId)} projects={projects}
               selected={selected} onProject={openProject} onManageProjects={() => setSection("projects")}
               collapsed={collapsed} onCollapse={setCollapsed} theme={theme} onTheme={toggleTheme} onPalette={() => setPaletteOpen(true)} onAbout={() => setAboutOpen(true)}
               badges={{ team: running ? { n: running, tone: "blue" } : undefined, mission: attention ? { n: attention, tone: "rose" } : undefined }} />

      <div className="main-col">
        <header className={`page-header ${section === "mission" ? "is-flush" : ""}`}>
          <div className="page-title-block">
            <h1 className="page-title">{current.label}</h1>
            <div className="page-subtitle">{section === "mission" && selectedProject
              ? <>{selectedProject.name ?? selectedProject.id} · {status.detail}</> : current.subtitle}</div>
          </div>
          <div className="page-actions">
            {selected && snap && <TodayStrip bridge={bridge} projectId={selected} snapshot={snap}
                                             onOpen={(s) => setSection(s as typeof section)} />}
            <button className="search-btn" onClick={() => setPaletteOpen(true)} aria-label="Search and commands">
              <span>Search or run a command…</span><kbd className="kbd">Ctrl K</kbd>
            </button>
            <StatusPill status={status} onClick={() => setOpsOpen(true)} />
            {selected && <ReportProblem submit={submit} />}
          </div>
        </header>
        <AutonomyBanner bridge={bridge} info={autonomy} onChanged={() => void refreshAutonomy()} />
        <GateBanner bridge={bridge} />
        <CreditBanner bridge={bridge} />
        <AlertBanner bridge={bridge} projectId={selected ?? undefined} onDismiss={dismissAlert} />
        {apiReachable === true && <DiscoveryNotice bridge={bridge} />}
        {snap?.auth_hold && (
          <div role="alert" className="banner banner-rose"><strong>Auth hold — principal activations halted:</strong> <span>{snap.auth_hold}</span>
            <button className="btn ghost" onClick={() => setOpsOpen(true)}>Diagnostics</button></div>
        )}

        <main className="content" id="content">
          {apiReachable === false && (
            <div className="page-body">
              <section className="offline-card" role="status">
                <BrandMark size={52} />
                <h2>The NEXUS local API is not reachable</h2>
                <p>The desktop reads runtime state only through the local API on this machine. Starting it uses the promoted DCC runtime;
                  supervisors and workers are not affected.</p>
                <button className="btn primary" onClick={() => void startApi()} disabled={apiStarting}>{apiStarting ? "Starting…" : "Start local API"}</button>
                {autoStarting && <p role="status" className="muted small">Starting local API…</p>}
                {apiError && <p className="muted small mono">{apiError}</p>}
              </section>
            </div>
          )}
          {apiReachable !== false && !selected && projects?.length === 0 && section !== "projects" && section !== "settings" && (
            <div className="page-body"><Empty title="No registered projects" detail={<>Register one with <Mono>dcc project init</Mono>.</>} /></div>
          )}
          {selected && !snap && !project.error && apiReachable !== false && <div className="loading"><span className="spinner" aria-hidden /> Loading {selected}…</div>}
          {project.error && apiReachable !== false && <p role="alert" className="error page-body">{project.error}</p>}
          {/* With the API down, last-known project views are hidden: the offline card is the truth (found in R6). */}
          {selected && snap && apiReachable !== false && (
            <>
              {section === "mission" && <div className="page-body"><HonestStatusBar bridge={bridge} projectId={selected} onResume={resumePrincipal} />
                <WorkProfileSwitch status={honest} submit={submit} /></div>}
              {section === "mission" && <MissionControl snapshot={snap} events={project.events} liveSeqs={project.liveSeqs}
                                                        bridge={bridge} projectId={selected} status={status} honest={honest}
                                                        onOpen={(v) => setSection(v)} onOpenOps={() => setOpsOpen(true)} />}
              {section === "principal" && <>
                <div className="page-body"><HonestStatusBar bridge={bridge} projectId={selected} onResume={resumePrincipal} />
                  <PrincipalSessionCard status={honest} />
                  <ConsoleControls status={honest} submit={submit} />
                  <MissionReadiness bridge={bridge} projectId={selected} snapshot={snap} /></div>
                <PrincipalWorkspace bridge={bridge} projectId={selected} snapshot={snap}
                                    liveTick={project.status.lastSeq} submit={submit} events={project.events} />
              </>}
              {section === "plan" && <div className="page-body"><PlanView snapshot={snap} events={project.events} /></div>}
              {section === "runs" && (
                <div className="runs-split">
                  <ul className="run-list" aria-label="Runs">
                    {[...snap.runs].reverse().map((r) => (
                      <li key={r.run_id}>
                        <button aria-current={runId === r.run_id} onClick={() => setRunId(r.run_id)}>
                          <span className="run-id"><Mono>{r.run_id}</Mono></span>
                          <StatusBadge state={r.ended_utc ? (r.exit_code === 0 || r.exit_code == null ? "ACCEPTED" : "WORKER_FAILED") : "RUNNING"} compact />
                          <span className="muted">{r.role ?? UNKNOWN} · {r.model ?? UNKNOWN}</span>
                          <Timestamp iso={r.started_utc} />
                        </button>
                      </li>
                    ))}
                    {!snap.runs.length && <li><Empty title="No runs recorded" /></li>}
                  </ul>
                  <div className="run-detail">
                    {runId ? (() => { const run = snap.runs.find((r) => r.run_id === runId);
                      return run ? <RunsView key={run.run_id} bridge={bridge} projectId={selected} run={run} submit={submit} /> : null; })()
                      : <Empty title="Select a run" detail="Every worker run and principal activation, with observed model and session." />}
                  </div>
                </div>
              )}
              {section === "activity" && <div className="page-body"><ActivityView events={project.events} /></div>}
              {section === "team" && <>
                <div className="page-body"><LivenessPanel key={`live-${selected}`} bridge={bridge} projectId={selected} /></div>
                <TeamView snapshot={snap} events={project.events} liveSeqs={project.liveSeqs}
                          onOpenRun={(id) => { setRunId(id); setSection("runs"); }} />
              </>}
              {section === "visual" && <VisualView bridge={bridge} projectId={selected} snapshot={snap} submit={submit} />}
              {section === "quality" && <div className="page-body"><QualityView events={project.events} snapshot={snap} /></div>}
              {section === "usage" && <div className="page-body"><UsageView events={project.events} bridge={bridge} projectId={selected} /></div>}
              {section === "guide" && <div className="page-body"><GettingStarted /></div>}
              {section === "autopilot" && selected && <div className="page-body">
                {honest?.autopilot?.active && <div className="banner banner-info" role="status" aria-label="Autopilot run">
                  <strong>Autopilot is running until {honest.autopilot.limit}.</strong>
                  {endConfirm
                    ? <><span> End the run now? New work stops; the principal writes the Handback report.</span>
                        <button className="btn" onClick={endAutopilot}>Confirm: I'm back</button>
                        <button className="btn ghost" onClick={() => setEndConfirm(false)}>Keep running</button></>
                    : <button className="btn" onClick={() => setEndConfirm(true)}>I'm back</button>}
                </div>}
                <LastRunCard run={honest?.autopilot} />
                <AutopilotScreen bridge={bridge} projectId={selected} onStart={startAutopilot} /></div>}
              {section === "morning" && <div className="page-body"><MorningView bridge={bridge} projectId={selected} snapshot={snap}
                onAnswer={() => setSection("principal")} onOpen={(s) => setSection(s as typeof section)} /></div>}
              {section === "terminal" && <TerminalView bridge={terminalBridge} projectId={selected} snapshot={snap}
                                                        onOpenRuns={() => setSection("runs")} />}
            </>
          )}
          {section === "settings" && (
            <SettingsView theme={theme} onTheme={setTheme} motion={motion} onMotion={setMotion}
                          snapshot={selected ? snap : null} shortcuts={SHORTCUTS} bridge={bridge} />
          )}
          {section === "projects" && projects && (
            <>
              <ProjectsView projects={projects} selected={selected} bridge={bridge} defaults={snap?.configured ?? null} onOpen={(id) => { openProject(id); setSection("mission"); }} />
              {selected && <div className="page-body"><LandedCard key={`landed-${selected}`} bridge={bridge} projectId={selected} />
                <ReviewPanel key={`review-${selected}`} bridge={bridge} projectId={selected} />
                <GitCard key={selected} bridge={bridge} projectId={selected} />
                <MergePanel key={`merge-${selected}`} bridge={bridge} projectId={selected} /></div>}
              <div className="page-body"><SetupWizard bridge={bridge} onDone={() => void bridge.projects().then(setProjects).catch(() => undefined)} />
                <OwnerActionsPanel bridge={bridge} /></div>
            </>
          )}
          {section === "connections" && <>
            <div className="page-body"><AccountsPanel bridge={bridge} /><DeepSeekBalance bridge={bridge} /></div>
            <ConnectionsView bridge={bridge} />
          </>}
          {section === "teambuilder" && selected && <TeamBuilder bridge={bridge} projectId={selected} submit={submit} />}
        </main>
      </div>

      <div className="toasts"><CommandToasts tracked={tracked} /><GoalNotifications events={project.events} onOpen={() => setSection("principal")} /></div>

      <Drawer open={opsOpen} onClose={() => setOpsOpen(false)} title="Operations"
              subtitle={<><span className={`dot tone-${status.tone}`} aria-hidden /> {status.label} — {status.detail}</>}>
        {selected ? (
          <>
            <DrawerSection title="Owner controls" hint="every action is a durable command">
              <OwnerControls bridge={bridge} projectId={selected} snapshot={snap} submit={submit} terminal={terminalBridge} />
            </DrawerSection>
            <DrawerSection title="Recent commands" hint="accepted is not executed">
              {tracked.length ? <CommandLog tracked={tracked} /> : <p className="muted">No commands sent in this session.</p>}
            </DrawerSection>
          </>
        ) : <p className="muted">Select a project to control it.</p>}
        <DrawerSection title="Diagnostics">
          <HealthBar apiReachable={apiReachable} apiError={apiError} stream={selected ? project.status : null}
                     snapshot={snap} lastEventObservedAt={lastEvent} newestSeq={newestSeq}
                     onRestartApi={() => void restartApi()} restarting={apiRestarting} />
          {snap && (
            <dl className="kv diag">
              <dt>Project</dt><dd><Mono>{snap.project_id}</Mono></dd>
              <dt>Runtime</dt><dd>{snap.supervisor.runtime ? <Mono>{snap.supervisor.runtime}</Mono> : UNKNOWN}</dd>
              <dt>Last tick</dt><dd><Timestamp iso={snap.supervisor.last_tick} /></dd>
              <dt>Lease</dt><dd>{snap.lease ? <><Mono>{snap.lease.holder}</Mono> · {snap.lease.mode}</> : "none"}</dd>
              <dt>Task authority</dt><dd>{snap.tasks_source}</dd>
              <dt>Max workers</dt><dd>{fmt(snap.configured.max_workers)} <span className="muted">configured</span></dd>
              <dt>Auto principal</dt><dd>{fmt(snap.configured.auto_architect)} <span className="muted">configured</span></dd>
            </dl>
          )}
        </DrawerSection>
      </Drawer>

      <AboutDialog open={aboutOpen} onClose={() => setAboutOpen(false)} runtime={snap?.supervisor.runtime ?? null} apiReachable={apiReachable} />
      <Splash ready={projects !== null || apiError !== null}
              status={apiError ? "Local API not reachable" : projects === null ? "Connecting to the local API…" : "Loading projects…"} />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} items={paletteItems} />
    </div>
  );
}
