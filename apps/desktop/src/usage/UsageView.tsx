// Usage — tokens and reported cost from the retained `usage.observed` events (R7B, EP6).
//
// Everything here is the provider's own report. Token fields the provider did not report stay "unknown" and are never
// zero-filled; a cost is shown only when the provider supplied one, labelled by its contract cost basis, and different
// bases or currencies are never added together. Nothing is estimated from tokens, and no API or runtime value is read.
import { useMemo, type ReactNode } from "react";
import { Coins, Gauge, ReceiptText } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { DccEvent } from "../api/types";
import { Empty, Mono, Unknown } from "../design/primitives";
import {
  COST_NOT_REPORTED, costBasisLabel, usageReport, type CostTotals, type UsageReport, type UsageRow,
} from "./model";
import { UsageReportPanel } from "./UsageReportPanel";
import "./UsageView.css";

/** Grouping only; the underlying value stays the reported number. */
function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}

/** Cost amounts are bare provider numbers; show them as reported (no currency conversion). */
function formatAmount(n: number): string {
  return n.toLocaleString("en-US", { maximumFractionDigits: 8 });
}

/** `YYYY-MM-DD HH:mm` in UTC, or null when the timestamp is not valid. */
function utcMinute(iso: string | null): string | null {
  if (iso === null) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return new Date(t).toISOString().slice(0, 16).replace("T", " ");
}

/** Human-readable UTC range from the observed timestamps, like the Quality evidence window. */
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

/** A token total: "unknown" when the provider did not report it, never 0. */
function TokenCell({ value, what }: { value: number | null; what: string }) {
  return value === null
    ? <Unknown what={what} />
    : <span className="qu-num">{formatCount(value)}</span>;
}

/** Reported cost, one line per cost basis/currency; the exact "not reported" wording when none was supplied. */
function CostCell({ cost }: { cost: CostTotals }) {
  if (cost.groups.length === 0) return <span className="qu-cost-none">{COST_NOT_REPORTED}</span>;
  return (
    <div className="qu-cost">
      {cost.groups.map((g) => (
        <div className="qu-cost-line" key={`${g.basis}\u0000${g.currency ?? ""}`}>
          <Mono>{formatAmount(g.amount)}{g.currency ? ` ${g.currency}` : ""}</Mono>
          <span className="qu-basis">{costBasisLabel(g.basis)}</span>
        </div>
      ))}
    </div>
  );
}

function Card({ title, sub, icon, children }: { title: string; sub?: ReactNode; icon: ReactNode; children: ReactNode }) {
  return (
    <section className="card qu-card">
      <header className="card-head">
        <div className="qu-head">
          <span className="qu-icon tone-cyan" aria-hidden="true">{icon}</span>
          <div className="qu-head-text">
            <h2 className="card-title">{title}</h2>
            {sub && <p className="card-sub">{sub}</p>}
          </div>
        </div>
      </header>
      <div className="qu-body">{children}</div>
    </section>
  );
}

