// Quality — "Engineering intelligence" (SIGNAL_2.md §6 Quality; R5 Q3 honesty rules unchanged).
//
// Every figure is computed from the retained events (or the snapshot) by the pure functions in quality.ts. There are
// no percentages, rates, averages or estimates: a number either traces to recorded events or is not shown. Each
// event-derived figure keeps a small "Source:" footer with its kinds, seqs and time range, and can drill down to the
// contributing event seqs. Data DCC does not record is an explicit empty state, never a fabricated figure.
import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import {
  BadgeCheck, CheckCircle2, CircleAlert, FlaskConical, GitMerge, PieChart, RotateCcw, ShieldCheck, Timer, TrendingUp,
} from "lucide-react";
import type { DccEvent, Snapshot } from "../api/types";
import { Empty, Mono, Timestamp, Unknown } from "../design/primitives";
import { humanizeKind } from "../shell/humanize";
import { Donut, Sparkline } from "./MissionControl";
import {
  cancellations, classifyTestReceipts, corrections, failuresWithReceipts, integration, runDurations, runOutcomes,
  testReceipts, throughput, type Figure, type TestReceipt, type TestReceiptCounts, type Throughput,
} from "./quality";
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

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const iso = (ms: number) => new Date(ms).toISOString();
const dayLabel = (ms: number) => { const d = new Date(ms); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`; };
const hourLabel = (ms: number) => iso(ms).slice(11, 16);

function duration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
}

// ---------- building blocks ----------

function Card({ title, sub, icon, tone, className = "", actions, children, footer }: {
  title: string; sub?: ReactNode; icon: ReactNode; tone: string; className?: string; actions?: ReactNode;
  children: ReactNode; footer?: ReactNode;
}) {
  return (
    <section className={`card qi-card ${className}`}>
      <header className="card-head">
        <div className="qi-head">
          <span className={`qi-icon tone-${tone}`} aria-hidden="true">{icon}</span>
          <div className="qi-head-text">
            <h2 className="card-title">{title}</h2>
            {sub && <p className="card-sub">{sub}</p>}
          </div>
        </div>
        {actions && <div className="qi-actions">{actions}</div>}
      </header>
      <div className="qi-body">{children}</div>
      {footer}
    </section>
  );
}

/** Small provenance footer: the exact source line plus a drill-down to the contributing event seqs. */
function SourceFooter({ title, figure, qualifier, retained }: {
  title: string; figure: Figure<unknown>; qualifier: string; retained: number;
}) {
  const [open, setOpen] = useState(false);
  return (
    <footer className="qi-source">
      <div className="qi-source-row">
        <p className="qi-source-text">{sourceText(figure, qualifier, retained)}</p>
        <button type="button" className="btn ghost qi-toggle" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
          {open ? "Hide events" : "Show events"}
        </button>
      </div>
      {open && (
        <ol className="qi-seqs" aria-label={`Contributing events for ${title}`}>
          {figure.seqs.map((seq) => <li key={seq}><Mono>#{seq}</Mono></li>)}
        </ol>
      )}
    </footer>
  );
}

function Kpi({ tone, icon, label, value, suffix, sub, viz }: {
  tone: string; icon: ReactNode; label: string; value: string; suffix?: string; sub: ReactNode; viz?: ReactNode;
}) {
  return (
    <div className={`kpi tone-${tone}`}>
      <div className="kpi-head">
        <span className="kpi-icon" aria-hidden="true">{icon}</span>
        <span className="kpi-label">{label}</span>
      </div>
      <div className="kpi-value">{value}{suffix && <span className="kpi-suffix">{suffix}</span>}</div>
      <div className="kpi-sub" title={typeof sub === "string" ? sub : undefined}>{sub}</div>
      {viz && <div className="kpi-viz">{viz}</div>}
    </div>
  );
}

interface BarRow { label: string; count: number; title?: string }

/** Horizontal bar list; the whole list is one image with a text alternative listing every value. */
function BarList({ title, tone, rows }: { title: string; tone: string; rows: BarRow[] }) {
  const max = Math.max(...rows.map((r) => r.count), 1);
  const alternative = `${title}: ${rows.map((r) => `${r.label}: ${formatCount(r.count)}`).join("; ")}`;
  return (
    <div className={`qi-bars tone-${tone}`} role="img" aria-label={alternative}>
      {rows.map((row) => (
        <div className="qi-bar-row" key={row.label} title={row.title ?? row.label}>
          <span className="qi-bar-label">{row.label}</span>
          <span className="qi-bar-track"><span className="qi-bar-fill" style={{ width: `${Math.max((row.count / max) * 100, 3)}%` }} /></span>
          <span className="qi-bar-count">{formatCount(row.count)}</span>
        </div>
      ))}
    </div>
  );
}

// ---------- integration throughput (area chart) ----------

const W = 720, H = 220, ML = 34, MR = 14, MT = 16, MB = 30;

function niceMax(n: number): number {
  if (n <= 4) return Math.max(1, n);
  const step = n <= 10 ? 2 : n <= 25 ? 5 : n <= 50 ? 10 : Math.pow(10, Math.floor(Math.log10(n)));
  return Math.ceil(n / step) * step;
}

function bucketRange(start: number, end: number): string {
  return timeRange(iso(start), iso(end));
}

function ThroughputChart({ data }: { data: Throughput }) {
  const { buckets, bucketMs } = data;
  const [hover, setHover] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const n = buckets.length;
  const yMax = niceMax(Math.max(...buckets.map((b) => b.count)));
  const pw = W - ML - MR, ph = H - MT - MB;
  const x = (i: number) => ML + (n === 1 ? pw / 2 : (i / (n - 1)) * pw);
  const y = (v: number) => MT + ph - (v / yMax) * ph;
  const line = buckets.map((b, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(b.count).toFixed(1)}`).join(" ");
  const area = n > 1 ? `${line} L${x(n - 1).toFixed(1)} ${MT + ph} L${x(0).toFixed(1)} ${MT + ph} Z` : "";
  const yTicks = [...new Set([0, Math.round(yMax / 2), yMax])];
  const xCount = Math.min(n, 6);
  const xTicks = n <= 1 ? [0] : [...new Set(Array.from({ length: xCount }, (_, k) => Math.round((k * (n - 1)) / Math.max(1, xCount - 1))))];
  const daily = bucketMs >= 86_400_000;
  const xLabel = (i: number) => {
    const s = buckets[i].start;
    const prev = xTicks[xTicks.indexOf(i) - 1];
    if (daily) return dayLabel(s);
    return prev === undefined || dayLabel(buckets[prev].start) !== dayLabel(s) ? `${dayLabel(s)} ${hourLabel(s)}` : hourLabel(s);
  };
  const pick = (clientX: number) => {
    const el = svgRef.current;
    if (!el || n === 0) return;
    const r = el.getBoundingClientRect();
    if (r.width <= 0) return;
    const vx = ((clientX - r.left) / r.width) * W;
    const i = n === 1 ? 0 : Math.round(((vx - ML) / pw) * (n - 1));
    setHover(Math.max(0, Math.min(n - 1, i)));
  };
  const onKey = (e: KeyboardEvent) => {
    const cur = hover ?? n - 1;
    const next = e.key === "ArrowLeft" ? cur - 1 : e.key === "ArrowRight" ? cur + 1 : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : null;
    if (next === null) return;
    e.preventDefault();
    setHover(Math.max(0, Math.min(n - 1, next)));
  };
  const h = hover === null ? null : buckets[hover];
  const tipLeft = hover === null ? 0 : (x(hover) / W) * 100;
  return (
    <div className="qi-area-wrap">
      <svg ref={svgRef} className="qi-area" viewBox={`0 0 ${W} ${H}`} aria-hidden="true" focusable="false"
           onPointerMove={(e: PointerEvent<SVGSVGElement>) => pick(e.clientX)} onPointerLeave={() => setHover(null)}>
        <defs>
          <linearGradient id="q-throughput-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: "var(--emerald)", stopOpacity: 0.32 }} />
            <stop offset="1" style={{ stopColor: "var(--emerald)", stopOpacity: 0 }} />
          </linearGradient>
        </defs>
        {yTicks.map((v) => (
          <g key={v}>
            <line x1={ML} x2={W - MR} y1={y(v)} y2={y(v)} className={v === 0 ? "qi-axis" : "qi-gridline"} />
            <text x={ML - 8} y={y(v) + 4} textAnchor="end" className="qi-tick">{v}</text>
          </g>
        ))}
        {xTicks.map((i) => (
          <text key={i} x={x(i)} y={H - 8} textAnchor={n === 1 ? "middle" : i === 0 ? "start" : i === n - 1 ? "end" : "middle"}
                className="qi-tick">{xLabel(i)}</text>
        ))}
        {n > 1 && <path d={area} fill="url(#q-throughput-fill)" />}
        {n > 1 && <path d={line} className="qi-line" />}
        {n === 1 && <rect x={x(0) - 10} y={y(buckets[0].count)} width="20" height={MT + ph - y(buckets[0].count)} rx="4" className="qi-single" />}
        {buckets.map((b, i) => b.count > 0 && (
          <circle key={b.start} cx={x(i)} cy={y(b.count)} r={hover === i ? 5 : 3} className="qi-point" />
        ))}
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={MT} y2={MT + ph} className="qi-cross" />}
        <rect x={ML} y={MT} width={pw} height={ph} fill="transparent" />
      </svg>
      <div className="qi-area-focus" tabIndex={0} aria-label="Integration throughput chart: use the arrow keys to read each interval"
           onKeyDown={onKey} onFocus={() => setHover((v) => v ?? n - 1)} onBlur={() => setHover(null)} />
      {h && (
        <div className={`qi-tip ${tipLeft > 70 ? "left" : ""}`} style={{ left: `${tipLeft}%` }} role="status">
          <b>{formatCount(h.count)} {h.count === 1 ? "integration" : "integrations"}</b>
          <span>{bucketRange(h.start, h.end)}</span>
        </div>
      )}
    </div>
  );
}

