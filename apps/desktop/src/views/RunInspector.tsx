import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX, KeyboardEvent } from "react";
import { Clock, Hash, TriangleAlert, Wrench } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, DccEvent, EventContent, RunView } from "../api/types";
import { type ActivityEntry, groupActivity } from "../activity/describe";
import { agentIdentity } from "../design/agents";
import { AgentMark, Empty, Mono, Timestamp, Unknown } from "../design/primitives";
import { humanizeCost, humanizeTime, shortModel } from "../shell/humanize";
import { DiffView } from "../review/DiffView";
import { FileBrowser } from "../review/FileBrowser";
import { PreviewsPanel } from "./PreviewsPanel";
import "./RunInspector.css";

const UNKNOWN = "unknown";
const PAGE_SIZE = 500;
const MAX_PAGES = 20;

/** Shown for anything the run view does not know. Never replace with a guess. */
function fmt(v: unknown): string {
  return v === null || v === undefined || v === "" ? UNKNOWN : String(v);
}

/** Payload values are coerced to nothing: only an actual string is a string, only a finite number is numeric. */
function asString(v: unknown): string | null {
  return typeof v === "string" ? v : null;
}

function asNumber(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

const NO_COMPLETION = "no completion observed";

export interface ToolRow {
  callId: string;
  tool: string;
  startedSeq: number | null;
  startedAt: string | null;
  progressCount: number;
  lastElapsedS: number | null;
  status: string;
  durationMs: number | null;
  completedSeq: number | null;
}

/**
 * Group `tool.started` / `tool.progress` / `tool.completed` by `payload.call_id`, in seq order.
 * Completion-only calls still produce a row; a call without a completion is never reported as completed.
 * Payload values of the wrong type are treated as absent (a string `duration_ms` is not coerced).
 */
export function toolTimeline(events: DccEvent[]): ToolRow[] {
  const order: string[] = [];
  const rows = new Map<string, ToolRow>();
  const sorted = [...events].sort((a, b) => a.seq - b.seq);
  for (const e of sorted) {
    if (e.kind !== "tool.started" && e.kind !== "tool.progress" && e.kind !== "tool.completed") continue;
    const callId = asString(e.payload.call_id);
    if (callId === null || callId === "") continue;
    let row = rows.get(callId);
    if (!row) {
      row = {
        callId,
        tool: "",
        startedSeq: null,
        startedAt: null,
        progressCount: 0,
        lastElapsedS: null,
        status: NO_COMPLETION,
        durationMs: null,
        completedSeq: null,
      };
      rows.set(callId, row);
      order.push(callId);
    }
    const tool = asString(e.payload.tool);
    if (tool !== null && row.tool === "") row.tool = tool;
    if (e.kind === "tool.started") {
      if (row.startedSeq === null) {
        row.startedSeq = e.seq;
        row.startedAt = typeof e.observed_at_utc === "string" ? e.observed_at_utc : null;
      }
    } else if (e.kind === "tool.progress") {
      row.progressCount += 1;
      row.lastElapsedS = asNumber(e.payload.elapsed_s);
    } else {
      row.completedSeq = e.seq;
      row.status = asString(e.payload.status) ?? UNKNOWN;
      row.durationMs = asNumber(e.payload.duration_ms);
    }
  }
  return order.map((id) => rows.get(id) as ToolRow);
}

function hasOwn(record: Record<number, unknown>, key: number): boolean {
  return Object.prototype.hasOwnProperty.call(record, key);
}

/** Human duration from milliseconds; null when either end is missing or the order is impossible. */
export function runDuration(startIso: string | null, endIso: string | null): number | null {
  if (!startIso || !endIso) return null;
  const a = Date.parse(startIso), b = Date.parse(endIso);
  if (Number.isNaN(a) || Number.isNaN(b) || b < a) return null;
  return b - a;
}

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, "0")}s`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
}

function clock(iso: string | null | undefined): string {
  if (!iso) return UNKNOWN;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return UNKNOWN;
  return new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function shortSession(v: string | null): string | null {
  if (!v) return null;
  return v.length > 12 ? `${v.slice(0, 8)}…` : v;
}

/** The run's end state as recorded: never "succeeded" without an exit code of 0, never "running" as a fact. */
function runStatus(run: RunView): { label: string; tone: string } {
  if (!run.ended_utc) return { label: "No end recorded", tone: "blue" };
  if (run.exit_code === 0) return { label: "Ended · exit 0", tone: "emerald" };
  if (run.exit_code === null) return { label: "Ended · exit unknown", tone: "slate" };
  return { label: `Ended · exit ${run.exit_code}`, tone: "rose" };
}

type TabId = "timeline" | "tools" | "usage" | "raw" | "changes" | "files" | "previews";

/** Embedded without a command channel: notes can be drafted but not sent. */
const unavailableSubmit = (_kind: CommandKind, _args?: Record<string, unknown>): void => undefined;

function TimelineEntry({ entry }: { entry: ActivityEntry }) {
  const [open, setOpen] = useState(false);
  return (
    <li className={`feed-item ri-entry tone-${entry.tone} imp-${entry.importance}`}>
      <span className="feed-rail" aria-hidden><span className="feed-node" /></span>
      <div className="feed-main">
        <div className="ri-entry-title">
          <span>{entry.title}</span>
          {entry.count > 1 && <span className="ri-entry-count num">{entry.count} events</span>}
        </div>
        {entry.detail && <div className="feed-detail">{entry.detail}</div>}
        <details className="ri-evidence" onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
          <summary>Evidence · {entry.raw.length === 1 ? `seq ${entry.raw[0].seq}` : `${entry.raw.length} events`}</summary>
          {open && (
            <div className="feed-raw ri-raw">
              {entry.raw.slice(0, 200).map((e) => (
                <div key={e.seq} className="ri-raw-row">
                  <span className="mono">#{e.seq}</span> <span className="mono">{e.kind}</span>{" "}
                  <span className="muted">{e.provenance}</span>
                </div>
              ))}
              {entry.raw.length > 200 && <div className="muted">first 200 of {entry.raw.length}; all are listed under Raw events</div>}
            </div>
          )}
        </details>
      </div>
      <time className="feed-time" dateTime={entry.at} title={entry.at}>{clock(entry.at)}</time>
    </li>
  );
}
export function RunInspector(props: {
  bridge: Bridge; projectId: string; run: RunView;
  submit?: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
}): JSX.Element {
  const { bridge, projectId, run, submit } = props;
  const [events, setEvents] = useState<DccEvent[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [moreEvents, setMoreEvents] = useState(false);
  const [contents, setContents] = useState<Record<number, EventContent | null>>({});
  const [contentErrors, setContentErrors] = useState<Record<number, string>>({});
  const [pending, setPending] = useState<Record<number, boolean>>({});
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    setEvents(null);
    setError(null);
    setMoreEvents(false);
    setContents({});
    setContentErrors({});
    setPending({});
    let cancelled = false;
    (async () => {
      try {
        const collected: DccEvent[] = [];
        const seen = new Set<number>();
        let after = 0;
        let truncated = false;
        for (let page = 0; page < MAX_PAGES; page += 1) {
          const result = await bridge.events(projectId, after, PAGE_SIZE, undefined, run.run_id);
          if (cancelled) return;
          for (const e of result.events) {
            if (e.run_id !== run.run_id || seen.has(e.seq)) continue;
            seen.add(e.seq);
            collected.push(e);
          }
          // A short page is the end. A full page at the cap may have more behind it: say so, never truncate silently.
          if (result.events.length < PAGE_SIZE) break;
          if (page === MAX_PAGES - 1) {
            truncated = true;
            break;
          }
          if (result.next_after <= after) {
            // A malformed page would otherwise loop forever; report that more may exist instead of hiding it.
            truncated = true;
            break;
          }
          after = result.next_after;
        }
        if (cancelled) return;
        setEvents(collected);
        setMoreEvents(truncated);
      } catch (e) {
        if (!cancelled) setError(String(e));
      }
    })();
    return () => {
      cancelled = true;
      alive.current = false;
    };
  }, [bridge, projectId, run.run_id]);

  const toolRows = useMemo(() => toolTimeline(events ?? []), [events]);
  const usageRows = useMemo(() => (events ?? []).filter((e) => e.kind === "usage.observed"), [events]);
  const errorRows = useMemo(() => (events ?? []).filter((e) => e.kind === "error.provider"), [events]);
  const messages = useMemo(() => (events ?? []).filter((e) => e.kind === "message.final"), [events]);

  const loadContent = async (seq: number) => {
    if (hasOwn(contents, seq) || pending[seq]) return;
    setPending((prev) => ({ ...prev, [seq]: true }));
    try {
      const content = await bridge.content(projectId, seq);
      if (!alive.current) return;
      setContents((prev) => ({ ...prev, [seq]: content }));
    } catch (e) {
      if (alive.current) setContentErrors((prev) => ({ ...prev, [seq]: String(e) }));
    } finally {
      if (alive.current) {
        setPending((prev) => {
          const next = { ...prev };
          delete next[seq];
          return next;
        });
      }
    }
  };

  const [tab, setTab] = useState<TabId>("timeline");
  const timeline = useMemo(
    () => (events ? groupActivity(events, { limit: Math.max(1, events.length) }).reverse() : []),
    [events],
  );
  const maxDuration = useMemo(() => Math.max(0, ...toolRows.map((r) => r.durationMs ?? 0)), [toolRows]);

  const identity = agentIdentity(run.role, run.task_id);
  const status = runStatus(run);
  const duration = runDuration(run.started_utc, run.ended_utc);
  const session = shortSession(run.session_id);
  const tabs: { id: TabId; label: string; count?: number }[] = [
    { id: "timeline", label: "Timeline" },
    { id: "tools", label: "Tool calls", count: toolRows.length },
    { id: "usage", label: "Usage", count: usageRows.length },
    { id: "raw", label: "Raw events", count: events?.length },
    { id: "changes", label: "Changes" },
    ...(run.task_id ? [{ id: "files" as const, label: "Files" }, { id: "previews" as const, label: "Previews" }] : []),
  ];
  const needsRunEvents = tab === "timeline" || tab === "tools" || tab === "usage" || tab === "raw";
  const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = tabs.findIndex((t) => t.id === tab);
    // The established contract is kept by id: ArrowLeft on Timeline reaches Raw events, and ArrowRight from Raw
    // events reaches Changes. Files is appended after Changes, so ArrowRight from Changes reaches Files and
    // ArrowRight from the last tab wraps to Timeline. A wrap target by index would move when Files is added.
    const next = e.key === "ArrowLeft" && i === 0
      ? tabs.find((t) => t.id === "raw") ?? tabs[0]
      : tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    setTab(next.id);
    const el = (e.currentTarget as HTMLElement).querySelector<HTMLElement>(`[data-tab="${next.id}"]`);
    el?.focus();
  };

  return (
    <div className="run-inspector ri2">
      <section aria-label="Run" className="ri-header">
        <div className="ri-identity">
          <AgentMark role={run.role} id={run.task_id} size={44} />
          <div className="ri-id-text">
            <div className="ri-kicker">
              {fmt(run.role)} run{run.attempt != null && <> · attempt {run.attempt}</>}
            </div>
            <h2 className="ri-title">{identity.label}{run.task_id && run.role !== "worker" ? ` · ${run.task_id}` : ""}</h2>
            <div className="ri-sub">
              <span className="ri-model">
                {run.model ? <Mono title={run.model}>{shortModel(run.model)}</Mono> : <Unknown what="model" />}
                <span className="ri-prov">observed</span>
              </span>
              <span className="ri-sep" aria-hidden>·</span>
              <span>{run.provider ?? <Unknown what="provider" />}</span>
              <span className="ri-sep" aria-hidden>·</span>
              <span>session {session ? <Mono title={run.session_id ?? undefined}>{session}</Mono> : <Unknown what="session" />}</span>
            </div>
          </div>
          <span className={`state-chip tone-${status.tone} ri-status`}>{status.label}</span>
        </div>
        <dl className="ri-metrics">
          <div className="ri-metric">
            <dt><Clock size={13} aria-hidden /> Duration</dt>
            <dd>{duration !== null ? formatDuration(duration) : run.started_utc && !run.ended_utc ? <span className="ri-metric-soft">started <Timestamp iso={run.started_utc} /></span> : <Unknown what="duration" />}</dd>
          </div>
          <div className="ri-metric">
            <dt><Hash size={13} aria-hidden /> Exit code</dt>
            <dd className={run.exit_code != null && run.exit_code !== 0 ? "ri-bad" : undefined}>{fmt(run.exit_code)}</dd>
          </div>
          <div className="ri-metric">
            <dt><Wrench size={13} aria-hidden /> Tool calls</dt>
            <dd>{events === null ? "…" : toolRows.length}</dd>
          </div>
          <div className="ri-metric">
            <dt><TriangleAlert size={13} aria-hidden /> Errors</dt>
            <dd className={errorRows.length ? "ri-bad" : undefined}>{events === null ? "…" : errorRows.length}</dd>
          </div>
        </dl>
        <dl className="ri-facts">
          <dt>Run id</dt><dd><Mono>{fmt(run.run_id)}</Mono></dd>
          <dt>Task</dt><dd>{fmt(run.task_id)}</dd>
          <dt>Session id</dt><dd><Mono>{fmt(run.session_id)}</Mono></dd>
          <dt>Started</dt><dd><time dateTime={run.started_utc ?? undefined} title={run.started_utc ?? undefined}>{humanizeTime(run.started_utc)}</time></dd>
          <dt>Ended</dt><dd><time dateTime={run.ended_utc ?? undefined} title={run.ended_utc ?? undefined}>{humanizeTime(run.ended_utc)}</time></dd>
          <dt>Provider / model</dt><dd>{fmt(run.provider)} / <span title={run.model ?? undefined}>{shortModel(run.model)}</span></dd>
        </dl>
      </section>

      {error && <p role="alert" className="error">{error}</p>}
      {moreEvents && events !== null && (
        <p role="status" className="ri-truncated">showing first {events.length} events; more exist</p>
      )}
      {/* R21A: the tab bar renders as soon as the run header does, so a tab can be chosen while the run's events
          are still loading. Files and Previews do not depend on those events. */}
      <div className="ri-tabs" role="tablist" aria-label="Run evidence" onKeyDown={onTabKey}>
        {tabs.map((t) => (
          <button key={t.id} type="button" role="tab" id={`ri-tab-${t.id}`} data-tab={t.id} aria-selected={tab === t.id}
                  aria-controls={`ri-panel-${t.id}`} tabIndex={tab === t.id ? 0 : -1} className="ri-tab" onClick={() => setTab(t.id)}>
            {t.label}
            {events !== null && t.count !== undefined && <span className="ri-tab-count num">{t.count}</span>}
          </button>
        ))}
      </div>

      {needsRunEvents && events === null ? (
        !error && <p className="ri-loading"><span className="spinner" aria-hidden /> Loading run events…</p>
      ) : (
        <>
          {tab === "timeline" && (
            <div className="ri-panel ri-timeline-grid" role="tabpanel" id="ri-panel-timeline" aria-labelledby="ri-tab-timeline">
              <div className="card ri-timeline">
                <div className="card-head">
                  <div>
                    <div className="card-title">What happened</div>
                    <div className="card-sub">Derived from {events?.length ?? 0} recorded events; routine steps are grouped and every entry keeps its evidence.</div>
                  </div>
                </div>
                {timeline.length === 0 ? (
                  <div className="feed-empty"><Empty title="No events recorded for this run" /></div>
                ) : (
                  <ol className="feed ri-feed">
                    {timeline.map((entry) => <TimelineEntry key={entry.key} entry={entry} />)}
                  </ol>
                )}
              </div>

              <div className="ri-side">
                <section aria-label="Errors" className={`card ri-side-card${errorRows.length ? " has-errors" : ""}`}>
                  <div className="card-head"><h3 className="card-title">Errors</h3>
                    <span className={`count-chip ${errorRows.length ? "tone-rose" : "tone-slate"}`}>{errorRows.length}</span></div>
                  {errorRows.length === 0 ? (
                    <p className="ri-side-empty">none observed</p>
                  ) : (
                    <ul className="ri-errors">
                      {errorRows.map((e) => (
                        <li key={e.seq}>#{e.seq} {fmt(e.payload.category)}</li>
                      ))}
                    </ul>
                  )}
                </section>

                <section aria-label="Messages" className="card ri-side-card">
                  <div className="card-head"><h3 className="card-title">Messages</h3>
                    <span className="count-chip tone-slate">{messages.length}</span></div>
                  {messages.length === 0 ? (
                    <p className="ri-side-empty">No messages observed.</p>
                  ) : (
                    <ul className="ri-messages">
                      {messages.map((e) => (
                        <li key={e.seq}>
                          <div className="ri-msg-head">
                            <span>#{e.seq} · {fmt(e.payload.chars)} chars</span>
                            {e.has_content && (
                              <button
                                type="button"
                                className="btn ghost ri-msg-btn"
                                aria-label={`Show provider text for event ${e.seq}`}
                                disabled={pending[e.seq] === true}
                                onClick={() => void loadContent(e.seq)}
                              >
                                Show provider text
                              </button>
                            )}
                          </div>
                          {hasOwn(contents, e.seq) && (
                            contents[e.seq] === null ? (
                              <p className="muted">content unavailable</p>
                            ) : (
                              <div className="ri-untrusted">
                                <p className="ri-untrusted-label">untrusted provider output</p>
                                <pre>{contents[e.seq]?.text}</pre>
                              </div>
                            )
                          )}
                          {contentErrors[e.seq] && <p role="alert" className="error">{contentErrors[e.seq]}</p>}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            </div>
          )}

          {tab === "tools" && (
            <section aria-label="Tool timeline" className="card ri-panel" role="tabpanel" id="ri-panel-tools">
              <div className="card-head"><div>
                <h3 className="card-title">Tool calls</h3>
                <div className="card-sub">Grouped by call id from tool.started, tool.progress and tool.completed. A call without a completion is never shown as completed.</div>
              </div></div>
              {toolRows.length === 0 ? (
                <p className="ri-side-empty">No tool calls observed.</p>
              ) : (
                <div className="ri-table-wrap">
                  <table className="ri-table">
                    <thead>
                      <tr>
                        <th>Call</th><th>Tool</th><th>Started</th><th>Progress</th><th>Last elapsed (s)</th>
                        <th>Status</th><th>Duration (ms)</th><th>Completed</th>
                      </tr>
                    </thead>
                    <tbody>
                      {toolRows.map((row) => {
                        const tone = row.status === "completed" ? "emerald" : row.status === NO_COMPLETION ? "amber" : row.status === "error" ? "rose" : "slate";
                        return (
                          <tr key={row.callId}>
                            <td><Mono>{fmt(row.callId)}</Mono></td>
                            <td className="ri-strong">{fmt(row.tool)}</td>
                            <td>{row.startedSeq === null ? UNKNOWN : `#${row.startedSeq} ${clock(row.startedAt)}`}</td>
                            <td className="num">{row.progressCount}</td>
                            <td className="num">{fmt(row.lastElapsedS)}</td>
                            <td><span className={`state-chip tone-${tone}`}>{fmt(row.status)}</span></td>
                            <td>
                              <span className="ri-dur">
                                <span className="num">{fmt(row.durationMs)}</span>
                                {row.durationMs !== null && maxDuration > 0 && (
                                  <span className="ri-dur-bar" aria-hidden><span style={{ width: `${Math.max(2, (row.durationMs / maxDuration) * 100)}%` }} /></span>
                                )}
                              </span>
                            </td>
                            <td>{row.completedSeq === null ? UNKNOWN : `#${row.completedSeq}`}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {tab === "usage" && (
            <section aria-label="Usage" className="card ri-panel" role="tabpanel" id="ri-panel-usage">
              <div className="card-head"><div>
                <h3 className="card-title">Usage</h3>
                <div className="card-sub">One row per usage observation. Each cost keeps its own basis in plain words; different bases are never added together.</div>
              </div></div>
              {usageRows.length === 0 ? (
                <p className="ri-side-empty">No usage observed.</p>
              ) : (
                <div className="ri-table-wrap">
                  <table className="ri-table">
                    <thead>
                      <tr>
                        <th>Seq</th><th>Input</th><th>Output</th><th>Reasoning</th>
                        <th>Cache read</th><th>Cache write</th><th>Cost</th><th>Currency</th>
                      </tr>
                    </thead>
                    <tbody>
                      {usageRows.map((e) => (
                        <tr key={e.seq}>
                          <td><Mono>#{e.seq}</Mono></td>
                          <td className="num">{fmt(e.payload.input_tokens)}</td>
                          <td className="num">{fmt(e.payload.output_tokens)}</td>
                          <td className="num">{fmt(e.payload.reasoning_tokens)}</td>
                          <td className="num">{fmt(e.payload.cache_read_tokens)}</td>
                          <td className="num">{fmt(e.payload.cache_write_tokens)}</td>
                          <td><span className="ri-basis">{humanizeCost(asNumber(e.payload.cost), asString(e.payload.cost_basis))}</span></td>
                          <td>{fmt(e.payload.currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {tab === "raw" && (
            <section aria-label="Run events" className="card ri-panel" role="tabpanel" id="ri-panel-raw">
              <div className="card-head"><div>
                <h3 className="card-title">Raw events</h3>
                <div className="card-sub">Every recorded event of this run in sequence order, with its provenance.</div>
              </div></div>
              <ol className="events ri-events">
                {(events ?? []).map((e) => (
                  <li key={e.seq}>
                    <code>#{e.seq}</code>{" "}
                    <time className="ri-ev-time" dateTime={e.observed_at_utc} title={e.observed_at_utc}>{humanizeTime(e.observed_at_utc)}</time>{" "}
                    <b>{e.kind}</b>{" "}
                    <span className="muted">{e.provenance}</span>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {tab === "changes" && (
            <section aria-label="Changes" className="card ri-panel" role="tabpanel" id="ri-panel-changes"
                     aria-labelledby="ri-tab-changes">
              <div className="card-head"><div>
                <h3 className="card-title">Changes</h3>
                <div className="card-sub">The task branch against its base. Line notes are sent to the principal as one message.</div>
              </div></div>
              <div className="ri-changes">
                {run.task_id ? (
                  <DiffView bridge={bridge} projectId={projectId} taskId={run.task_id}
                            submit={submit ?? unavailableSubmit} sendingUnavailable={submit === undefined} />
                ) : (
                  <p className="ri-side-empty">This run has no task</p>
                )}
              </div>
            </section>
          )}

          {tab === "files" && run.task_id && (
            <section aria-label="Files" className="card ri-panel" role="tabpanel" id="ri-panel-files"
                     aria-labelledby="ri-tab-files">
              <div className="card-head"><div>
                <h3 className="card-title">Files</h3>
                <div className="card-sub">Committed files of this task&apos;s branch, or of its base before the task. Worktree changes are not shown.</div>
              </div></div>
              <div className="ri-files">
                <FileBrowser bridge={bridge} projectId={projectId} taskId={run.task_id} />
              </div>
            </section>
          )}

          {tab === "previews" && run.task_id && (
            <section aria-label="Previews" className="card ri-panel" role="tabpanel" id="ri-panel-previews"
                     aria-labelledby="ri-tab-previews">
              <div className="card-head"><div>
                <h3 className="card-title">Previews</h3>
                <div className="card-sub">Owner-declared application previews for this task, bound to loopback only. The URL is shown as text; it is never opened automatically.</div>
              </div></div>
              <PreviewsPanel bridge={bridge} projectId={projectId} taskId={run.task_id} />
            </section>
          )}
        </>
      )}
    </div>
  );
}
