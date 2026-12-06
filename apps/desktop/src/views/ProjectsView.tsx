// Projects (Mission 04 DCC-09; SIGNAL_2.md §6; DECISIONS D40, D42): every registered project as a card with its live
// supervision state, plus the onboarding wizard (repository → validation → identity → models & limits → register).
// Registration, archive and restore are registry operations of the DCC launcher; repository files are never touched.
import { useEffect, useState } from "react";
import { Archive, ArchiveRestore, Check, CircleAlert, FolderGit2, Loader2, Play, Plus, X } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { ProjectSummary } from "../api/types";
import { Mono } from "../design/primitives";
import "./ProjectsView.css";
import { projectInitials } from "../shell/initials";

interface Validation {
  ok: boolean; repo: string | null; base_branch: string | null; suggested_id: string | null;
  checks: { name: string; ok: boolean; detail: string }[];
}
interface Registered { id: string; name?: string; repo: string; archived?: boolean; base_branch?: string }

export function parseValidation(text: string): Validation | null {
  try {
    const v = JSON.parse(text) as Validation;
    return Array.isArray(v.checks) ? v : null;
  } catch { return null; }
}

const ID_RE = /^[a-z0-9][a-z0-9-]{1,39}$/;
const MODEL_RE = /^[A-Za-z0-9._/:-]{1,100}$/;

