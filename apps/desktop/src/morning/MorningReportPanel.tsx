// G8/R16 (FINISH_PLAN): what happened while the owner was away, in plain words. This view renders exactly the
// `GET /v1/projects/{id}/morning-report?since=<ISO UTC>` contract through the bridge: how long NEXUS worked
// unattended, the tasks it finished, the ones it sent back, the ones it parked for the owner (shown first and
// highlighted), and the usage for the same window. Raw task ids and model keys are never shown; a null answer means
// an older NEXUS without the route and is a calm notice, not an error. The panel is read-only: it has no owner
// actions, so nothing here changes state or asks for confirmation.
import { useEffect, useState } from "react";
import type { JSX, ReactNode } from "react";
import type { Bridge, MorningReport, UsageGroup, UsageReport } from "../api/bridge";
import { Panel } from "../design/primitives";

/** Shown when the API has no `/v1/projects/{id}/morning-report` route (an older NEXUS). */
export const MORNING_REPORT_UNAVAILABLE = "Handback reports need a newer NEXUS";
/** Shown when the report could not be read at all; the picker stays usable and another window retries. */
export const MORNING_REPORT_READ_FAILED = "The handback report could not be read just now.";
/** Shown while the first answer is on its way. */
export const MORNING_REPORT_LOADING = "Assembling the handback report…";
/** Shown when "since a chosen time" is selected but no usable time is set yet. */
export const MORNING_CHOOSE_TIME = "Choose the time the report should start from.";

export const NOTHING_PARKED = "Nothing parked for you.";
export const NOTHING_DONE = "Nothing finished in this period.";
export const NOTHING_REJECTED = "Nothing was sent back.";
export const NO_USAGE = "No usage was recorded in this period.";
export const USAGE_NOT_MEASURED = "not measured";
export const CLAUDE_SUBSCRIPTION_LABEL = "subscription, not billed per token";
export const AUTOPILOT_LABEL = "Autopilot";
export const PROBLEM_REPORTS_TITLE = "Your problem reports";

const LOCAL_TIME_OPTIONS: Intl.DateTimeFormatOptions = { weekday: "short", hour: "2-digit", minute: "2-digit" };

/** A report time as local "weekday HH:MM" (never the raw ISO string); "time not recorded" when unusable. */
export function localReportTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "time not recorded";
  return date.toLocaleString(undefined, LOCAL_TIME_OPTIONS);
}

export type MorningWindow = "12h" | "24h" | "custom";

export const MORNING_WINDOWS: readonly { value: MorningWindow; label: string }[] = [
  { value: "12h", label: "Last 12 hours" },
  { value: "24h", label: "Last 24 hours" },
  { value: "custom", label: "Since a chosen time" },
];

/** The `since` (ISO UTC) a preset window asks for; the custom window is resolved from its picked local time. */
export function morningWindowSince(window: MorningWindow, now: number = Date.now()): string | undefined {
  switch (window) {
    case "12h":
      return new Date(now - 12 * 60 * 60 * 1000).toISOString();
    case "24h":
      return new Date(now - 24 * 60 * 60 * 1000).toISOString();
    case "custom":
      return undefined;
  }
}

/** A `<input type="datetime-local">` value (local time) as ISO UTC, or null when it is empty or unparseable. */
export function customSinceIso(value: string): string | null {
  if (!value) return null;
  const at = new Date(value).getTime();
  if (Number.isNaN(at)) return null;
  return new Date(at).toISOString();
}

/** "Unattended for 9.5 hours."; null (no usable store or window) is said plainly, never guessed. */
export function hoursUnattendedText(hours: number | null): string {
  if (hours === null || !Number.isFinite(hours)) return "Unattended time is not known.";
  const h = Math.max(0, hours);
  if (h <= 0) return "Unattended for less than a minute.";
  if (h < 1) {
    const minutes = Math.max(1, Math.round(h * 60));
    return `Unattended for ${minutes} minute${minutes === 1 ? "" : "s"}.`;
  }
  const value = Math.round(h * 10) / 10;
  return `Unattended for ${value.toLocaleString("en-US")} hour${value === 1 ? "" : "s"}.`;
}

function formatTokens(n: number): string {
  return n.toLocaleString("en-US");
}

function formatCost(n: number): string {
  return `$${n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 8 })}`;
}

function groupTokens(group: UsageGroup): number {
  return group.input_tokens + group.output_tokens + group.reasoning_tokens + group.cache_read_tokens
    + group.cache_write_tokens;
}

