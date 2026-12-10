// Settings view (Signal 2, SIGNAL_2.md §6): categorised settings with a category rail and one scrolling content pane.
//
// Every value carries its provenance: editable (a local preference this view changes), configured (a value the API
// labels as configuration), observed (a runtime fact from the snapshot), unavailable (DCC does not expose it), or
// needs owner authorization (billed routes and consultation, D14). Model strings are configuration, never observed
// model evidence on this screen (D29). Only Appearance is editable today. The shortcut list belongs to the App shell
// and arrives as a prop; this view never invents shortcuts.
import { useEffect, useRef, useState } from "react";
import type { JSX, ReactNode } from "react";
import {
  Activity, Bot, Cpu, Crown, Keyboard, type LucideIcon, Palette, Scale, ServerCog, ShieldCheck, Stethoscope,
} from "lucide-react";
import type { Snapshot } from "../api/types";
import type { Bridge } from "../api/bridge";
import { Empty, Kbd, Mono, Unknown } from "../design/primitives";
import { ServiceHealth } from "../health/ServiceHealth";
import { UpdatePanel } from "../update/UpdatePanel";
import { PrincipalActivity } from "../settings/PrincipalActivity";
import { RuntimeSettings } from "../settings/RuntimeSettings";
import { ServiceKeys } from "../settings/ServiceKeys";
import { UsagePolicy } from "../connections/UsagePolicy";
import type { MotionPref, Shortcut, Theme } from "../shell/preferences";
import "../shell/motion.css";
import "./SettingsView.css";

export type Provenance = "editable" | "configured" | "observed" | "unavailable" | "authorization";

const PROVENANCE: Record<Provenance, { label: string; tone: string; hint: string }> = {
  editable: { label: "editable", tone: "blue", hint: "A local preference you can change here." },
  configured: { label: "configured", tone: "violet", hint: "Configuration reported by the local API, not an observation." },
  observed: { label: "observed", tone: "emerald", hint: "A runtime fact from the latest snapshot." },
  unavailable: { label: "unavailable", tone: "faint", hint: "NEXUS does not expose this value to the desktop." },
  authorization: { label: "needs owner authorization", tone: "amber", hint: "Requires the owner's explicit authorization (D14)." },
};

function ProvenanceChip({ kind }: { kind: Provenance }) {
  const p = PROVENANCE[kind];
  return <span className={`set-prov tone-${p.tone}`} title={p.hint}>{p.label}</span>;
}

function Row({ label, description, value, kind, wide = false }: {
  label: string; description?: ReactNode; value: ReactNode; kind: Provenance; wide?: boolean;
}) {
  return (
    <div className={`set-row${wide ? " set-row-wide" : ""}`}>
      <div className="set-row-text">
        <div className="set-row-label">{label}</div>
        {description && <div className="set-row-desc">{description}</div>}
      </div>
      <div className="set-row-value">
        <div className="set-row-control">{value}</div>
        <ProvenanceChip kind={kind} />
      </div>
    </div>
  );
}

function Group({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="set-group" aria-label={title}>
      <h3 className="set-group-title">{title}</h3>
      <div className="set-group-body">{children}</div>
      {note && <p className="set-group-note">{note}</p>}
    </section>
  );
}

const CATEGORIES: { id: string; label: string; icon: LucideIcon; blurb: string }[] = [
  { id: "appearance", label: "Appearance", icon: Palette, blurb: "Theme and motion for this desktop." },
  { id: "providers", label: "Providers & models", icon: Cpu, blurb: "Configured models and provider routes." },
  { id: "principal", label: "Principal", icon: Crown, blurb: "Principal engineer activation and consultation." },
  { id: "workers", label: "Workers", icon: Bot, blurb: "Parallel workers and their limits." },
  { id: "runtime", label: "Runtime & resources", icon: ServerCog, blurb: "Supervisor, runtime snapshot and state sources." },
  { id: "security", label: "Security & permissions", icon: ShieldCheck, blurb: "Billed routes, credentials and process control." },
  { id: "policies", label: "Project policies", icon: Scale, blurb: "Holds and integrity checks for this project." },
  { id: "shortcuts", label: "Shortcuts", icon: Keyboard, blurb: "Keyboard shortcuts registered by the shell." },
  { id: "diagnostics", label: "Diagnostics", icon: Stethoscope, blurb: "Raw identifiers from the latest snapshot." },
];