function TotalsCard({ report }: { report: UsageReport }) {
  const tokenRows: { label: string; project: number | null; today: number | null; what: string }[] = [
    { label: "Input tokens", project: report.project.input, today: report.today.input, what: "input tokens" },
    { label: "Output tokens", project: report.project.output, today: report.today.output, what: "output tokens" },
    { label: "Reasoning tokens", project: report.project.reasoning, today: report.today.reasoning, what: "reasoning tokens" },
    { label: "Cache read tokens", project: report.project.cacheRead, today: report.today.cacheRead, what: "cache read tokens" },
    { label: "Cache write tokens", project: report.project.cacheWrite, today: report.today.cacheWrite, what: "cache write tokens" },
  ];
  return (
    <Card title="Totals" icon={<Coins size={16} />}
          sub={<>Today is the local day of <Mono>observed_at_utc</Mono> ({report.todayKey}); project totals cover the retained events only.</>}>
      <div className="qu-table-wrap">
        <table className="qu-table">
          <thead>
            <tr><th>Measure</th><th className="qu-num-col">Today</th><th className="qu-num-col">Project (retained events)</th></tr>
          </thead>
          <tbody>
            {tokenRows.map((row) => (
              <tr key={row.label}>
                <td>{row.label}</td>
                <td className="qu-num-col"><TokenCell value={row.today} what={`today's ${row.what}`} /></td>
                <td className="qu-num-col"><TokenCell value={row.project} what={row.what} /></td>
              </tr>
            ))}
            <tr>
              <td>Cost (reported)</td>
              <td className="qu-num-col"><CostCell cost={report.todayCost} /></td>
              <td className="qu-num-col"><CostCell cost={report.projectCost} /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function GroupTable({ rows, labelHeader }: { rows: UsageRow[]; labelHeader: string }) {
  return (
    <div className="qu-table-wrap">
      <table className="qu-table">
        <thead>
          <tr>
            <th>{labelHeader}</th><th className="qu-num-col">Obs.</th><th className="qu-num-col">Input</th>
            <th className="qu-num-col">Output</th><th className="qu-num-col">Reasoning</th>
            <th className="qu-num-col">Cache read</th><th className="qu-num-col">Cache write</th><th>Cost</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <td>
                <Mono>{row.label}</Mono>
                {row.detail && <div className="qu-detail">{row.detail}</div>}
              </td>
              <td className="qu-num-col">{formatCount(row.observations)}</td>
              <td className="qu-num-col"><TokenCell value={row.tokens.input} what="input tokens" /></td>
              <td className="qu-num-col"><TokenCell value={row.tokens.output} what="output tokens" /></td>
              <td className="qu-num-col"><TokenCell value={row.tokens.reasoning} what="reasoning tokens" /></td>
              <td className="qu-num-col"><TokenCell value={row.tokens.cacheRead} what="cache read tokens" /></td>
              <td className="qu-num-col"><TokenCell value={row.tokens.cacheWrite} what="cache write tokens" /></td>
              <td><CostCell cost={row.cost} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Usage view. `events` is the retained live buffer; `now` pins "today" in tests and defaults to the wall clock.
 * Built only from what the API already returned — no new request, no derived price. When `bridge` and the selected
 * `projectId` are supplied, the server's own usage report (CP12) is shown at the top for the chosen window.
 */
export function UsageView({ events, now, bridge, projectId }: {
  events: DccEvent[]; now?: number; bridge?: Bridge; projectId?: string | null;
}) {
  const report = useMemo(() => usageReport(events, now), [events, now]);
  const span = timeRange(report.from, report.to);
  return (
    <div className="usage2">
      {bridge && projectId && <UsageReportPanel bridge={bridge} projectId={projectId} />}
      <p className="qu-window">
        <span className="dot tone-cyan" aria-hidden="true" />
        {report.observations.length === 0
          ? <>No usage observations in the {formatCount(report.retained)} events retained in this view.</>
          : <>Evidence window <b>{span}</b> · {formatCount(report.observations.length)} usage observations ·
            totals computed from the {formatCount(report.retained)} events retained in this view</>}
      </p>

      {report.observations.length === 0 ? (
        <div className="card qu-card">
          <Empty title="No usage observations in the retained events"
                 detail={<>Usage appears when a provider reports tokens in a <Mono>usage.observed</Mono> event. {COST_NOT_REPORTED}.</>} />
        </div>
      ) : (
        <>
          <TotalsCard report={report} />
          <Card title="Per run" icon={<ReceiptText size={16} />}
                sub="Token totals and reported cost per worker run (the event's run_id)">
            <GroupTable rows={report.byRun} labelHeader="Run" />
          </Card>
          <Card title="Per task" icon={<Gauge size={16} />}
                sub="Token totals and reported cost per task (the event's task_id)">
            <GroupTable rows={report.byTask} labelHeader="Task" />
          </Card>
          <Card title="Per provider/harness" icon={<Coins size={16} />}
                sub="Token totals and reported cost per provider that emitted the usage observation">
            <GroupTable rows={report.byProvider} labelHeader="Provider/harness" />
          </Card>
        </>
      )}
    </div>
  );
}
