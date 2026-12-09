// CP12: the usage report the server builds from retained `usage.observed` events (`GET
// /v1/projects/{id}/usage-report`). Every cost is shown together with the server's own label ("measured",
// "estimated (Kilo price table)", "estimated by Claude Code (subscription; not billed per token)", "not measured"),
// and a null cost is shown as "not measured". Nothing here derives a price, a token count or a label: the report's
// figures and words are rendered as returned.
import { useEffect, useState, type JSX, type ReactNode } from "react";
import type { Bridge, UsageGroup, UsageReport } from "../api/bridge";
import { Empty, Mono } from "../design/primitives";
import "./UsageView.css";

/** Shown when the API has no `/v1/projects/{id}/usage-report` route (an older NEXUS). */
export const USAGE_REPORT_UNAVAILABLE = "Usage reports need a newer NEXUS";
export const USAGE_NOT_MEASURED = "not measured";

export type UsageWindow = "12h" | "today" | "7d" | "all";

export const USAGE_WINDOWS: readonly { value: UsageWindow; label: string }[] = [
  { value: "12h", label: "Last 12 hours" },
  { value: "today", label: "Today" },
  { value: "7d", label: "Last 7 days" },
  { value: "all", label: "All" },
];

/** The `since` (ISO UTC) a window asks for, or undefined for "All" (no lower bound). "Today" is local midnight. */
export function usageWindowSince(window: UsageWindow, now: number = Date.now()): string | undefined {
  switch (window) {
    case "12h":
      return new Date(now - 12 * 60 * 60 * 1000).toISOString();
    case "today": {
      const start = new Date(now);
      start.setHours(0, 0, 0, 0);
      return start.toISOString();
    }
    case "7d":
      return new Date(now - 7 * 24 * 60 * 60 * 1000).toISOString();
    case "all":
      return undefined;
  }
}

/** Thousands separators, as the owner reads token counts. */
function formatTokens(n: number): string {
  return n.toLocaleString("en-US");
}

/** A dollar amount with the server's precision (no rounding to cents); the label is rendered separately. */
function formatCostAmount(n: number): string {
  return `$${n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 8 })}`;
}

/** A cost with its server label. A null cost is the exact words "not measured", never a derived amount. */
function CostValue({ group }: { group: UsageGroup }): JSX.Element {
  if (group.cost === null) return <span className="ur-cost-none">{USAGE_NOT_MEASURED}</span>;
  return (
    <span className="ur-cost">
      <Mono>{formatCostAmount(group.cost)}</Mono>
      <span className="ur-label"> · {group.cost_label}</span>
    </span>
  );
}

function hasData(report: UsageReport): boolean {
  const t = report.totals;
  return Object.keys(report.by_role).length > 0 || Object.keys(report.by_model).length > 0
    || Object.keys(report.by_task).length > 0 || t.steps > 0 || t.input_tokens > 0 || t.output_tokens > 0
    || t.reasoning_tokens > 0 || t.cache_read_tokens > 0 || t.cache_write_tokens > 0 || t.cost !== null;
}

function TotalsLine({ totals }: { totals: UsageGroup }): JSX.Element {
  return (
    <dl className="ur-totals" aria-label="Usage totals">
      <div><dt>Steps</dt><dd>{formatTokens(totals.steps)}</dd></div>
      <div><dt>Input</dt><dd>{formatTokens(totals.input_tokens)}</dd></div>
      <div><dt>Output</dt><dd>{formatTokens(totals.output_tokens)}</dd></div>
      <div><dt>Reasoning</dt><dd>{formatTokens(totals.reasoning_tokens)}</dd></div>
      <div><dt>Cache read</dt><dd>{formatTokens(totals.cache_read_tokens)}</dd></div>
      <div><dt>Cache write</dt><dd>{formatTokens(totals.cache_write_tokens)}</dd></div>
      <div><dt>Tokens label</dt><dd>{totals.tokens_label}</dd></div>
      <div><dt>Cost</dt><dd><CostValue group={totals} /></dd></div>
    </dl>
  );
}

