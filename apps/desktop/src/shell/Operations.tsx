// Operational status pill and the Operations drawer (SIGNAL_2.md §4). Owner controls and diagnostics are unchanged
// in behaviour; they move out of the primary visual language into one consistent, always-reachable surface.
import { useEffect, type ReactNode } from "react";
import { Activity, X } from "lucide-react";
import type { OpStatus } from "./status";

export function StatusPill({ status, onClick }: { status: OpStatus; onClick: () => void }) {
  return (
    <button className={`status-pill tone-${status.tone} ${status.active ? "is-active" : ""}`} onClick={onClick}
            aria-label={`Operations: ${status.label}`} title={`${status.detail} — open operations and diagnostics`}>
      <span className="pulse-dot" aria-hidden />
      <span className="status-pill-label">{status.label}</span>
      <Activity size={14} aria-hidden className="status-pill-icon" />
    </button>
  );
}

export function Drawer({ open, onClose, title, subtitle, children }: {
  open: boolean; onClose: () => void; title: string; subtitle?: ReactNode; children: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="drawer-layer">
      <div className="scrim" onClick={onClose} aria-hidden />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={title}>
        <header className="drawer-head">
          <div>
            <h2 className="drawer-title">{title}</h2>
            {subtitle && <div className="drawer-sub">{subtitle}</div>}
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={16} aria-hidden /></button>
        </header>
        <div className="drawer-body">{children}</div>
      </aside>
    </div>
  );
}

export function DrawerSection({ title, children, hint }: { title: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <section className="drawer-section">
      <div className="drawer-section-head"><h3>{title}</h3>{hint && <span className="muted">{hint}</span>}</div>
      {children}
    </section>
  );
}