function Category({ id, children }: { id: string; children: ReactNode }) {
  const c = CATEGORIES.find((x) => x.id === id) as (typeof CATEGORIES)[number];
  const Icon = c.icon;
  return (
    <div className="set-cat" id={`settings-${id}`} data-cat={id}>
      <header className="set-cat-head">
        <span className="set-cat-icon" aria-hidden><Icon size={16} /></span>
        <div>
          <h2 className="set-cat-title">{c.label}</h2>
          <p className="set-cat-blurb">{c.blurb}</p>
        </div>
      </header>
      {children}
    </div>
  );
}

function ThemeCard({ value, label, checked, onSelect }: {
  value: Theme; label: string; checked: boolean; onSelect: () => void;
}) {
  return (
    <label className={`set-choice set-theme${checked ? " is-checked" : ""}`}>
      <span className={`set-swatch swatch-${value}`} aria-hidden>
        <span className="sw-side" />
        <span className="sw-main">
          <span className="sw-bar sw-bar-strong" />
          <span className="sw-bar" />
          <span className="sw-cards"><span className="sw-card sw-accent" /><span className="sw-card" /><span className="sw-card" /></span>
        </span>
      </span>
      <span className="set-choice-foot">
        <input type="radio" name="dcc-theme" value={value} checked={checked} onChange={onSelect} />
        {label}
      </span>
    </label>
  );
}

function MotionCard({ value, label, checked, onSelect }: {
  value: MotionPref; label: string; checked: boolean; onSelect: () => void;
}) {
  return (
    <label className={`set-choice set-motion${checked ? " is-checked" : ""}`}>
      <span className={`set-motion-viz motion-${value}`} aria-hidden>
        <span className="mv-track"><span className="mv-dot" /></span>
      </span>
      <span className="set-choice-foot">
        <input type="radio" name="dcc-motion" value={value} checked={checked} onChange={onSelect} />
        {label}
      </span>
    </label>
  );
}

function ConfiguredModels({ snapshot }: { snapshot: Snapshot | null }): JSX.Element {
  const worker = snapshot?.configured.worker_model ?? null;
  const principal = snapshot?.configured.architect_model ?? null;
  return (
    <Group
      title="Models"
      note={snapshot
        ? "These are configured values, not observed model evidence (D29). Each run records its observed model in Runs & review."
        : "No snapshot received: the configured models are unknown, and no model is claimed."}
    >
      <Row label="Worker model" description="Model the supervisor configures for worker runs."
           value={worker ? <Mono>{worker}</Mono> : <Unknown what="worker model" />}
           kind={worker ? "configured" : "unavailable"} />
      <Row label="Principal model" description="Model configured for principal (architect) activations."
           value={principal ? <Mono>{principal}</Mono> : <Unknown what="principal model" />}
           kind={principal ? "configured" : "unavailable"} />
    </Group>
  );
}

function onOff(v: boolean | null | undefined): ReactNode {
  return v === true ? "On" : v === false ? "Off" : <Unknown />;
}

function NoSnapshot() {
  return <span className="unknown">no snapshot</span>;
}

