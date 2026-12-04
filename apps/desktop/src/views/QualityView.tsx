// Quality view (R5 Q3): absolute, evidence-traceable figures only.
//
// Every panel is computed from the retained events by the pure functions in quality.ts. There are no
// percentages, rates, averages or estimates: a number either traces to recorded events or is not shown.
// Data DCC does not record (test pass rates) is an explicit empty state, never a fabricated figure.
import { useState } from "react";
import type { DccEvent, Snapshot } from "../api/types";
import { Empty, Mono, Panel } from "../design/primitives";
import { corrections, failures, mergesPerDay, runOutcomes, type Figure } from "./quality";
import "./QualityView.css";

/** Format a count for display. Grouping only; the underlying value stays the absolute count. */
function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}

/** `YYYY-MM-DD HH:mm` in UTC, or null when the timestamp is not valid. */
function utcMinute(iso: string | null): string | null {
  if (iso === null) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return new Date(t).toISOString().slice(0, 16).replace("T", " ");
}

/** Human-readable UTC range from the figure's observed timestamps. */
export function timeRange(from: string | null, to: string | null): string {
  const a = utcMinute(from);
  const b = utcMinute(to);
  if (a === null && b === null) return "time unknown";
  if (a !== null && b !== null) {
    if (a === b) return `${a} UTC`;
    if (a.slice(0, 10) === b.slice(0, 10)) return `${a}–${b.slice(11)} UTC`;
    return `${a}–${b} UTC`;
  }
  return `${(a ?? b) as string} UTC`;
}

/** `12–310` (or `12` for one event) from the figure's contributing seqs. */
export function seqRange(seqs: number[]): string {
  if (seqs.length === 0) return "no seq";
  const first = seqs[0];
  const last = seqs[seqs.length - 1];
  return first === last ? `seq ${first}` : `seq ${first}–${last}`;
}

function sourceText(figure: Figure<unknown>, qualifier: string, retained: number): string {
  const kinds = figure.sourceKinds.join(", ");
  const eventWord = figure.eventCount === 1 ? "event" : "events";
  const subject =
    figure.sourceKinds.length === 1
      ? `${formatCount(figure.eventCount)} ${kinds} ${eventWord}${qualifier}`
      : `${formatCount(figure.eventCount)} ${eventWord} of kinds ${kinds}${qualifier}`;
  return `Source: ${subject}, ${seqRange(figure.seqs)}, ${timeRange(figure.from, figure.to)}, from the ${formatCount(
    retained,
  )} events retained in this view.`;
}

interface BarRow {
  label: string;
  count: number;
}

function BarChart({ title, tone, rows }: { title: string; tone: string; rows: BarRow[] }) {
  const max = Math.max(...rows.map((r) => r.count), 1);
  const alternative = `${title}: ${rows.map((r) => `${r.label}: ${formatCount(r.count)}`).join("; ")}`;
  return (
    <div className="q-chart" role="img" aria-label={alternative}>
      {rows.map((row) => (
        <div className="q-row" key={row.label}>
          <span className="q-label" title={row.label}>{row.label}</span>
          <span className="q-track">
            <svg viewBox="0 0 100 10" width="100%" height="100%" aria-hidden="true" focusable="false">
              <rect
                x="0"
                y="0"
                width={Math.max((row.count / max) * 100, 2)}
                height="10"
                rx="2"
                fill={`var(--${tone})`}
              />
            </svg>
          </span>
          <span className="q-count">{formatCount(row.count)}</span>
        </div>
      ))}
    </div>
  );
}

function FigurePanel({
  title,
  emptyTitle,
  figure,
  tone,
  qualifier,
  rows,
  retained,
}: {
  title: string;
  emptyTitle: string;
  figure: Figure<unknown>;
  tone: string;
  qualifier: string;
  rows: BarRow[];
  retained: number;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Panel title={title} className="q-panel">
      {rows.length === 0 ? (
        <Empty title={emptyTitle} />
      ) : (
        <>
          <BarChart title={title} tone={tone} rows={rows} />
          <p className="q-source">{sourceText(figure, qualifier, retained)}</p>
          <button
            type="button"
            className="btn ghost q-toggle"
            aria-expanded={open}
            onClick={() => setOpen((value) => !value)}
          >
            {open ? "Hide events" : "Show events"}
          </button>
          {open && (
            <ol className="q-seqs" aria-label={`Contributing events for ${title}`}>
              {figure.seqs.map((seq) => (
                <li key={seq}><Mono>#{seq}</Mono></li>
              ))}
            </ol>
          )}
        </>
      )}
    </Panel>
  );
}

/**
 * Quality view. `events` is the retained live buffer (up to 10 000 events); `snapshot` is accepted for
 * parity with the shell's view contract but not needed for any figure — every figure is event-derived.
 */
export function QualityView({ events }: { events: DccEvent[]; snapshot?: Snapshot }) {
  const merges = mergesPerDay(events);
  const reviews = corrections(events);
  const outcomes = runOutcomes(events);
  const failureCounts = failures(events);

  return (
    <div className="quality">
      <FigurePanel
        title="Merges per day"
        emptyTitle="No merges in the retained events"
        figure={merges}
        tone="emerald"
        qualifier=" (to MERGED)"
        rows={merges.rows.map((row) => ({ label: row.day, count: row.count }))}
        retained={events.length}
      />
      <FigurePanel
        title="Corrections after review"
        emptyTitle="No corrections after review in the retained events"
        figure={reviews}
        tone="amber"
        qualifier=" (CONTINUE after review)"
        rows={reviews.rows.map((row) => ({ label: row.taskId, count: row.count }))}
        retained={events.length}
      />
      <FigurePanel
        title="Run outcomes"
        emptyTitle="No completed runs in the retained events"
        figure={outcomes}
        tone="cyan"
        qualifier=""
        rows={outcomes.rows.map((row) => ({
          label: `${row.exitCode} · ${row.endedBy}`,
          count: row.count,
        }))}
        retained={events.length}
      />
      <FigurePanel
        title="Failures"
        emptyTitle="No failures in the retained events"
        figure={failureCounts}
        tone="rose"
        qualifier=""
        rows={failureCounts.rows.map((row) => ({ label: row.kind, count: row.count }))}
        retained={events.length}
      />
      <Panel title="Test results" className="q-panel">
        <Empty
          title="No test receipts recorded yet"
          detail="DCC shows test results only when a test.result event has been recorded."
        />
      </Panel>
    </div>
  );
}