function GroupTable({ labelHeader, groups }: { labelHeader: string; groups: Record<string, UsageGroup> }): JSX.Element {
  const rows = Object.entries(groups).sort(([a], [b]) => a.localeCompare(b));
  // Distinct token labels among the rows, shown once so the token figures always carry the server's word.
  const tokenLabels = [...new Set(rows.map(([, g]) => g.tokens_label).filter((l) => l !== ""))];
  return (
    <>
      {tokenLabels.length > 0 && <p className="ur-token-label">Token figures: {tokenLabels.join(" · ")}</p>}
      <div className="qu-table-wrap">
        <table className="qu-table">
          <thead>
            <tr>
              <th>{labelHeader}</th><th className="qu-num-col">Steps</th><th className="qu-num-col">Input</th>
              <th className="qu-num-col">Output</th><th className="qu-num-col">Reasoning</th>
              <th className="qu-num-col">Cache read</th><th className="qu-num-col">Cache write</th><th>Cost</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, g]) => (
              <tr key={name}>
                <td><Mono>{name}</Mono></td>
                <td className="qu-num-col">{formatTokens(g.steps)}</td>
                <td className="qu-num-col">{formatTokens(g.input_tokens)}</td>
                <td className="qu-num-col">{formatTokens(g.output_tokens)}</td>
                <td className="qu-num-col">{formatTokens(g.reasoning_tokens)}</td>
                <td className="qu-num-col">{formatTokens(g.cache_read_tokens)}</td>
                <td className="qu-num-col">{formatTokens(g.cache_write_tokens)}</td>
                <td><CostValue group={g} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function ReportCard({ title, sub, children }: { title: string; sub?: ReactNode; children: ReactNode }): JSX.Element {
  return (
    <section className="card qu-card" aria-label={title}>
      <header className="card-head">
        <div className="qu-head-text">
          <h2 className="card-title">{title}</h2>
          {sub && <p className="card-sub">{sub}</p>}
        </div>
      </header>
      <div className="qu-body">{children}</div>
    </section>
  );
}

/**
 * The server's usage report for one project and one window. A window change re-requests it with the matching
 * `since`; an older API (null) and an empty report each get their own honest state.
 */
export function UsageReportPanel({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element {
  const [window, setWindow] = useState<UsageWindow>("today");
  const [report, setReport] = useState<UsageReport | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoaded(false);
    setError(null);
    const since = usageWindowSince(window);
    const request = since ? bridge.usageReport(projectId, { since }) : bridge.usageReport(projectId);
    request
      .then((next) => { if (alive) setReport(next); })
      .catch((err) => { if (alive) setError(String(err instanceof Error ? err.message : err).slice(0, 300)); })
      .finally(() => { if (alive) setLoaded(true); });
    return () => { alive = false; };
  }, [bridge, projectId, window]);

  const picker = (
    <label className="ur-window">
      <span>Window</span>
      <select aria-label="Usage window" value={window}
              onChange={(e) => setWindow(e.target.value as UsageWindow)}>
        {USAGE_WINDOWS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
      </select>
    </label>
  );

  let body: ReactNode;
  if (!loaded) {
    body = <p className="muted">Loading usage report…</p>;
  } else if (error !== null) {
    body = <p className="error" role="alert">{error}</p>;
  } else if (report === null) {
    body = <p>{USAGE_REPORT_UNAVAILABLE}</p>;
  } else if (!hasData(report)) {
    body = (
      <Empty title="No usage in this window"
             detail={<>No usage was recorded for this project in the chosen window.</>} />
    );
  } else {
    body = (
      <>
        <ReportCard title="Totals" sub="From the server's usage report for this window.">
          <TotalsLine totals={report.totals} />
        </ReportCard>
        <ReportCard title="By role" sub="Usage per principal and worker role.">
          <GroupTable labelHeader="Role" groups={report.by_role} />
        </ReportCard>
        <ReportCard title="By model" sub="Usage per provider model.">
          <GroupTable labelHeader="Model" groups={report.by_model} />
        </ReportCard>
        <ReportCard title="By task" sub="Usage per task.">
          <GroupTable labelHeader="Task" groups={report.by_task} />
        </ReportCard>
        {report.notes.length > 0 && (
          <ul className="ur-notes" aria-label="Usage report notes">
            {report.notes.map((note, i) => <li key={i}>{note}</li>)}
          </ul>
        )}
      </>
    );
  }

  return (
    <section className="ur-panel" aria-label="Usage report">
      <div className="ur-head">
        <h2 className="ur-title">Usage report</h2>
        {picker}
      </div>
      {body}
    </section>
  );
}