export function SettingsView({
  theme,
  onTheme,
  motion,
  onMotion,
  snapshot,
  shortcuts,
  bridge,
}: {
  theme: Theme;
  onTheme: (t: Theme) => void;
  motion: MotionPref;
  onMotion: (m: MotionPref) => void;
  snapshot: Snapshot | null;
  shortcuts: Shortcut[];
  /** R13D: read-only keeper/service health, mounted in Runtime & resources. Omitted: the panel is not mounted. */
  bridge?: Bridge;
}): JSX.Element {
  const [active, setActive] = useState("appearance");
  const paneRef = useRef<HTMLDivElement>(null);
  const cfg = snapshot?.configured ?? null;
  const sup = snapshot?.supervisor ?? null;

  // Scroll-spy: highlight the category whose header is nearest the top of the viewport. Optional in environments
  // without IntersectionObserver (tests); clicking a category always sets it.
  useEffect(() => {
    const root = paneRef.current;
    if (!root || typeof IntersectionObserver === "undefined") return;
    const visible = new Map<string, number>();
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        const id = (e.target as HTMLElement).dataset.cat as string;
        if (e.isIntersecting) visible.set(id, e.boundingClientRect.top); else visible.delete(id);
      }
      const top = [...visible.entries()].sort((a, b) => a[1] - b[1])[0];
      if (top) setActive(top[0]);
    }, { rootMargin: "0px 0px -65% 0px" });
    root.querySelectorAll<HTMLElement>("[data-cat]").forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  const go = (id: string) => {
    setActive(id);
    const el = paneRef.current?.querySelector<HTMLElement>(`[data-cat="${id}"]`);
    el?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  };

  return (
    <div className="settings2">
      <nav className="set-nav" aria-label="Settings categories">
        <ul>
          {CATEGORIES.map((c) => {
            const Icon = c.icon;
            return (
              <li key={c.id}>
                <button type="button" className="set-nav-item" aria-current={active === c.id ? "true" : undefined}
                        onClick={() => go(c.id)}>
                  <Icon size={15} aria-hidden />
                  <span>{c.label}</span>
                </button>
              </li>
            );
          })}
        </ul>
        <div className="set-legend" aria-label="Value labels">
          <div className="set-legend-title">Value labels</div>
          {(Object.keys(PROVENANCE) as Provenance[]).map((k) => (
            <div key={k} className="set-legend-row"><ProvenanceChip kind={k} /></div>
          ))}
        </div>
      </nav>

      <div className="set-pane" ref={paneRef}>
        <Category id="appearance">
          <Group title="Theme">
            <fieldset className="set-fieldset">
              <legend className="set-legend-hidden">Theme</legend>
              <div className="set-choices">
                <ThemeCard value="dark" label="Dark" checked={theme === "dark"} onSelect={() => onTheme("dark")} />
                <ThemeCard value="light" label="Light" checked={theme === "light"} onSelect={() => onTheme("light")} />
              </div>
            </fieldset>
            <Row label="Color theme" description="Applies immediately and is remembered on this device. Ctrl+Shift+L toggles it."
                 value={<span className="set-strong">{theme === "dark" ? "Dark" : "Light"} theme</span>} kind="editable" />
          </Group>
          <Group title="Motion">
            <fieldset className="set-fieldset">
              <legend className="set-legend-hidden">Motion</legend>
              <div className="set-choices">
                <MotionCard value="system" label="Follow system" checked={motion === "system"} onSelect={() => onMotion("system")} />
                <MotionCard value="reduce" label="Reduce motion" checked={motion === "reduce"} onSelect={() => onMotion("reduce")} />
              </div>
            </fieldset>
            <Row label="Motion preference"
                 description="Follow system leaves the OS reduced-motion preference in charge. Reduce motion stops the duration tokens and disables the live-event highlight."
                 value={<span className="set-strong">{motion === "system" ? "Follows the OS" : "Reduced"}</span>} kind="editable" />
          </Group>
        </Category>

        <Category id="providers">
          <ConfiguredModels snapshot={snapshot} />
          <Group title="Provider routes" note="Billed routes stay off until the owner authorizes them (D14).">
            <Row label="Kilo Gateway" description="Billed gateway route for worker models."
                 value={<span>Gateway not used — direct DeepSeek route</span>} kind="authorization" />
            <Row label="Fable usage credits" description="Billed consultation route."
                 value={<span>Fable disabled pending authorization</span>} kind="authorization" />
            <Row label="OpenRouter" description="Billed third-party model route."
                 value={<span>Not used</span>} kind="authorization" />
          </Group>
          {/* R20A/D113: the provider usage policy report. Without a bridge or a selected project there is no
              report to read, so the panel is not mounted. */}
          {bridge && snapshot?.project_id && (
            <UsagePolicy bridge={bridge} projectId={snapshot.project_id} />
          )}
        </Category>

        <Category id="principal">
          <Group title="Activation">
            <Row label="Automatic principal activation" description="Whether the supervisor activates the principal on its own (auto_architect)."
                 value={cfg ? <span className="set-strong">{onOff(cfg.auto_architect)}</span> : <NoSnapshot />}
                 kind={cfg ? "configured" : "unavailable"} />
            <Row label="Principal lease" description="The current holder of the principal activation lease."
                 value={!snapshot ? <NoSnapshot /> : snapshot.lease ? <Mono>{snapshot.lease.holder}</Mono> : <span>none held</span>}
                 kind={snapshot ? "observed" : "unavailable"} />
          </Group>
          <Group title="Advisor" note="An advisor consultation could only be displayed from an observed event, and none is authorized.">
            <Row label="Advisor consultation" description="Second-opinion consultation for the principal."
                 value={<span>off — consultation not authorized by the owner (D14)</span>} kind="authorization" />
          </Group>
          {/* R14F: the selected project's allowance, activation history and owner controls. Without a bridge or a
              selected project there is no report to read, so the panel is not mounted. */}
          {bridge && snapshot?.project_id && (
            <PrincipalActivity bridge={bridge} projectId={snapshot.project_id} />
          )}
        </Category>

        <Category id="workers">
          <Group title="Capacity" note="The worker model is listed under Providers & models.">
            <Row label="Maximum parallel workers" description="Upper bound on concurrent worker runs for this project."
                 value={cfg ? (cfg.max_workers != null ? <span className="set-metric">{cfg.max_workers}</span> : <Unknown />) : <NoSnapshot />}
                 kind={cfg ? "configured" : "unavailable"} />
            <Row label="Global worker cap" description="Machine-wide limit across projects (D40)."
                 value={<span className="unknown">not reported by the local API</span>} kind="unavailable" />
            <Row label="Runs recorded" description="Worker runs and principal activations in the latest snapshot."
                 value={snapshot ? <span className="set-metric">{snapshot.runs.length}</span> : <NoSnapshot />}
                 kind={snapshot ? "observed" : "unavailable"} />
          </Group>
        </Category>

        <Category id="runtime">
          <Group title="Supervisor" note={<>Deploy changes with <Mono>dcc runtime snapshot</Mono> and <Mono>dcc runtime promote</Mono> (D16); the desktop never edits the runtime.</>}>
            <Row label="Supervisor" description="Process that dispatches and integrates work."
                 value={sup ? <span className="set-inline"><span className={`dot ${sup.running ? "dot-live" : "dot-off"}`} />{sup.running ? (sup.paused ? "Running, dispatch paused" : "Running") : "Not running"}</span> : <NoSnapshot />}
                 kind={sup ? "observed" : "unavailable"} />
            <Row label="Runtime snapshot" description="Immutable runtime the supervisor runs from."
                 value={sup ? (sup.runtime ? <Mono>{sup.runtime}</Mono> : <Unknown />) : <NoSnapshot />}
                 kind={sup ? "observed" : "unavailable"} />
            <Row label="Configuration source" description="Where the configured values above come from."
                 value={cfg ? <span>{cfg.source}</span> : <NoSnapshot />} kind={cfg ? "configured" : "unavailable"} />
            <Row label="Task state source" description="The authoritative task store."
                 value={snapshot ? <span>{snapshot.tasks_source}</span> : <NoSnapshot />} kind={snapshot ? "observed" : "unavailable"} />
          </Group>
          {/* R20A/D117: the owner-adjustable runtime settings registry. Without a bridge or a selected project there
              is no registry to read, so the panel is not mounted. */}
          {bridge && snapshot?.project_id && (
            <RuntimeSettings bridge={bridge} projectId={snapshot.project_id} />
          )}
          {/* R13D: keeper/service health. Read-only; the panel never starts, stops or restarts a service.
              Without a bridge there is no data source, so the panel is not mounted (the App always supplies one). */}
          {bridge && <ServiceHealth bridge={bridge} />}
          {/* CP4: Update NEXUS / Roll back (READY R6). Owner-started; progress from GET /v1/update. */}
          {bridge && <UpdatePanel bridge={bridge} />}
        </Category>

        <Category id="security">
          <Group title="Permissions">
            <Row label="Billed routes" description="Advisor, Fable usage credits, Kilo Gateway and OpenRouter."
                 value={<span>Off until the owner authorizes</span>} kind="authorization" />
            <Row label="API credentials" description="The bearer token stays on the native side; the webview never sees it (D23)."
                 value={<span className="unknown">not shown in the desktop</span>} kind="unavailable" />
            <Row label="Protected locations" description="Privacy guard roots are deliberately not exposed to the desktop."
                 value={<span className="unknown">not shown in the desktop</span>} kind="unavailable" />
            <Row label="Process control" description="Only NEXUS's ownership-verified cancellation may end a run it started (D33, D34)."
                 value={<span>Owner commands only</span>} kind="configured" />
          </Group>
          {/* R22A/D123: service keys for the services NEXUS calls. The panel's data comes from the launcher through
              the bridge; without a bridge there is no source, so it is not mounted. */}
          {bridge && <ServiceKeys bridge={bridge} />}
        </Category>

        <Category id="policies">
          <Group title="Project state">
            <Row label="Auth hold" description="When set, principal activations are halted."
                 value={!snapshot ? <NoSnapshot /> : snapshot.auth_hold ? <span className="set-warn">{snapshot.auth_hold}</span> : <span>none</span>}
                 kind={snapshot ? "observed" : "unavailable"} />
            <Row label="State drift" description="Differences between the task store and the event log."
                 value={!snapshot ? <NoSnapshot /> : snapshot.drift === null ? <Unknown /> : <span>{snapshot.drift.length === 0 ? "none detected" : `${snapshot.drift.length} differences`}</span>}
                 kind={snapshot ? "observed" : "unavailable"} />
            <Row label="Editing policies" description="Write scopes, review rules and merge policy are set in the project configuration."
                 value={<span className="unknown">read-only in the desktop</span>} kind="unavailable" />
          </Group>
        </Category>

        <Category id="shortcuts">
          <div className="set-group">
            {shortcuts.length === 0 ? (
              <Empty title="No shortcuts registered" detail="The application shell supplies the shortcut list." />
            ) : (
              <table className="set-shortcuts">
                <thead>
                  <tr>
                    <th scope="col">Shortcut</th>
                    <th scope="col">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {shortcuts.map((s, i) => (
                    <tr key={`${s.action}-${i}`}>
                      <td className="set-keys">
                        {s.keys.map((key, j) => (
                          <span key={`${key}-${j}`}>
                            {j > 0 ? <span className="set-plus"> + </span> : null}
                            <Kbd>{key}</Kbd>
                          </span>
                        ))}
                      </td>
                      <td>{s.action}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Category>

        <Category id="diagnostics">
          <Group title="Snapshot" note={<>Live stream state, drift and owner controls are in the operations drawer (<Activity size={12} aria-hidden /> status pill).</>}>
            <Row label="Project id" value={snapshot ? <Mono>{snapshot.project_id}</Mono> : <NoSnapshot />} kind={snapshot ? "observed" : "unavailable"} />
            <Row label="API version" value={snapshot ? <Mono>{String(snapshot.api_version)}</Mono> : <NoSnapshot />} kind={snapshot ? "observed" : "unavailable"} />
            <Row label="Snapshot generated" value={snapshot ? <Mono>{snapshot.generated_at_utc}</Mono> : <NoSnapshot />} kind={snapshot ? "observed" : "unavailable"} />
            <Row label="Head event" value={snapshot ? (snapshot.head_seq != null ? <Mono>{`seq ${snapshot.head_seq}`}</Mono> : <Unknown />) : <NoSnapshot />} kind={snapshot ? "observed" : "unavailable"} />
            <Row label="Supervisor process" value={sup ? (sup.pid != null ? <Mono>{`pid ${sup.pid}`}</Mono> : <Unknown />) : <NoSnapshot />} kind={sup ? "observed" : "unavailable"} />
          </Group>
        </Category>
      </div>
    </div>
  );
}
