import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { DccEvent, EventContent, RunView } from "../api/types";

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

export function RunInspector(props: { bridge: Bridge; projectId: string; run: RunView }): JSX.Element {
  const { bridge, projectId, run } = props;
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

  return (
    <div className="run-inspector">
      <section aria-label="Run" className="run-header">
        <h2>Run details</h2>
        <dl>
          <dt>Run id</dt><dd>{fmt(run.run_id)}</dd>
          <dt>Task</dt><dd>{fmt(run.task_id)}</dd>
          <dt>Attempt</dt><dd>{fmt(run.attempt)}</dd>
          <dt>Role</dt><dd>{fmt(run.role)}</dd>
          <dt>Provider / model</dt><dd>{fmt(run.provider)} / {fmt(run.model)}</dd>
          <dt>Session id</dt><dd>{fmt(run.session_id)}</dd>
          <dt>Started</dt><dd>{fmt(run.started_utc)}</dd>
          <dt>Ended</dt><dd>{fmt(run.ended_utc)}</dd>
          <dt>Exit code</dt><dd>{fmt(run.exit_code)}</dd>
        </dl>
      </section>

      {error ? (
        <p role="alert" className="error">{error}</p>
      ) : events === null ? (
        <p>Loading run events…</p>
      ) : (
        <>
          <section aria-label="Tool timeline">
            <h2>Tool timeline</h2>
            {toolRows.length === 0 ? (
              <p>No tool calls observed.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>Call</th><th>Tool</th><th>Started</th><th>Progress</th><th>Last elapsed (s)</th>
                    <th>Status</th><th>Duration (ms)</th><th>Completed</th>
                  </tr>
                </thead>
                <tbody>
                  {toolRows.map((row) => (
                    <tr key={row.callId}>
                      <td>{fmt(row.callId)}</td>
                      <td>{fmt(row.tool)}</td>
                      <td>{row.startedSeq === null ? UNKNOWN : `#${row.startedSeq} ${fmt(row.startedAt)}`}</td>
                      <td>{row.progressCount}</td>
                      <td>{fmt(row.lastElapsedS)}</td>
                      <td>{fmt(row.status)}</td>
                      <td>{fmt(row.durationMs)}</td>
                      <td>{row.completedSeq === null ? UNKNOWN : `#${row.completedSeq}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section aria-label="Usage">
            <h2>Usage</h2>
            {usageRows.length === 0 ? (
              <p>No usage observed.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>Seq</th><th>Cost basis</th><th>Input</th><th>Output</th><th>Reasoning</th>
                    <th>Cache read</th><th>Cache write</th><th>Cost</th><th>Currency</th>
                  </tr>
                </thead>
                <tbody>
                  {usageRows.map((e) => (
                    <tr key={e.seq}>
                      <td>#{e.seq}</td>
                      <td>{fmt(e.payload.cost_basis)}</td>
                      <td>{fmt(e.payload.input_tokens)}</td>
                      <td>{fmt(e.payload.output_tokens)}</td>
                      <td>{fmt(e.payload.reasoning_tokens)}</td>
                      <td>{fmt(e.payload.cache_read_tokens)}</td>
                      <td>{fmt(e.payload.cache_write_tokens)}</td>
                      <td>{fmt(e.payload.cost)}</td>
                      <td>{fmt(e.payload.currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section aria-label="Errors">
            <h2>Errors</h2>
            {errorRows.length === 0 ? (
              <p>none observed</p>
            ) : (
              <ul>
                {errorRows.map((e) => (
                  <li key={e.seq}>#{e.seq} {fmt(e.payload.category)}</li>
                ))}
              </ul>
            )}
          </section>

          <section aria-label="Messages">
            <h2>Messages</h2>
            {messages.length === 0 ? (
              <p>No messages observed.</p>
            ) : (
              <ul>
                {messages.map((e) => (
                  <li key={e.seq}>
                    <span>#{e.seq} · {fmt(e.payload.chars)} chars</span>
                    {e.has_content && (
                      <button
                        type="button"
                        aria-label={`Show provider text for event ${e.seq}`}
                        disabled={pending[e.seq] === true}
                        onClick={() => void loadContent(e.seq)}
                      >
                        Show provider text
                      </button>
                    )}
                    {hasOwn(contents, e.seq) && (
                      contents[e.seq] === null ? (
                        <p>content unavailable</p>
                      ) : (
                        <div>
                          <p>untrusted provider output</p>
                          <pre>{contents[e.seq]?.text}</pre>
                        </div>
                      )
                    )}
                    {contentErrors[e.seq] && <p role="alert">{contentErrors[e.seq]}</p>}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-label="Run events">
            <h2>Run events</h2>
            {moreEvents && (
              <p role="status">showing first {events.length} events; more exist</p>
            )}
            <ol className="events">
              {events.map((e) => (
                <li key={e.seq}>
                  <code>#{e.seq}</code> {e.observed_at_utc} <b>{e.kind}</b>{" "}
                  <span className="muted">{e.provenance}</span>
                </li>
              ))}
            </ol>
          </section>
        </>
      )}
    </div>
  );
}
