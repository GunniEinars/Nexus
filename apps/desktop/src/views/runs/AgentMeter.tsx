// AM1 (FINISH_PLAN item 9): one compact meter line for a task's agent usage. Every figure and every word comes
// from the server's usage report: tokens are shortened for display, but the cost keeps the server's own label
// unchanged so a figure is never shown without its basis. A null group is said plainly, never shown as zero.
import type { JSX } from "react";
import type { UsageGroup } from "../../api/bridge";

/** Shown when there is no usage group for the selected run's task. */
export const AGENT_METER_NO_USAGE = "No usage recorded for this run.";
/** Shown when the server gave no cost figure. */
export const AGENT_METER_NO_COST = "cost not measured";

/** Token counts: below one thousand as a plain number, otherwise thousands with one decimal ("12.3k"). */
export function formatTokenCount(n: number): string {
  if (!Number.isFinite(n) || n < 0) return "0";
  if (n < 1000) return String(Math.round(n));
  return `${(n / 1000).toFixed(1)}k`;
}

/** A dollar amount with the server's precision (no rounding to cents); the label is rendered separately. */
function formatCost(n: number): string {
  return `$${n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 8 })}`;
}

/** The server's cost label passed through unchanged; a missing label leaves the amount alone. */
function costText(group: UsageGroup): string {
  if (group.cost === null) return AGENT_METER_NO_COST;
  const amount = formatCost(group.cost);
  const label = typeof group.cost_label === "string" ? group.cost_label.trim() : "";
  return label ? `${amount} ${label}` : amount;
}

export function AgentMeter({ group }: { group: UsageGroup | null }): JSX.Element {
  if (group === null) {
    return (
      <section className="agent-meter" aria-label="Agent usage">
        <p className="muted" role="status">{AGENT_METER_NO_USAGE}</p>
      </section>
    );
  }
  return (
    <section
      className="agent-meter"
      aria-label="Agent usage"
      style={{ display: "flex", flexWrap: "wrap", gap: "var(--s-3)", alignItems: "baseline", fontSize: "var(--text-sm)" }}
    >
      <span className="agent-meter-steps">Steps: <span className="num">{group.steps}</span></span>
      <span className="agent-meter-input">Input: <span className="num">{formatTokenCount(group.input_tokens)}</span></span>
      <span className="agent-meter-output">Output: <span className="num">{formatTokenCount(group.output_tokens)}</span></span>
      <span className="agent-meter-reasoning">Reasoning: <span className="num">{formatTokenCount(group.reasoning_tokens)}</span></span>
      <span className="agent-meter-cache-read">Cache read: <span className="num">{formatTokenCount(group.cache_read_tokens)}</span></span>
      <span className="agent-meter-cost">Cost: <span className="num">{costText(group)}</span></span>
    </section>
  );
}
