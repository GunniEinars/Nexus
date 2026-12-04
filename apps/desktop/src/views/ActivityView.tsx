// Activity — a human-readable timeline of the team's work (SIGNAL_2.md §5, §2.2). Entries come from groupActivity /
// describeEvent; every entry expands to the raw events behind it (kind, seq, provenance, payload). Every field is
// untrusted display text (DECISIONS D23): it is rendered as text only, never parsed as markup.
// Long histories stay smooth: only the newest PAGE entries are rendered, with an explicit "show older" control.
import { useMemo, useState, type ReactElement } from "react";
import { ChevronRight, Search } from "lucide-react";
import type { DccEvent } from "../api/types";
import { describeEvent, groupActivity, type ActivityEntry, type Described } from "../activity/describe";
import { AgentMark, Empty, Mono } from "../design/primitives";
import "./ActivityView.css";

export interface ActivityFilter {
  family: string | null;
  taskId: string | null;
  actorRole: string | null;
  provenance: string | null;
}

/** Option value used by every select for "no restriction". */
const ALL = "all";
/** Option label/value for an event without a task id. A real task id is never this literal. */
const NO_TASK = "(no task)";
/** Entries rendered per page. */
export const PAGE = 200;
/** Raw events listed per expanded entry. */
const RAW_LIMIT = 50;

function familyOf(kind: string): string {
  const dot = kind.indexOf(".");
  return dot < 0 ? kind : kind.slice(0, dot);
}

/** Pure filter. Order and duplicate handling belong to the caller; this only selects matching events. */
export function filterEvents(events: DccEvent[], f: ActivityFilter): DccEvent[] {
  return events.filter((e) => {
    if (f.family !== null && familyOf(e.kind) !== f.family) return false;
    if (f.taskId !== null) {
      if (f.taskId === NO_TASK) {
        if (e.task_id !== null && e.task_id !== undefined) return false;
      } else if (e.task_id !== f.taskId) {
        return false;
      }
    }
    if (f.actorRole !== null && e.actor_role !== f.actorRole) return false;
    if (f.provenance !== null && e.provenance !== f.provenance) return false;
    return true;
  });
}

/** Half-open [start, endExclusive) of the rows to render for a fixed row height. */
export function visibleRange(
  count: number,
  scrollTop: number,
  height: number,
  rowHeight: number,
  overscan: number,
): [number, number] {
  if (count <= 0) return [0, 0];
  const safeRowHeight = rowHeight > 0 ? rowHeight : 1;
  const safeHeight = height > 0 ? height : 0;
  const top = Math.max(0, scrollTop);
  const first = Math.floor(top / safeRowHeight);
  const through = Math.ceil((top + safeHeight) / safeRowHeight);
  const start = Math.max(0, first - Math.max(0, overscan));
  const end = Math.min(count, through + Math.max(0, overscan));
  return [start, Math.max(start, end)];
}

function optionValues(values: (string | null)[]): string[] {
  const seen = new Set<string>();
  for (const v of values) if (v !== null) seen.add(v);
  return [...seen].sort();
}

export type Lens = "all" | "important" | "workers" | "principal" | "owner" | "errors";

const LENSES: { id: Lens; label: string; test: (d: Described) => boolean }[] = [
  { id: "all", label: "All", test: () => true },
  { id: "important", label: "Important", test: (d) => d.importance === "high" },
  { id: "workers", label: "Workers", test: (d) => d.actorRole === "worker" },
  { id: "principal", label: "Principal", test: (d) => d.actorRole === "principal" },
  { id: "owner", label: "Owner", test: (d) => d.actorRole === "owner" },
  { id: "errors", label: "Errors", test: (d) => d.tone === "rose" },
];

const fmt = (n: number) => n.toLocaleString("en-US");

function dayKey(iso: string): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "unknown";
  const d = new Date(t);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

function dayLabel(iso: string, now: number): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "Time unknown";
  const key = dayKey(iso);
  if (key === dayKey(new Date(now).toISOString())) return "Today";
  if (key === dayKey(new Date(now - 86_400_000).toISOString())) return "Yesterday";
  return new Date(t).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