function ThroughputCard({ data, retained }: { data: Throughput; retained: number }) {
  const [view, setView] = useState<"chart" | "table">("chart");
  const { figure, buckets, bucketMs } = data;
  const per = bucketMs >= 7 * 86_400_000 ? "week" : bucketMs >= 86_400_000 ? "day" : bucketMs >= 3_600_000
    ? (bucketMs === 3_600_000 ? "hour" : `${bucketMs / 3_600_000} hours`) : "15 minutes";
  const title = "Integration throughput";
  const alternative = `${title}: ${figure.rows.map((r) => `${r.day}: ${formatCount(r.count)}`).join("; ")}`;
  const empty = figure.rows.length === 0;
  return (
    <Card className="span-2" title={title} tone="emerald" icon={<TrendingUp size={16} />}
          sub={empty ? "Tasks integrated into the base branch over time"
            : `Integrations per ${per} · ${bucketRange(buckets[0].start, buckets[buckets.length - 1].end)}`}
          actions={!empty && (
            <div className="qi-seg" role="radiogroup" aria-label="Throughput view">
              {(["chart", "table"] as const).map((v) => (
                <button key={v} type="button" role="radio" aria-checked={view === v} className={view === v ? "on" : ""}
                        onClick={() => setView(v)}>{v === "chart" ? "Chart" : "Table"}</button>
              ))}
            </div>
          )}
          footer={!empty && <SourceFooter title={title} figure={figure} qualifier=" (to MERGED)" retained={retained} />}>
      {empty ? (
        <Empty title="No merges in the retained events"
               detail="The chart fills in as the principal integrates reviewed work into the base branch." />
      ) : (
        <div role="img" aria-label={alternative}>
          {view === "chart" ? <ThroughputChart data={data} /> : (
            <table className="qi-table" aria-hidden="true">
              <thead><tr><th>Interval (UTC)</th><th className="num">Integrations</th></tr></thead>
              <tbody>
                {buckets.filter((b) => b.count > 0).map((b) => (
                  <tr key={b.start}><td>{bucketRange(b.start, b.end)}</td><td className="num">{formatCount(b.count)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </Card>
  );
}

// ---------- run outcomes ----------

type OutcomeClass = "clean" | "failed" | "cancelled" | "unknown";
const OUTCOME: Record<OutcomeClass, { label: string; tone: string }> = {
  clean: { label: "Exited cleanly", tone: "emerald" },
  failed: { label: "Failed or stopped", tone: "rose" },
  cancelled: { label: "Cancelled", tone: "slate" },
  unknown: { label: "Exit unknown", tone: "faint" },
};

function classify(exitCode: string, endedBy: string): OutcomeClass {
  if (endedBy.startsWith("cancelled")) return "cancelled";
  if (endedBy === "not stated") return exitCode === "0" ? "clean" : exitCode === "unknown" ? "unknown" : "failed";
  return "failed";
}

function OutcomesCard({ events, retained }: { events: DccEvent[]; retained: number }) {
  const figure = useMemo(() => runOutcomes(events), [events]);
  const title = "Run outcomes";
  const rows = figure.rows.map((r) => ({ ...r, cls: classify(r.exitCode, r.endedBy), label: `exit ${r.exitCode} · ${r.endedBy}` }));
  const total = rows.reduce((a, r) => a + r.count, 0);
  const parts = (Object.keys(OUTCOME) as OutcomeClass[])
    .map((cls) => ({ tone: OUTCOME[cls].tone, label: OUTCOME[cls].label, n: rows.filter((r) => r.cls === cls).reduce((a, r) => a + r.count, 0) }))
    .filter((p) => p.n > 0);
  const alternative = `${title}: ${rows.map((r) => `${r.label}: ${formatCount(r.count)}`).join("; ")}`;
  return (
    <Card title={title} tone="cyan" icon={<PieChart size={16} />} sub="How worker runs ended, by exit code and recorded cause"
          footer={rows.length > 0 && <SourceFooter title={title} figure={figure} qualifier="" retained={retained} />}>
      {rows.length === 0 ? <Empty title="No completed runs in the retained events" detail="Outcomes appear when a worker run ends." /> : (
        <div className="qi-outcomes" role="img" aria-label={alternative}>
          <div className="qi-donut" aria-hidden="true">
            <Donut parts={parts} size={128} center={formatCount(total)} sub={total === 1 ? "run" : "runs"} />
          </div>
          <ul className="qi-legend" aria-hidden="true">
            {rows.map((r) => (
              <li key={r.label} className={`tone-${OUTCOME[r.cls].tone}`}>
                <span className="legend-dot" />
                <span className="qi-legend-text"><span className="qi-legend-main">{OUTCOME[r.cls].label}</span>
                  <span className="qi-legend-sub">{r.label}</span></span>
                <b>{formatCount(r.count)}</b>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

// ---------- test receipts ----------

function receiptCounts(r: TestReceipt): string {
  const parts: string[] = [];
  if (r.passed !== null) parts.push(`${formatCount(r.passed)} passed`);
  if (r.failed !== null && r.failed > 0) parts.push(`${formatCount(r.failed)} failed`);
  if (r.errors !== null && r.errors > 0) parts.push(`${formatCount(r.errors)} errors`);
  if (r.skipped !== null && r.skipped > 0) parts.push(`${formatCount(r.skipped)} skipped`);
  if (parts.length === 0) return r.exitCode === null ? "no counts recorded" : `exit ${r.exitCode}`;
  return parts.join(" · ");
}

const RESULT_TONE = { passed: "emerald", failed: "rose", unknown: "slate" } as const;
const RESULT_LABEL = { passed: "Passed", failed: "Failed", unknown: "Unknown" } as const;

function ReceiptsCard({ events, retained, counts }: {
  events: DccEvent[]; retained: number; counts: TestReceiptCounts;
}) {
  const figure = useMemo(() => testReceipts(events), [events]);
  const [all, setAll] = useState(false);
  const title = "Test results";
  const rows = figure.rows;
  const verified = rows.filter((r) => r.verified).length;
  const shown = all ? rows : rows.slice(0, 8);
  return (
    <Card className="span-2" title={title} tone="blue" icon={<FlaskConical size={16} />}
          sub="Test receipts: what workers reported and what the principal verified"
          footer={rows.length > 0 && <SourceFooter title={title} figure={figure} qualifier="" retained={retained} />}>
      {rows.length === 0 ? (
        <Empty title="No test receipts recorded yet"
               detail="NEXUS shows test results only when a test.result event has been recorded." />
      ) : (
        <>
          <div className="qi-receipt-summary">
            <span className="state-chip tone-emerald">{formatCount(counts.passed)} passed</span>
            <span className="state-chip tone-rose">{formatCount(counts.failed)} failed</span>
            <span className="state-chip tone-slate">{formatCount(counts.unknown)} unknown</span>
            <span className="qi-receipt-prov">
              <span>{formatCount(rows.length - verified)} worker-reported</span>
              <span aria-hidden="true">·</span>
              <span>{formatCount(verified)} principal-verified</span>
            </span>
          </div>
          <div className="qi-table-wrap">
            <table className="qi-table">
              <thead><tr><th>Result</th><th>Task</th><th>Command</th><th>Counts</th><th>Provenance</th><th>When</th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.seq}>
                    <td><span className={`state-chip tone-${RESULT_TONE[r.result]}`}>{RESULT_LABEL[r.result]}</span></td>
                    <td><Mono>{r.taskId}</Mono></td>
                    <td className="qi-cmd"><span className="mono" title={r.command}>{r.command}</span></td>
                    <td className="num">{receiptCounts(r)}</td>
                    <td>{r.verified
                      ? <span className="qi-prov tone-emerald"><BadgeCheck size={13} aria-hidden="true" />Principal-verified</span>
                      : <span className="qi-prov tone-slate">Worker-reported</span>}</td>
                    <td><Timestamp iso={r.at} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > 8 && (
            <button type="button" className="btn ghost qi-more" onClick={() => setAll((v) => !v)}>
              {all ? "Show fewer" : `Show all ${formatCount(rows.length)} receipts`}
            </button>
          )}
        </>
      )}
    </Card>
  );
}

// ---------- run durations ----------

function DurationsCard({ snapshot }: { snapshot?: Snapshot }) {
  const data = useMemo(() => (snapshot ? runDurations(snapshot.runs) : null), [snapshot]);
  const title = "Run durations";
  const max = data ? Math.max(1, ...data.bands.map((b) => b.count)) : 1;
  const secs = data ? data.runs.map((r) => r.seconds) : [];
  return (
    <Card title={title} tone="violet" icon={<Timer size={16} />}
          sub={data && data.runs.length > 0
            ? `${formatCount(data.runs.length)} finished ${data.runs.length === 1 ? "run" : "runs"} · shortest ${duration(Math.min(...secs))} · longest ${duration(Math.max(...secs))}`
            : "Wall-clock time of finished runs"}
          footer={data && data.runs.length > 0 && (
            <footer className="qi-source"><p className="qi-source-text">
              From the snapshot: {formatCount(data.runs.length)} runs with a recorded start and end
              {data.excluded > 0 ? `; ${formatCount(data.excluded)} running or without recorded times not counted` : ""}.
            </p></footer>
          )}>
      {data === null ? <Empty title="Run timings unavailable" detail="No snapshot has been loaded for this project." />
        : data.runs.length === 0 ? <Empty title="No finished runs with recorded times" detail="Durations appear once a run has both a start and an end time." />
        : (
          <div className="qi-cols" role="img"
               aria-label={`${title}: ${data.bands.map((b) => `${b.label}: ${formatCount(b.count)}`).join("; ")}`}>
            {data.bands.map((b) => (
              <div className="qi-col" key={b.label} title={`${b.label}: ${formatCount(b.count)} runs`}>
                <span className="qi-col-count">{b.count > 0 ? formatCount(b.count) : ""}</span>
                <span className="qi-col-track"><span className="qi-col-fill" style={{ height: `${b.count === 0 ? 0 : Math.max(6, (b.count / max) * 100)}%` }} /></span>
                <span className="qi-col-label">{b.label}</span>
              </div>
            ))}
          </div>
        )}
    </Card>
  );
}

// ---------- gates & integrity ----------

function IntegrityCard({ snapshot, events }: { snapshot?: Snapshot; events: DccEvent[] }) {
  const driftEvents = events.filter((e) => e.kind === "integrity.drift").length;
  const drift = snapshot?.drift;
  const holdOk = snapshot ? snapshot.auth_hold === null : null;
  const driftOk = drift === undefined || drift === null ? null : drift.length === 0;
  const row = (label: string, ok: boolean | null, value: ReactNode, sub?: ReactNode) => (
    <li className={`qi-gate tone-${ok === null ? "slate" : ok ? "emerald" : "amber"}`}>
      <span className="qi-gate-icon" aria-hidden="true">{ok === null ? <CircleAlert size={14} /> : ok ? <CheckCircle2 size={14} /> : <CircleAlert size={14} />}</span>
      <span className="qi-gate-main"><span className="qi-gate-label">{label}</span>{sub && <span className="qi-gate-sub">{sub}</span>}</span>
      <span className="qi-gate-value">{value}</span>
    </li>
  );
  return (
    <Card title="Gates & integrity" tone="amber" icon={<ShieldCheck size={16} />} sub="Supervisor-measured consistency checks"
          footer={snapshot && <footer className="qi-source"><p className="qi-source-text">
            Snapshot generated {utcMinute(snapshot.generated_at_utc) ?? "at an unknown time"}{utcMinute(snapshot.generated_at_utc) ? " UTC" : ""}; tasks from {snapshot.tasks_source}.
          </p></footer>}>
      <ul className="qi-gates">
        {row("Task store ↔ event log", driftOk,
          driftOk === null ? <Unknown what="drift" /> : driftOk ? "In agreement" : `${formatCount((drift as string[]).length)} differences`,
          drift && drift.length > 0 ? <span className="qi-drift">{drift.slice(0, 3).join(" · ")}</span> : undefined)}
        {row("Drift events", driftEvents === 0, driftEvents === 0 ? "None retained" : `${formatCount(driftEvents)} recorded`)}
        {row("Principal auth route", holdOk,
          holdOk === null ? <Unknown what="auth hold" /> : holdOk ? "No hold" : "Activations halted",
          snapshot?.auth_hold ? <span className="qi-drift">{snapshot.auth_hold}</span> : undefined)}
        {row("Supervisor", snapshot ? snapshot.supervisor.running && !snapshot.supervisor.paused : null,
          !snapshot ? <Unknown what="supervisor" /> : !snapshot.supervisor.running ? "Not running" : snapshot.supervisor.paused ? "Paused" : "Running")}
      </ul>
    </Card>
  );
}

// ---------- view ----------

/**
 * Quality view. `events` is the retained live buffer (up to 10 000 events); `snapshot` supplies run timings and
 * integrity checks. Every event-derived figure states its source.
 */
export function QualityView({ events, snapshot }: { events: DccEvent[]; snapshot?: Snapshot }) {
  const retained = events.length;
  const thru = useMemo(() => throughput(events), [events]);
  const reviews = useMemo(() => corrections(events), [events]);
  const failureCounts = useMemo(() => failuresWithReceipts(events), [events]);
  const integ = useMemo(() => integration(events), [events]);
  const receiptCounts = useMemo(() => classifyTestReceipts(events), [events]);
  const cancelled = useMemo(() => cancellations(events), [events]);
  const spark = thru.buckets.map((b) => b.count);

  const span = useMemo(() => {
    let a: string | null = null, b: string | null = null, min = Infinity, max = -Infinity;
    for (const e of events) {
      const t = Date.parse(e.observed_at_utc);
      if (Number.isNaN(t)) continue;
      if (t < min) { min = t; a = e.observed_at_utc; }
      if (t > max) { max = t; b = e.observed_at_utc; }
    }
    return a === null ? null : timeRange(a, b);
  }, [events]);

  return (
    <div className="quality2">
      <p className="qi-window">
        <span className="dot tone-cyan" aria-hidden="true" />
        {retained === 0 ? "No events retained yet — figures appear as the team works."
          : <>Evidence window <b>{span}</b> · {formatCount(retained)} events retained · counts only, every figure traceable</>}
      </p>

      <div className="qi-kpis">
        <Kpi tone="emerald" icon={<GitMerge size={15} />} label="Integrated tasks" value={formatCount(integ.tasks.length)}
             sub={`${formatCount(thru.figure.eventCount)} merge ${thru.figure.eventCount === 1 ? "event" : "events"}`}
             viz={spark.length > 1 ? <Sparkline values={spark} tone="emerald" label="Integrations over the evidence window" /> : undefined} />
        <Kpi tone="cyan" icon={<CheckCircle2 size={15} />} label="Integrated first pass" value={formatCount(integ.firstPass.length)}
             suffix={`of ${formatCount(integ.tasks.length)}`} sub="without a correction after review"
             viz={integ.tasks.length > 0 ? (
               <div className="qi-split" aria-hidden="true">
                 <span className="tone-cyan" style={{ flexGrow: integ.firstPass.length }} />
                 <span className="tone-amber" style={{ flexGrow: integ.tasks.length - integ.firstPass.length }} />
               </div>
             ) : undefined} />
        <Kpi tone="amber" icon={<RotateCcw size={15} />} label="Corrections" value={formatCount(reviews.eventCount)}
             sub={`${formatCount(integ.corrected.length)} ${integ.corrected.length === 1 ? "task" : "tasks"} sent back after review`} />
        <Kpi tone="rose" icon={<CircleAlert size={15} />} label="Failures" value={formatCount(failureCounts.eventCount)}
             sub={`${formatCount(cancelled)} ${cancelled === 1 ? "cancellation" : "cancellations"}`} />
        <Kpi tone="blue" icon={<FlaskConical size={15} />} label="Test receipts" value={formatCount(receiptCounts.total)}
             sub={receiptCounts.total === 0
               ? "none recorded yet"
               : `${formatCount(receiptCounts.passed)} passed · ${formatCount(receiptCounts.failed)} failed · ${formatCount(receiptCounts.unknown)} unknown`} />
      </div>

      <div className="qi-grid">
        <ThroughputCard data={thru} retained={retained} />
        <OutcomesCard events={events} retained={retained} />
        <ReceiptsCard events={events} retained={retained} counts={receiptCounts} />
        <Card title="Corrections after review" tone="amber" icon={<RotateCcw size={16} />}
              sub="Work the principal sent back to a worker"
              footer={reviews.rows.length > 0 && <SourceFooter title="Corrections after review" figure={reviews} qualifier=" (CONTINUE after review)" retained={retained} />}>
          {reviews.rows.length === 0
            ? <Empty title="No corrections after review in the retained events" detail="Every reviewed task so far was accepted as handed back." />
            : <BarList title="Corrections after review" tone="amber" rows={reviews.rows.map((r) => ({ label: r.taskId, count: r.count }))} />}
        </Card>
        <Card title="Failures" tone="rose" icon={<CircleAlert size={16} />} sub="Worker, dispatch, provider and supervisor failures, and failed test receipts"
              footer={failureCounts.rows.length > 0 && <SourceFooter title="Failures" figure={failureCounts} qualifier="" retained={retained} />}>
          {failureCounts.rows.length === 0
            ? <Empty title="No failures in the retained events" detail="Failed runs, failed test receipts and provider or supervisor errors are listed here." />
            : <BarList title="Failures" tone="rose"
                       rows={failureCounts.rows.map((r) => ({
                         label: r.kind === "test.result" ? "Failed test receipts" : humanizeKind(r.kind),
                         count: r.count,
                         title: r.kind,
                       }))} />}
        </Card>
        <DurationsCard snapshot={snapshot} />
        <IntegrityCard snapshot={snapshot} events={events} />
      </div>
    </div>
  );
}
