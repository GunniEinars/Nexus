// Shared primitives (DESIGN_SYSTEM.md §6). Views compose these instead of styling state or identity by hand.
import type { ReactNode } from "react";
import { agentIdentity } from "./agents";
import { stateVisual, type StateVisual } from "./states";

export function StateGlyph({ v }: { v: StateVisual }) {
  const c = `var(--${v.tone === "faint" ? "fg-faint" : v.tone})`;
  const common = { width: 10, height: 10, viewBox: "0 0 10 10", "aria-hidden": true } as const;
  switch (v.glyph) {
    case "dot": return <svg {...common}><circle cx="5" cy="5" r="4" fill={c} /></svg>;
    case "ring": return <svg {...common}><circle cx="5" cy="5" r="3.5" fill="none" stroke={c} strokeWidth="1.5" /></svg>;
    case "bar": return <svg {...common}><rect x="1" y="4" width="8" height="2.2" rx="1" fill={c} /></svg>;
    case "eye": return <svg {...common}><ellipse cx="5" cy="5" rx="4.2" ry="2.8" fill="none" stroke={c} strokeWidth="1.3" /><circle cx="5" cy="5" r="1.3" fill={c} /></svg>;
    case "up": return <svg {...common}><path d="M5 1.5 8.5 6H6v2.5H4V6H1.5z" fill={c} /></svg>;
    case "rotate": return <svg {...common}><path d="M8.3 5A3.3 3.3 0 1 1 5 1.7" fill="none" stroke={c} strokeWidth="1.4" /><path d="M5 0v3.4l2-1.7z" fill={c} /></svg>;
    case "check": return <svg {...common}><path d="m1.5 5.2 2.3 2.3 4.7-4.9" fill="none" stroke={c} strokeWidth="1.6" /></svg>;
    case "check-solid": return <svg {...common}><circle cx="5" cy="5" r="4.5" fill={c} /><path d="m2.8 5.1 1.6 1.6 2.9-3" fill="none" stroke="var(--fg-on-accent)" strokeWidth="1.4" /></svg>;
    case "cross": return <svg {...common}><path d="m2 2 6 6M8 2 2 8" stroke={c} strokeWidth="1.6" /></svg>;
    case "slash": return <svg {...common}><circle cx="5" cy="5" r="3.8" fill="none" stroke={c} strokeWidth="1.2" /><path d="M2.5 7.5 7.5 2.5" stroke={c} strokeWidth="1.2" /></svg>;
    default: return <svg {...common}><text x="5" y="8.5" fontSize="9" textAnchor="middle" fill={c}>?</text></svg>;
  }
}

/** A task/run state: glyph + label + tone, never colour alone. `raw` keeps the harness state visible on hover. */
export function StatusBadge({ state, compact = false }: { state: string | null | undefined; compact?: boolean }) {
  const v = stateVisual(state);
  return (
    <span className={`badge tone-${v.tone}`} title={state ?? "unknown"} data-ui-state={v.ui}>
      <StateGlyph v={v} />
      {!compact && <span>{v.label}</span>}
    </span>
  );
}

export function AgentMark({ role, id, size = 22 }: { role: string | null | undefined; id?: string | null; size?: number }) {
  const a = agentIdentity(role, id);
  return (
    <span className={`agent-mark shape-${a.shape} tone-${a.tone}`} style={{ width: size, height: size }}
          title={a.label} aria-label={a.label} role="img">
      <span>{a.mark}</span>
    </span>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="kbd">{children}</kbd>;
}

export function Panel({ title, actions, children, className = "" }: {
  title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {(title || actions) && (
        <header className="panel-head">
          {title && <h2 className="panel-title">{title}</h2>}
          {actions && <div className="panel-actions">{actions}</div>}
        </header>
      )}
      <div className="panel-body">{children}</div>
    </section>
  );
}

export function Empty({ title, detail }: { title: string; detail?: ReactNode }) {
  return (
    <div className="empty" role="status">
      <div className="empty-title">{title}</div>
      {detail && <div className="empty-detail">{detail}</div>}
    </div>
  );
}

/** Explicitly unknown: shown, never hidden or guessed. */
export function Unknown({ what }: { what?: string }) {
  return <span className="unknown" title={what ? `${what} is not known` : "not known"}>unknown</span>;
}

export function relativeTime(iso: string | null | undefined, now: number = Date.now()): string | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const s = Math.round((now - t) / 1000);
  if (s < 0) return "just now";
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function Timestamp({ iso }: { iso: string | null | undefined }) {
  const rel = relativeTime(iso);
  if (!iso || !rel) return <Unknown what="time" />;
  return <time className="ts" dateTime={iso} title={iso}>{rel}</time>;
}

export function Mono({ children, title }: { children: ReactNode; title?: string }) {
  return <span className="mono" title={title}>{children}</span>;
}
