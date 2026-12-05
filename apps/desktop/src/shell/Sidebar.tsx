// Signal 2 sidebar (SIGNAL_2.md §4): brand, project switcher, grouped labelled navigation, collapse, theme and palette.
import { useEffect, useRef, useState, type ComponentType } from "react";
import { sectionShortcutLabel } from "./shortcuts";
import { Check, ChevronsUpDown, Command, Info, Moon, PanelLeftClose, PanelLeftOpen, Sun } from "lucide-react";
import type { ProjectSummary } from "../api/types";
import { PRODUCT } from "../brand/brand";
import { BrandMark, Wordmark } from "./BrandMark";
import { projectInitials } from "./initials";

export interface NavSection {
  id: string;
  label: string;
  icon: ComponentType<{ size?: number; "aria-hidden"?: boolean }>;
  group: string;
}

const COLLAPSE_KEY = "dcc-sidebar-collapsed";
export function loadCollapsed(): boolean {
  try { return window.localStorage.getItem(COLLAPSE_KEY) === "1"; } catch { return false; }
}
export function saveCollapsed(v: boolean) {
  try { window.localStorage.setItem(COLLAPSE_KEY, v ? "1" : "0"); } catch { /* per-viewer convenience only */ }
}

export function Sidebar({ sections, current, onSelect, projects, selected, onProject, onManageProjects, collapsed,
  onCollapse, theme, onTheme, onPalette, onAbout, badges }: {
  sections: readonly NavSection[]; current: string; onSelect: (id: string) => void;
  projects: ProjectSummary[] | null; selected: string | null; onProject: (id: string) => void; onManageProjects: () => void;
  collapsed: boolean; onCollapse: (v: boolean) => void; theme: "dark" | "light"; onTheme: () => void; onPalette: () => void; onAbout?: () => void;
  badges: Record<string, { n: number; tone: string } | undefined>;
}) {
  const groups = Array.from(new Set(sections.map((s) => s.group)));
  return (
    <nav className={`sidebar ${collapsed ? "collapsed" : ""}`} aria-label="Sections">
      <div className="sb-brand">
        {collapsed
          ? <span role="img" aria-label={PRODUCT.name} title={`${PRODUCT.name} — ${PRODUCT.subtitle}`}><BrandMark size={36} /></span>
          : (
            <div className="sb-word" title={`${PRODUCT.name} — ${PRODUCT.subtitle}`}>
              <Wordmark height={40} />
              <div className="sb-sub">{PRODUCT.subtitle}</div>
            </div>
          )}
      </div>
      <ProjectSwitcher projects={projects} selected={selected} onProject={onProject} onManage={onManageProjects} collapsed={collapsed} />
      <div className="sb-nav">
        {groups.map((g) => (
          <div className="sb-group" key={g}>
            {!collapsed && <div className="sb-group-label">{g}</div>}
            {sections.filter((s) => s.group === g).map((s) => {
              const Icon = s.icon;
              const i = sections.indexOf(s);
              const b = badges[s.id];
              return (
                <button key={s.id} className="sb-item" aria-current={current === s.id ? "page" : undefined}
                        aria-label={s.label} title={sectionShortcutLabel(s.id, i) ? `${s.label} (${sectionShortcutLabel(s.id, i)})` : s.label} onClick={() => onSelect(s.id)}>
                  <Icon size={17} aria-hidden />
                  {!collapsed && <span className="sb-label">{s.label}</span>}
                  {b && b.n > 0 && <span className={`sb-badge tone-${b.tone}`} aria-hidden>{b.n}</span>}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <div className="sb-foot">
        <button className="sb-item" onClick={onPalette} aria-label="Command palette (Ctrl+K)" title="Command palette (Ctrl+K)">
          <Command size={16} aria-hidden />{!collapsed && <><span className="sb-label">Search</span><kbd className="kbd">Ctrl K</kbd></>}
        </button>
        <div className="sb-foot-row">
          {onAbout && (
            <button className="sb-icon" onClick={onAbout} aria-label={`About ${PRODUCT.name}`} title={`About ${PRODUCT.name}`}>
              <Info size={16} aria-hidden />
            </button>
          )}
          <button className="sb-icon" onClick={onTheme} aria-label="Toggle theme (Ctrl+Shift+L)" title="Toggle theme (Ctrl+Shift+L)">
            {theme === "dark" ? <Sun size={16} aria-hidden /> : <Moon size={16} aria-hidden />}
          </button>
          <button className="sb-icon" onClick={() => onCollapse(!collapsed)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                  title={collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"}>
            {collapsed ? <PanelLeftOpen size={16} aria-hidden /> : <PanelLeftClose size={16} aria-hidden />}
          </button>
        </div>
      </div>
    </nav>
  );
}

function ProjectSwitcher({ projects, selected, onProject, onManage, collapsed }: {
  projects: ProjectSummary[] | null; selected: string | null; onProject: (id: string) => void; onManage: () => void; collapsed: boolean;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("mousedown", close); window.addEventListener("keydown", esc);
    return () => { window.removeEventListener("mousedown", close); window.removeEventListener("keydown", esc); };
  }, [open]);
  const p = projects?.find((x) => x.id === selected) ?? null;
  const name = p ? p.name ?? p.id : projects?.length === 0 ? "No project" : projects ? "Select a project" : "Not connected";
  const initials = projectInitials(name);
  return (
    <div className="sb-project" ref={ref}>
      <button className="sb-project-btn" aria-haspopup="listbox" aria-expanded={open} aria-label={`Project: ${name}`}
              title={p ? `${name} — ${p.repo ?? "repository unknown"}` : name} onClick={() => setOpen(!open)}>
        <span className="sb-project-avatar">{initials}</span>
        {!collapsed && (
          <span className="sb-project-text">
            <span className="sb-project-name">{name}</span>
            <span className="sb-project-meta">
              <span className={`dot ${p?.supervisor.running ? "dot-live" : "dot-off"}`} aria-hidden />
              {p ? (p.supervisor.running ? "supervised" : "supervisor offline") : ""}{p?.base_branch ? ` · ${p.base_branch}` : ""}
            </span>
          </span>
        )}
        {!collapsed && <ChevronsUpDown size={14} aria-hidden className="sb-project-chev" />}
      </button>
      {open && (
        <div className="popover sb-project-pop" role="listbox" aria-label="Projects">
          <div className="pop-label">Projects</div>
          {(projects ?? []).map((x) => (
            <button key={x.id} role="option" aria-selected={x.id === selected} className="pop-item"
                    onClick={() => { onProject(x.id); setOpen(false); }}>
              <span className={`dot ${x.supervisor.running ? "dot-live" : "dot-off"}`} aria-hidden />
              <span className="pop-item-main">{x.name ?? x.id}<span className="pop-item-sub mono">{x.id}</span></span>
              {x.id === selected && <Check size={14} aria-hidden />}
            </button>
          ))}
          <div className="pop-sep" />
          <button className="pop-item" onClick={() => { onManage(); setOpen(false); }}>Manage projects…</button>
        </div>
      )}
    </div>
  );
}