function isClaudeKey(key: string, group: UsageGroup): boolean {
  const k = key.toLowerCase();
  return k.includes("claude") || /subscription/i.test(group.cost_label);
}

function isDeepSeekKey(key: string, group: UsageGroup): boolean {
  return key.toLowerCase().includes("deepseek") || /kilo price table/i.test(group.cost_label);
}

interface ProviderUsage {
  tokens: number;
  cost: number | null;
  costLabel: string | null;
}

function groupLabel(labels: Set<string>): string | null {
  if (labels.size === 0) return null;
  if (labels.size === 1) return [...labels][0];
  return "estimated (mixed sources)";
}

/** Sum every model group that belongs to one provider; null when the report names none of its models. */
function providerUsage(report: UsageReport, provider: "deepseek" | "claude"): ProviderUsage | null {
  let found = false;
  let tokens = 0;
  let cost: number | null = null;
  const labels = new Set<string>();
  for (const [key, group] of Object.entries(report.by_model)) {
    const claude = isClaudeKey(key, group);
    const matches = provider === "claude" ? claude : !claude && isDeepSeekKey(key, group);
    if (!matches) continue;
    found = true;
    tokens += groupTokens(group);
    if (group.cost !== null) {
      cost = (cost ?? 0) + group.cost;
      if (group.cost_label) labels.add(group.cost_label);
    }
  }
  return found ? { tokens, cost, costLabel: groupLabel(labels) } : null;
}

function hasUsage(report: UsageReport): boolean {
  const t = report.totals;
  return Object.keys(report.by_model).length > 0 || t.steps > 0 || groupTokens(t) > 0 || t.cost !== null;
}

function CostLine({ cost, costLabel }: { cost: number | null; costLabel: string | null }): JSX.Element {
  if (cost === null) return <span className="muted">{USAGE_NOT_MEASURED}</span>;
  return (
    <span>
      {formatCost(cost)}
      {costLabel && <span className="muted"> · {costLabel}</span>}
    </span>
  );
}

function UsageSection({ usage }: { usage: UsageReport | null }): JSX.Element {
  if (usage === null) {
    return <p className="muted" role="status">{NO_USAGE}</p>;
  }
  if (!hasUsage(usage)) {
    return <p className="muted" role="status">{NO_USAGE}</p>;
  }
  const deepseek = providerUsage(usage, "deepseek");
  const claude = providerUsage(usage, "claude");
  return (
    <div className="morning-usage">
      {deepseek && (
        <>
          <p>
            <strong>DeepSeek spend:</strong>{" "}
            <CostLine cost={deepseek.cost} costLabel={deepseek.costLabel} />
          </p>
          <p><strong>DeepSeek tokens:</strong> {formatTokens(deepseek.tokens)}</p>
        </>
      )}
      {claude && (
        <p>
          <strong>Claude usage:</strong> {formatTokens(claude.tokens)} tokens — {CLAUDE_SUBSCRIPTION_LABEL}
          {claude.cost !== null && (
            <span className="muted"> · estimated {formatCost(claude.cost)}</span>
          )}
        </p>
      )}
      {!deepseek && !claude && (
        <>
          <p><strong>Tokens:</strong> {formatTokens(groupTokens(usage.totals))}</p>
          <p><strong>Cost:</strong> <CostLine cost={usage.totals.cost} costLabel={usage.totals.cost_label} /></p>
        </>
      )}
    </div>
  );
}

function ListSection({ title, empty, items, highlight = false }: {
  title: string;
  empty: string;
  items: { key: string; body: ReactNode }[];
  highlight?: boolean;
}): JSX.Element {
  const style = highlight ? {
    background: "var(--amber-soft)",
    border: "1px solid color-mix(in srgb, var(--amber) 45%, transparent)",
    borderRadius: "var(--r-md)",
    padding: "var(--s-3)",
    marginBottom: "var(--s-3)",
  } : { marginBottom: "var(--s-3)" };
  return (
    <section aria-label={title} style={style}>
      <h3 style={{ marginTop: 0, fontSize: "var(--text-sm)", color: highlight ? "var(--amber)" : undefined }}>
        {title}
      </h3>
      {items.length === 0 ? (
        <p className="muted" role="status">{empty}</p>
      ) : (
        <ul style={{ margin: 0, paddingLeft: "var(--s-5)" }}>
          {items.map((item) => <li key={item.key}>{item.body}</li>)}
        </ul>
      )}
    </section>
  );
}