function clock(iso: string): string | null {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function payloadText(payload: unknown): string {
  try {
    const s = JSON.stringify(payload ?? {}, null, 2);
    return s.length > 4000 ? `${s.slice(0, 4000)}\n… (truncated)` : s;
  } catch {
    return "payload not displayable";
  }
}

function RawEvent({ e }: { e: DccEvent }) {
  return (
    <li className="act-raw-item">
      <div className="act-raw-head">
        <Mono>#{e.seq}</Mono>
        <span className="mono act-raw-kind">{e.kind}</span>
        <span className="act-raw-chip">{e.provenance}</span>
        <span className="act-raw-meta">{e.actor_role}{e.model ? <> · <span className="mono">{e.model}</span></> : null}</span>
        <span className="act-raw-time mono" title={e.observed_at_utc}>{e.observed_at_utc}</span>
      </div>
      <pre className="act-raw-payload">{payloadText(e.payload)}</pre>
    </li>
  );
}

function Entry({ entry, open, onToggle }: { entry: ActivityEntry; open: boolean; onToggle: () => void }) {
  const first = entry.raw[0];
  const taskId = first.task_id;
  const time = clock(entry.at);
  const rawShown = entry.raw.slice(-RAW_LIMIT).reverse();
  return (
    <li className={`act-entry tone-${entry.tone} imp-${entry.importance}`}>
      <span className="act-rail" aria-hidden="true"><span className="act-node" /></span>
      <AgentMark role={entry.actorRole} id={entry.actorRole === "worker" ? taskId : null} size={26} />
      <div className="act-main">
        <button type="button" className="act-title" aria-expanded={open} onClick={onToggle}>
          <ChevronRight size={13} className="act-chev" aria-hidden="true" />
          <span>{entry.title}</span>
        </button>
        <div className="act-meta">
          {entry.detail && <span className="act-detail">{entry.detail}</span>}
          {taskId ? <span className="act-task mono">{taskId}</span> : null}
          {entry.count > 1 && <span className="act-count">{fmt(entry.count)} events</span>}
        </div>
        {open && (
          <div className="act-raw">
            <div className="act-raw-note">
              Raw {entry.count === 1 ? "event" : "events"} · untrusted text, shown verbatim
              {entry.raw.length > RAW_LIMIT ? ` · newest ${RAW_LIMIT} of ${fmt(entry.raw.length)}` : ""}
            </div>
            <ol className="act-raw-list" aria-label={`Raw events for ${entry.title}`}>
              {rawShown.map((e) => <RawEvent key={e.seq} e={e} />)}
            </ol>
          </div>
        )}
      </div>
      <span className="act-time" title={entry.at}>{time ?? "time unknown"}</span>
    </li>
  );
}

export function ActivityView({ events }: { events: DccEvent[] }) {
  const [filter, setFilter] = useState<ActivityFilter>({ family: null, taskId: null, actorRole: null, provenance: null });
  const [lens, setLens] = useState<Lens>("all");
  const [query, setQuery] = useState("");
  const [showLow, setShowLow] = useState(false);
  const [pages, setPages] = useState(1);
  const [open, setOpen] = useState<Set<string>>(() => new Set());

  // Oldest first, one event per seq. Duplicate seq values are collapsed deterministically (first occurrence wins).
  const ascending = useMemo(() => {
    const seen = new Set<number>();
    const unique: DccEvent[] = [];
    for (const e of [...events].sort((a, b) => a.seq - b.seq)) {
      if (seen.has(e.seq)) continue;
      seen.add(e.seq);
      unique.push(e);
    }
    return unique;
  }, [events]);
  const described = useMemo(() => new Map(ascending.map((e) => [e.seq, describeEvent(e)])), [ascending]);

  // Options come from all current events (not the filtered subset) so they stay stable while filtering.
  const families = useMemo(() => optionValues(ascending.map((e) => familyOf(e.kind))), [ascending]);
  const taskIds = useMemo(() => optionValues(ascending.map((e) => e.task_id ?? null)), [ascending]);
  const actorRoles = useMemo(() => optionValues(ascending.map((e) => e.actor_role)), [ascending]);
  const provenances = useMemo(() => optionValues(ascending.map((e) => e.provenance)), [ascending]);
  const hasNoTask = useMemo(() => ascending.some((e) => e.task_id === null || e.task_id === undefined), [ascending]);

  const refined = useMemo(() => filterEvents(ascending, filter), [ascending, filter]);
  const lensCounts = useMemo(() => {
    const c = new Map<Lens, number>();
    for (const l of LENSES) c.set(l.id, 0);
    for (const e of refined) {
      const d = described.get(e.seq) as Described;
      for (const l of LENSES) if (l.test(d)) c.set(l.id, (c.get(l.id) ?? 0) + 1);
    }
    return c;
  }, [refined, described]);
  const lensed = useMemo(() => {
    const test = LENSES.find((l) => l.id === lens)!.test;
    return lens === "all" ? refined : refined.filter((e) => test(described.get(e.seq) as Described));
  }, [refined, lens, described]);
  const hiddenLow = useMemo(
    () => (showLow ? 0 : lensed.filter((e) => (described.get(e.seq) as Described).importance === "low").length),
    [lensed, showLow, described],
  );
  const entries = useMemo(() => {
    const grouped = groupActivity(lensed, { includeLow: showLow, limit: Number.MAX_SAFE_INTEGER });
    const q = query.trim().toLowerCase();
    if (!q) return grouped;
    return grouped.filter((g) =>
      g.title.toLowerCase().includes(q) || (g.detail ?? "").toLowerCase().includes(q) ||
      g.raw.some((e) => e.kind.toLowerCase().includes(q) || (e.task_id ?? "").toLowerCase().includes(q)));
  }, [lensed, showLow, query]);
  const shownEvents = useMemo(() => entries.reduce((a, g) => a + g.raw.length, 0), [entries]);
  const visible = entries.slice(0, pages * PAGE);

  const reset = () => setPages(1);
  const change = (key: keyof ActivityFilter, value: string) => {
    setFilter((prev) => ({ ...prev, [key]: value === ALL ? null : value }));
    reset();
  };
  const clearAll = () => {
    setFilter({ family: null, taskId: null, actorRole: null, provenance: null });
    setLens("all");
    setQuery("");
    reset();
  };
  const toggle = (key: string) => setOpen((prev) => {
    const next = new Set(prev);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  });

  const now = Date.now();
  const rows: ReactElement[] = [];
  let lastDay: string | null = null;
  for (const entry of visible) {
    const key = dayKey(entry.at);
    if (key !== lastDay) {
      lastDay = key;
      rows.push(
        <li key={`day-${key}-${entry.key}`} role="presentation" className="act-day">
          <span className="act-day-label">{dayLabel(entry.at, now)}</span>
        </li>,
      );
    }
    rows.push(<Entry key={entry.key} entry={entry} open={open.has(entry.key)} onToggle={() => toggle(entry.key)} />);
  }

  return (
    <section className="activity2" aria-label="Activity view">
      <div className="act-toolbar card">
        <div className="act-toolbar-row">
          <div className="act-lenses" role="radiogroup" aria-label="Show">
            {LENSES.map((l) => (
              <button key={l.id} type="button" role="radio" aria-checked={lens === l.id}
                      className={`act-lens ${lens === l.id ? "on" : ""} lens-${l.id}`}
                      onClick={() => { setLens(l.id); reset(); }}>
                {l.label}<span className="act-lens-n">{fmt(lensCounts.get(l.id) ?? 0)}</span>
              </button>
            ))}
          </div>
          <label className="act-search">
            <Search size={14} aria-hidden="true" />
            <input type="search" aria-label="Search activity" placeholder="Search activity, kinds, tasks…" value={query}
                   onChange={(e) => { setQuery(e.target.value); reset(); }} />
          </label>
        </div>
        <div className="act-toolbar-row act-refine">
          <div role="group" aria-label="Activity filters" className="act-selects">
            <label>
              <span>Kind family</span>
              <select aria-label="Kind family" value={filter.family ?? ALL} onChange={(e) => change("family", e.target.value)}>
                <option value={ALL}>all</option>
                {families.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
            <label>
              <span>Task</span>
              <select aria-label="Task" value={filter.taskId ?? ALL} onChange={(e) => change("taskId", e.target.value)}>
                <option value={ALL}>all</option>
                {taskIds.map((t) => <option key={t} value={t}>{t}</option>)}
                {hasNoTask && <option value={NO_TASK}>{NO_TASK}</option>}
              </select>
            </label>
            <label>
              <span>Actor role</span>
              <select aria-label="Actor role" value={filter.actorRole ?? ALL} onChange={(e) => change("actorRole", e.target.value)}>
                <option value={ALL}>all</option>
                {actorRoles.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </label>
            <label>
              <span>Provenance</span>
              <select aria-label="Provenance" value={filter.provenance ?? ALL} onChange={(e) => change("provenance", e.target.value)}>
                <option value={ALL}>all</option>
                {provenances.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </label>
          </div>
          <label className="act-low">
            <input type="checkbox" checked={showLow} onChange={(e) => { setShowLow(e.target.checked); reset(); }} />
            <span>Show low-level steps</span>
          </label>
        </div>
      </div>

      <div className="act-status">
        <p aria-live="polite" className="act-count-line">{fmt(shownEvents)} of {fmt(ascending.length)} events</p>
        {hiddenLow > 0 && (
          <span className="act-hidden">{fmt(hiddenLow)} low-level {hiddenLow === 1 ? "step" : "steps"} hidden</span>
        )}
      </div>

      {ascending.length === 0 ? (
        <Empty title="No activity yet" detail="Events appear here as the principal, workers and owner act." />
      ) : entries.length === 0 ? (
        <div className="act-empty">
          <Empty title="Nothing matches these filters" detail="Widen the view or clear the filters to see more activity." />
          <button type="button" className="btn" onClick={clearAll}>Clear filters</button>
        </div>
      ) : (
        <div className="card act-timeline">
          <ol aria-label="Events" className="act-list">{rows}</ol>
          {entries.length > visible.length && (
            <div className="act-more">
              <button type="button" className="btn" onClick={() => setPages((p) => p + 1)}>
                Show {fmt(Math.min(PAGE, entries.length - visible.length))} older entries
              </button>
              <span className="muted">{fmt(entries.length - visible.length)} older not shown</span>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
