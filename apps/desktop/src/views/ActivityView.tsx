// Activity view: newest-first event list with filters and fixed-row-height windowing.
// Every field shown here is untrusted display text (DECISIONS D23); payload/content is never rendered.
import { useMemo, useRef, useState } from "react";
import type { DccEvent } from "../api/types";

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

export function ActivityView({
  events,
  height = 480,
  rowHeight = 24,
  overscan = 10,
}: {
  events: DccEvent[];
  height?: number;
  rowHeight?: number;
  overscan?: number;
}) {
  const [filter, setFilter] = useState<ActivityFilter>({
    family: null,
    taskId: null,
    actorRole: null,
    provenance: null,
  });
  const [scrollTop, setScrollTop] = useState(0);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  // Newest first, one row per seq. Duplicate seq values are collapsed deterministically.
  const ordered = useMemo(() => {
    const sorted = [...events].sort((a, b) => b.seq - a.seq);
    const seen = new Set<number>();
    const unique: DccEvent[] = [];
    for (const e of sorted) {
      if (seen.has(e.seq)) continue;
      seen.add(e.seq);
      unique.push(e);
    }
    return unique;
  }, [events]);

  // Options come from all current events (not the filtered subset) so they stay stable while filtering.
  const families = useMemo(() => optionValues(ordered.map((e) => familyOf(e.kind))), [ordered]);
  const taskIds = useMemo(() => optionValues(ordered.map((e) => e.task_id ?? null)), [ordered]);
  const actorRoles = useMemo(() => optionValues(ordered.map((e) => e.actor_role)), [ordered]);
  const provenances = useMemo(() => optionValues(ordered.map((e) => e.provenance)), [ordered]);
  const hasNoTask = useMemo(
    () => ordered.some((e) => e.task_id === null || e.task_id === undefined),
    [ordered],
  );

  const filtered = useMemo(() => filterEvents(ordered, filter), [ordered, filter]);
  const [start, end] = useMemo(
    () => visibleRange(filtered.length, scrollTop, height, rowHeight, overscan),
    [filtered.length, scrollTop, height, rowHeight, overscan],
  );

  const change = (key: keyof ActivityFilter, value: string) => {
    setFilter((prev) => ({ ...prev, [key]: value === ALL ? null : value }));
    setScrollTop(0);
    if (scrollRef.current) scrollRef.current.scrollTop = 0;
  };

  return (
    <section aria-label="Activity view">
      <div role="group" aria-label="Activity filters">
        <label>
          Kind family
          <select
            aria-label="Kind family"
            value={filter.family ?? ALL}
            onChange={(e) => change("family", e.target.value)}
          >
            <option value={ALL}>all</option>
            {families.map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
        </label>
        <label>
          Task
          <select
            aria-label="Task"
            value={filter.taskId ?? ALL}
            onChange={(e) => change("taskId", e.target.value)}
          >
            <option value={ALL}>all</option>
            {taskIds.map((t) => <option key={t} value={t}>{t}</option>)}
            {hasNoTask && <option value={NO_TASK}>{NO_TASK}</option>}
          </select>
        </label>
        <label>
          Actor role
          <select
            aria-label="Actor role"
            value={filter.actorRole ?? ALL}
            onChange={(e) => change("actorRole", e.target.value)}
          >
            <option value={ALL}>all</option>
            {actorRoles.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </label>
        <label>
          Provenance
          <select
            aria-label="Provenance"
            value={filter.provenance ?? ALL}
            onChange={(e) => change("provenance", e.target.value)}
          >
            <option value={ALL}>all</option>
            {provenances.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </label>
      </div>
      <p aria-live="polite">{filtered.length} of {ordered.length} events</p>
      <div
        ref={scrollRef}
        role="list"
        aria-label="Events"
        onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
        style={{ height, overflowY: "auto", position: "relative" }}
      >
        <div style={{ height: filtered.length * rowHeight, position: "relative" }}>
          {filtered.slice(start, end).map((e, i) => (
            <div
              key={e.seq}
              role="listitem"
              style={{
                position: "absolute",
                top: (start + i) * rowHeight,
                left: 0,
                right: 0,
                height: rowHeight,
                overflow: "hidden",
              }}
            >
              <span>#{e.seq}</span>{" "}
              <span>{e.observed_at_utc}</span>{" "}
              <span>{e.kind}</span>{" "}
              <span>{e.task_id ?? "—"}</span>{" "}
              <span>{e.actor_role}</span>
              {e.model ? <> <span>{e.model}</span></> : null}{" "}
              <span>{e.provenance}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