function ReportBody({ report }: { report: MorningReport }): JSX.Element {
  const parked = report.parked.map((entry, i) => ({
    key: `parked-${i}`,
    body: entry.reason ? <span>{entry.reason}</span> : <span className="muted">No reason was given.</span>,
  }));
  const done = report.done.map((entry, i) => ({
    key: `done-${i}`,
    body: (
      <>
        <strong>{entry.title || "A finished task"}</strong>
        {entry.evidence && <span className="muted"> — {entry.evidence}</span>}
      </>
    ),
  }));
  const rejected = report.rejected.map((entry, i) => ({
    key: `rejected-${i}`,
    body: entry.reason ? <span>{entry.reason}</span> : <span className="muted">No reason was given.</span>,
  }));
  const problems = report.problems ?? [];

  return (
    <>
      {report.autopilot && (
        <p><strong>{AUTOPILOT_LABEL}</strong> {report.autopilot.summary}</p>
      )}
      <p>{hoursUnattendedText(report.hours_unattended)}</p>
      <ListSection title="Parked for you" empty={NOTHING_PARKED} items={parked} highlight />
      <ListSection title="Done" empty={NOTHING_DONE} items={done} />
      <ListSection title="Sent back or rejected" empty={NOTHING_REJECTED} items={rejected} />
      {problems.length > 0 && (
        <section aria-label={PROBLEM_REPORTS_TITLE} style={{ marginBottom: "var(--s-3)" }}>
          <h3 style={{ marginTop: 0, fontSize: "var(--text-sm)" }}>{PROBLEM_REPORTS_TITLE}</h3>
          <ul style={{ margin: 0, paddingLeft: "var(--s-5)" }}>
            {problems.map((entry, i) => (
              <li key={`problem-${i}`}>
                <span>{entry.text}</span>
                <span className="muted"> — {localReportTime(entry.utc)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label="Usage for this period">
        <h3 style={{ marginTop: 0, fontSize: "var(--text-sm)" }}>Usage for this period</h3>
        <UsageSection usage={report.usage} />
      </section>
    </>
  );
}

/**
 * The morning report for one project and one window. A window change re-requests the report with the matching
 * `since`; an older API (null) and an empty list each get their own calm, honest state.
 */
export function MorningReportPanel({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element {
  const [window, setWindow] = useState<MorningWindow>("12h");
  const [customSince, setCustomSince] = useState("");
  const [report, setReport] = useState<MorningReport | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsTime, setNeedsTime] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoaded(false);
    setError(null);
    setNeedsTime(false);

    let since: string | undefined;
    if (window === "custom") {
      const iso = customSinceIso(customSince);
      if (iso === null) {
        setNeedsTime(true);
        setLoaded(true);
        return () => { alive = false; };
      }
      since = iso;
    } else {
      since = morningWindowSince(window);
    }

    bridge.morningReport(projectId, since)
      .then((next) => { if (alive) setReport(next); })
      .catch((err) => {
        if (alive) setError(String(err instanceof Error ? err.message : err).slice(0, 300));
      })
      .finally(() => { if (alive) setLoaded(true); });
    return () => { alive = false; };
  }, [bridge, projectId, window, customSince]);

  const picker = (
    <div className="morning-window" style={{ display: "flex", alignItems: "center", gap: "var(--s-2)" }}>
      <label style={{ display: "flex", alignItems: "center", gap: "var(--s-2)" }}>
        <span className="muted">From</span>
        <select aria-label="Report window" value={window}
                onChange={(e) => setWindow(e.target.value as MorningWindow)}>
          {MORNING_WINDOWS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
        </select>
      </label>
      {window === "custom" && (
        <input type="datetime-local" aria-label="Since" value={customSince}
               onChange={(e) => setCustomSince(e.target.value)} />
      )}
    </div>
  );

  let body: ReactNode;
  if (!loaded) {
    body = <p className="muted" role="status">{MORNING_REPORT_LOADING}</p>;
  } else if (error !== null) {
    body = <p className="error" role="alert">{error}</p>;
  } else if (needsTime) {
    body = <p className="muted" role="status">{MORNING_CHOOSE_TIME}</p>;
  } else if (report === null) {
    body = <p className="muted" role="status">{MORNING_REPORT_UNAVAILABLE}</p>;
  } else {
    body = <ReportBody report={report} />;
  }

  return <Panel title="Handback report" actions={picker}>{body}</Panel>;
}