export function ProjectsView({ projects, selected, bridge, onOpen, defaults }: {
  projects: ProjectSummary[]; selected: string | null; bridge: Bridge; onOpen: (id: string) => void;
  defaults?: { worker_model: string | null; architect_model: string | null; max_workers: number | null } | null;
}) {
  const [wizard, setWizard] = useState(false);
  const [archived, setArchived] = useState<Registered[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: "rose" | "emerald"; text: string } | null>(null);
  const [confirmArchive, setConfirmArchive] = useState<string | null>(null);

  const loadArchived = () => bridge.project("list", {})
    .then((t) => { try { setArchived((JSON.parse(t) as Registered[]).filter((p) => p.archived)); } catch { setArchived([]); } })
    .catch(() => setArchived([]));
  useEffect(() => { void loadArchived(); }, [bridge, projects.length]); // eslint-disable-line react-hooks/exhaustive-deps

  async function registry(action: "archive" | "restore", id: string) {
    setBusy(`${action}:${id}`); setMessage(null); setConfirmArchive(null);
    try {
      await bridge.project(action, { id });
      setMessage({ tone: "emerald", text: action === "archive" ? `${id} archived — its repository, state and evidence are untouched.` : `${id} restored.` });
      void loadArchived();
    } catch (e) { setMessage({ tone: "rose", text: String(e) }); }
    setBusy(null);
  }

  return (
    <div className="page-body projects">
      {message && <div role="status" className={`banner banner-inline tone-${message.tone}`}>{message.text}
        <button className="icon-btn" aria-label="Dismiss" onClick={() => setMessage(null)}><X size={14} aria-hidden /></button></div>}
      {wizard && <Onboarding bridge={bridge} defaults={defaults ?? null} onClose={() => setWizard(false)}
                             onRegistered={(id) => { setWizard(false); setMessage({ tone: "emerald", text: `${id} registered. It appears below within a few seconds; start its supervisor when you are ready.` }); }} />}
      <div className="proj-grid">
        {projects.map((p) => {
          const name = p.name ?? p.id;
          const initials = projectInitials(name);
          return (
            <article key={p.id} className={`proj-card ${p.id === selected ? "is-current" : ""}`}>
              <header className="proj-head">
                <span className="proj-avatar">{initials}</span>
                <div className="proj-title">
                  <h2>{name}</h2>
                  <Mono>{p.id}</Mono>
                </div>
                {p.id === selected && <span className="badge tone-blue">Current</span>}
              </header>
              <dl className="proj-facts">
                <div><dt>Supervisor</dt><dd><span className={`dot ${p.supervisor.running ? "dot-live" : "dot-off"}`} aria-hidden />
                  {p.supervisor.running ? (p.supervisor.paused ? "running · dispatch paused" : "running") : "not running"}</dd></div>
                <div><dt>Base branch</dt><dd>{p.base_branch ?? <span className="unknown">unknown</span>}</dd></div>
                <div><dt>Events</dt><dd className="num">{p.head_seq ?? <span className="unknown">unknown</span>}</dd></div>
                <div><dt>Runtime</dt><dd>{p.supervisor.runtime ? <Mono title={p.supervisor.runtime}>{p.supervisor.runtime.slice(0, 12)}</Mono> : <span className="unknown">none</span>}</dd></div>
              </dl>
              <div className="proj-repo" title={p.repo ?? undefined}><FolderGit2 size={14} aria-hidden /> <Mono title={p.repo ?? undefined}>{p.repo ?? "repository unknown"}</Mono></div>
              <footer className="proj-actions">
                <button className={`btn ${p.supervisor.running ? "primary" : ""}`} onClick={() => onOpen(p.id)}>Open</button>
                {!p.supervisor.running && <button className="btn" onClick={() => bridge.control("supervisor_start", p.id)}><Play size={13} aria-hidden /> Start supervisor</button>}
                {!p.supervisor.running && (confirmArchive === p.id
                  ? <span className="confirm" role="alertdialog" aria-label="Confirm archive">Archive {p.id}?
                      <button className="btn danger" onClick={() => registry("archive", p.id)} disabled={busy !== null}>Archive</button>
                      <button className="btn ghost" onClick={() => setConfirmArchive(null)}>Keep</button></span>
                  : <button className="btn ghost proj-archive" onClick={() => setConfirmArchive(p.id)} title="Remove from the active list only; nothing is deleted">
                      <Archive size={13} aria-hidden /> Archive</button>)}
              </footer>
            </article>
          );
        })}
        <button className="proj-card proj-new" onClick={() => setWizard(true)} disabled={wizard}>
          <span className="proj-new-icon"><Plus size={20} aria-hidden /></span>
          <h2>Register a project</h2>
          <p className="muted">Bring an existing git repository under NEXUS. It gets its own state, principal session and worker
            pool. NEXUS never moves, modifies or deletes the repository's files.</p>
        </button>
      </div>
      {archived.length > 0 && (
        <section className="proj-archived" aria-label="Archived projects">
          <h3 className="card-title">Archived</h3>
          {archived.map((a) => (
            <div key={a.id} className="proj-archived-row">
              <Mono>{a.id}</Mono><span className="muted">{a.name ?? ""}</span><Mono title={a.repo}>{a.repo}</Mono>
              <button className="btn" onClick={() => registry("restore", a.id)} disabled={busy !== null}><ArchiveRestore size={13} aria-hidden /> Restore</button>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}

const STEPS = ["Repository", "Identity", "Models & limits", "Register"] as const;

function Onboarding({ bridge, defaults, onClose, onRegistered }: {
  bridge: Bridge; defaults: { worker_model: string | null; architect_model: string | null; max_workers: number | null } | null;
  onClose: () => void; onRegistered: (id: string) => void;
}) {
  const [step, setStep] = useState(0);
  const [repo, setRepo] = useState("");
  const [validation, setValidation] = useState<Validation | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [worker, setWorker] = useState(defaults?.worker_model ?? "");
  const [principal, setPrincipal] = useState(defaults?.architect_model ?? "");
  const [maxWorkers, setMaxWorkers] = useState(Math.min(8, Math.max(1, defaults?.max_workers ?? 2)));
  const [registering, setRegistering] = useState(false);

  async function validate(withId?: string) {
    setChecking(true); setError(null);
    try {
      const v = parseValidation(await bridge.project("validate", withId ? { repo, id: withId } : { repo }));
      if (!v) throw new Error("the launcher returned no validation report");
      setValidation(v);
      if (!withId && v.suggested_id && !id) setId(v.suggested_id);
      return v;
    } catch (e) { setError(String(e)); setValidation(null); return null; } finally { setChecking(false); }
  }

  async function register() {
    setRegistering(true); setError(null);
    const v = await validate(id);
    if (!v || !v.ok) { setRegistering(false); setStep(v ? 0 : step); return; }
    try {
      await bridge.project("init", { repo, id, name: name.trim(), worker_model: worker, architect_model: principal, max_workers: String(maxWorkers) });
      onRegistered(id);
    } catch (e) { setError(String(e)); }
    setRegistering(false);
  }

  const canNext = step === 0 ? !!validation?.ok : step === 1 ? ID_RE.test(id) && name.length <= 80
    : step === 2 ? MODEL_RE.test(worker) && MODEL_RE.test(principal) : false;

  return (
    <section className="wizard card" aria-label="Register a project">
      <header className="wizard-head">
        <div><h2 className="card-title">Register a project</h2><div className="card-sub">Registry only — the repository is read, never modified.</div></div>
        <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={16} aria-hidden /></button>
      </header>
      <ol className="wizard-steps">
        {STEPS.map((s, i) => <li key={s} className={i === step ? "on" : i < step ? "done" : ""}><span className="wz-num">{i < step ? <Check size={12} aria-hidden /> : i + 1}</span>{s}</li>)}
      </ol>
      <div className="wizard-body">
        {step === 0 && (
          <>
            <label className="field"><span>Repository path</span>
              <div className="field-row">
                <input value={repo} onChange={(e) => { setRepo(e.target.value); setValidation(null); }} placeholder="C:\path\to\repository"
                       aria-label="Repository path" spellCheck={false} onKeyDown={(e) => { if (e.key === "Enter" && repo.trim()) void validate(); }} />
                <button className="btn" onClick={() => validate()} disabled={!repo.trim() || checking}>
                  {checking ? <Loader2 size={13} className="spin" aria-hidden /> : null} Validate</button>
              </div>
              <span className="field-hint">An existing git repository with at least one commit, inside an authorized root when roots are configured.</span>
            </label>
            {validation && (
              <ul className="checks" aria-label="Validation">
                {validation.checks.map((c) => (
                  <li key={c.name} className={c.ok ? "ok" : "bad"}>
                    {c.ok ? <Check size={14} aria-hidden /> : <CircleAlert size={14} aria-hidden />}
                    <span className="check-name">{c.name}</span><span className="check-detail">{c.detail}</span>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        {step === 1 && (
          <div className="field-grid">
            <label className="field"><span>Project id</span>
              <input value={id} onChange={(e) => setId(e.target.value.toLowerCase())} aria-label="Project id" spellCheck={false} />
              <span className={`field-hint ${id && !ID_RE.test(id) ? "error" : ""}`}>2–40 lower-case letters, digits and “-”. Used for state folders and the API.</span></label>
            <label className="field"><span>Display name</span>
              <input value={name} onChange={(e) => setName(e.target.value)} aria-label="Display name" placeholder={id} maxLength={80} />
              <span className="field-hint">Optional. Shown in the sidebar and project switcher.</span></label>
            <div className="field"><span>Repository</span><Mono>{validation?.repo ?? repo}</Mono>
              <span className="field-hint">Base branch: {validation?.base_branch ?? "unknown"}</span></div>
          </div>
        )}
        {step === 2 && (
          <div className="field-grid">
            <label className="field"><span>Worker model</span>
              <input value={worker} onChange={(e) => setWorker(e.target.value)} aria-label="Worker model" spellCheck={false} placeholder="provider/model" />
              <span className="field-hint">As listed by the worker CLI. Prefilled from the current project's configuration.</span></label>
            <label className="field"><span>Principal model</span>
              <input value={principal} onChange={(e) => setPrincipal(e.target.value)} aria-label="Principal model" spellCheck={false} />
              <span className="field-hint">Configured value; the observed model is shown once the principal runs.</span></label>
            <label className="field"><span>Max parallel workers · {maxWorkers}</span>
              <input type="range" min={1} max={8} value={maxWorkers} onChange={(e) => setMaxWorkers(Number(e.target.value))} aria-label="Max parallel workers" />
              <span className="field-hint">Also bounded by the global worker cap across all projects.</span></label>
            <div className="field"><span>Defaults</span><span className="field-hint">Automatic principal activation starts off; turn it on in the project's configuration when you are ready.</span></div>
          </div>
        )}
        {step === 3 && (
          <dl className="review">
            <dt>Repository</dt><dd><Mono>{validation?.repo ?? repo}</Mono></dd>
            <dt>Project</dt><dd><Mono>{id}</Mono>{name ? ` · ${name}` : ""}</dd>
            <dt>Base branch</dt><dd>{validation?.base_branch ?? "unknown"}</dd>
            <dt>Worker model</dt><dd><Mono>{worker}</Mono> <span className="muted">configured</span></dd>
            <dt>Principal model</dt><dd><Mono>{principal}</Mono> <span className="muted">configured</span></dd>
            <dt>Max workers</dt><dd>{maxWorkers}</dd>
          </dl>
        )}
        {error && <p role="alert" className="error small">{error}</p>}
      </div>
      <footer className="wizard-foot">
        <button className="btn ghost" onClick={() => (step ? setStep(step - 1) : onClose())}>{step ? "Back" : "Cancel"}</button>
        {step < 3
          ? <button className="btn primary" onClick={() => setStep(step + 1)} disabled={!canNext}>Continue</button>
          : <button className="btn primary" onClick={register} disabled={registering}>{registering ? "Registering…" : "Register project"}</button>}
      </footer>
    </section>
  );
}
