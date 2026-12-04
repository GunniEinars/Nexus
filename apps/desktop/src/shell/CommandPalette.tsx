// Command palette (Ctrl+K; SIGNAL_2.md §4): navigate, switch project, search tasks/runs, run owner commands.
// Consequential commands require a second Enter (or click) to confirm; nothing executes on a single keystroke.
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { CornerDownLeft, Search } from "lucide-react";

export interface PaletteItem {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon?: ReactNode;
  keywords?: string;
  /** Consequential: the first activation arms, the second runs. */
  confirm?: string;
  run: () => void;
}

export function matchScore(q: string, item: PaletteItem): number {
  if (!q) return 1;
  const hay = `${item.label} ${item.group} ${item.keywords ?? ""} ${item.hint ?? ""}`.toLowerCase();
  const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
  let score = 0;
  for (const t of terms) {
    const i = hay.indexOf(t);
    if (i < 0) return 0;
    score += i === 0 || hay[i - 1] === " " ? 3 : 1;
  }
  if (item.label.toLowerCase().startsWith(q.toLowerCase())) score += 5;
  return score;
}

export function CommandPalette({ open, onClose, items }: { open: boolean; onClose: () => void; items: PaletteItem[] }) {
  const [q, setQ] = useState("");
  const [idx, setIdx] = useState(0);
  const [armed, setArmed] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => { if (open) { setQ(""); setIdx(0); setArmed(null); setTimeout(() => input.current?.focus(), 0); } }, [open]);

  const results = useMemo(() => items
    .map((it) => ({ it, s: matchScore(q.trim(), it) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s)
    .slice(0, 60)
    .map((x) => x.it), [items, q]);
  const ordered = useMemo(() => {
    if (q.trim()) return results;
    const groups = Array.from(new Set(results.map((r) => r.group)));
    return groups.flatMap((g) => results.filter((r) => r.group === g));
  }, [results, q]);

  useEffect(() => { setIdx(0); setArmed(null); }, [q]);
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-idx="${idx}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [idx]);

  if (!open) return null;

  function activate(it: PaletteItem | undefined) {
    if (!it) return;
    if (it.confirm && armed !== it.id) { setArmed(it.id); return; }
    onClose();
    it.run();
  }

  let lastGroup = "";
  return (
    <div className="palette-layer" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="palette" role="dialog" aria-modal="true" aria-label="Command palette">
        <div className="palette-input">
          <Search size={17} aria-hidden />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search views, projects, tasks, runs and commands…"
                 aria-label="Search commands" role="combobox" aria-expanded="true" aria-controls="palette-list"
                 aria-activedescendant={ordered[idx] ? `pal-${ordered[idx].id}` : undefined}
                 onKeyDown={(e) => {
                   if (e.key === "ArrowDown") { setIdx((i) => Math.min(ordered.length - 1, i + 1)); setArmed(null); e.preventDefault(); }
                   else if (e.key === "ArrowUp") { setIdx((i) => Math.max(0, i - 1)); setArmed(null); e.preventDefault(); }
                   else if (e.key === "Enter") { activate(ordered[idx]); e.preventDefault(); }
                   else if (e.key === "Escape") { onClose(); e.preventDefault(); }
                 }} />
          <kbd className="kbd">Esc</kbd>
        </div>
        <div className="palette-list" id="palette-list" role="listbox" ref={list}>
          {!ordered.length && <div className="palette-empty">Nothing matches “{q}”.</div>}
          {ordered.map((it, i) => {
            const head = !q.trim() && it.group !== lastGroup ? (lastGroup = it.group) : null;
            const isArmed = armed === it.id;
            return (
              <div key={it.id}>
                {head && <div className="palette-group">{head}</div>}
                <div id={`pal-${it.id}`} role="option" aria-selected={i === idx} data-idx={i}
                     className={`palette-item ${i === idx ? "on" : ""} ${isArmed ? "armed" : ""}`}
                     onMouseMove={() => setIdx(i)} onClick={() => activate(it)}>
                  <span className="palette-icon">{it.icon}</span>
                  <span className="palette-label">{isArmed ? it.confirm : it.label}</span>
                  {q.trim() && <span className="palette-gname">{it.group}</span>}
                  {it.hint && !isArmed && <span className="palette-hint">{it.hint}</span>}
                  {isArmed && <span className="palette-hint warn">Enter to confirm</span>}
                  {i === idx && !isArmed && <CornerDownLeft size={13} aria-hidden className="palette-enter" />}
                </div>
              </div>
            );
          })}
        </div>
        <div className="palette-foot"><span><kbd className="kbd">↑</kbd><kbd className="kbd">↓</kbd> navigate</span>
          <span><kbd className="kbd">Enter</kbd> run</span><span>consequential commands ask for a second Enter</span></div>
      </div>
    </div>
  );
}
