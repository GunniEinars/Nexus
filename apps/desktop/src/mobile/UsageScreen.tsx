// Mobile usage summary (mission R10, task R10B; EP6 mobile, AUTH8 §5).
//
// Read-only figures from retained `usage.observed` events. Aggregation is not re-implemented here: this screen imports
// `usage/model.ts` directly (it depends only on `../api/types`), exactly as GoalsScreen reuses `goals/model.ts`, so the
// phone and the desktop report the same numbers. Token fields the provider did not report stay "unknown" and are never
// zero-filled; money is shown only when the provider reported a cost with a real basis (`provider_reported` or
// `estimated_subscription`, the latter labelled as an estimate). An `unknown` basis or no cost at all shows the exact
// "not reported" wording — never $0. All provider-sourced text is rendered as React text, never as HTML.
import { useEffect, useMemo, useState } from "react";
import type { DccEvent, Snapshot } from "../api/types";
import {
  COST_NOT_REPORTED, costBasisLabel, costTotals, tokenTotals, usageReport,
  type CostTotals, type TokenTotals, type UsageObservation,
} from "../usage/model";
import {
  EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  projectPath, type MobileClientLike,
} from "./shared";

// The same retention bound ProjectHome reads (D5): usage for the local day can sit behind other retained events, so
// the summary looks at the whole 10,000-event window rather than a tiny tail.
const EVENT_HISTORY = 10_000;
const EVENTS_PAGE = 1_000;
/** How many of the most recent runs the summary lists. */
const RECENT_RUNS = 5;

/** The last `EVENT_HISTORY` events, walking the gateway's forward-only page route to the newest event (as home does). */
async function loadRecentEvents(client: MobileClientLike, projectId: string, headSeq: number): Promise<DccEvent[]> {
  const events: DccEvent[] = [];
  let after = Math.max(0, headSeq - EVENT_HISTORY);
  for (let page = 0; page < EVENT_HISTORY / EVENTS_PAGE; page++) {
    const chunk = await client.get<{ events: DccEvent[] }>(
      projectPath(projectId, `/events?after=${after}&limit=${EVENTS_PAGE}`),
    );
    const batch = Array.isArray(chunk.events) ? chunk.events : [];
    events.push(...batch);
    if (batch.length < EVENTS_PAGE) break;
    const next = batch[batch.length - 1].seq;
    if (next <= after || next >= headSeq) break;
    after = next;
  }
  return events;
}

/** Grouping only; the underlying value stays the reported number (same formatting as the desktop usage view). */
function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}

/** Cost amounts are bare provider numbers; show them as reported, with no currency conversion. */
function formatAmount(n: number): string {
  return n.toLocaleString("en-US", { maximumFractionDigits: 8 });
}

/** A token total: never 0 when the provider did not report it. */
function tokenText(value: number | null): string {
  return value === null ? "unknown" : formatCount(value);
}

/**
 * Requirement AUTH8 §5: money only for a reported cost with a real basis. An `unknown` basis (or an absent cost,
 * which the model also maps to `unknown`) is not money and must not be rendered as an amount.
 */
function visibleCostGroups(cost: CostTotals) {
  return cost.groups.filter((group) => group.basis === "provider_reported" || group.basis === "estimated_subscription");
}

/** Reported cost per basis/currency, or the exact "not reported" wording when nothing displayable was supplied. */
function CostLine({ cost }: { cost: CostTotals }) {
  const groups = visibleCostGroups(cost);
  if (groups.length === 0) return <span className="mt-unknown">{COST_NOT_REPORTED}</span>;
  return (
    <span className="mt-usage-cost">
      {groups.map((group) => (
        <span key={`${group.basis}\u0000${group.currency ?? ""}`} className="mt-usage-cost-line">
          <span className="mt-mono">{formatAmount(group.amount)}{group.currency ? ` ${group.currency}` : ""}</span>{" "}
          <span className="mt-muted mt-small">{costBasisLabel(group.basis)}</span>
        </span>
      ))}
    </span>
  );
}

interface RecentRun {
  key: string;
  runId: string | null;
  taskId: string | null;
  provider: string | null;
  tokens: TokenTotals;
  cost: CostTotals;
}

/**
 * The newest runs by their latest observation sequence, newest first (at most `limit`). A run is the event's `run_id`
 * (or one "run unknown" group); its tokens and cost are aggregated the same way the model aggregates totals.
 */
function recentRuns(observations: UsageObservation[], limit = RECENT_RUNS): RecentRun[] {
  const groups = new Map<string, UsageObservation[]>();
  for (const observation of observations) {
    const key = observation.runId ?? "__unknown__";
    const list = groups.get(key);
    if (list) list.push(observation);
    else groups.set(key, [observation]);
  }
  const runs: { last: number; run: RecentRun }[] = [];
  for (const [key, list] of groups) {
    const latest = list[list.length - 1];
    const taskId = [...list].reverse().find((observation) => observation.taskId !== null)?.taskId ?? null;
    runs.push({
      last: latest.seq,
      run: {
        key,
        runId: latest.runId,
        taskId,
        provider: latest.provider,
        tokens: tokenTotals(list),
        cost: costTotals(list),
      },
    });
  }
  runs.sort((a, b) => b.last - a.last);
  return runs.slice(0, limit).map((entry) => entry.run);
}

export function UsageScreen({ client, projectId, onBack, onPairAgain, now }: {
  client: MobileClientLike;
  projectId: string;
  onBack?: () => void;
  onPairAgain?: () => void;
  /** Injectable local-day clock; production uses the device clock. */
  now?: number;
}) {
  // null = still loading; a failed fetch is kept separately in `loadError`.
  const [events, setEvents] = useState<DccEvent[] | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    setEvents(null);
    setLoadError(null);
    (async () => {
      try {
        const snap = await client.get<Snapshot>(projectPath(projectId, "/snapshot"));
        const recent = await loadRecentEvents(client, projectId, snap.head_seq ?? 0);
        if (alive) setEvents(recent);
      } catch (e) {
        if (alive) setLoadError(e);
      }
    })();
    return () => { alive = false; };
  }, [client, projectId, reload]);

  const report = useMemo(
    () => (events === null ? null : usageReport(events, now ?? Date.now())),
    [events, now],
  );
  const runs = useMemo(() => (report === null ? [] : recentRuns(report.observations)), [report]);

  return (
    <MobileSurface>
      <ScreenHeader title="Usage" subtitle={projectId} onBack={onBack} />

      <div className="mt-main is-notabbed">
        {loadError != null ? (
          <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : report === null ? (
          <Loading label="Loading usage…" />
        ) : report.observations.length === 0 ? (
          <EmptyState
            title="No usage observed yet"
            detail="Usage appears when a provider reports tokens in a usage.observed event."
          />
        ) : (
          <>
            <section className="mt-card mt-usage" aria-label="Today's usage">
              <div className="mt-card-head">
                <h2 className="mt-card-title">Today</h2>
                <span className="mt-card-sub">Local day {report.todayKey}</span>
              </div>
              <dl className="mt-usage-totals">
                <div className="mt-usage-row" data-usage-key="input">
                  <dt>Input tokens</dt>
                  <dd className={report.today.input === null ? "mt-unknown" : "mt-mono"}>
                    {tokenText(report.today.input)}
                  </dd>
                </div>
                <div className="mt-usage-row" data-usage-key="output">
                  <dt>Output tokens</dt>
                  <dd className={report.today.output === null ? "mt-unknown" : "mt-mono"}>
                    {tokenText(report.today.output)}
                  </dd>
                </div>
                <div className="mt-usage-row" data-usage-key="cost">
                  <dt>Cost</dt>
                  <dd><CostLine cost={report.todayCost} /></dd>
                </div>
              </dl>
            </section>

            <section className="mt-card mt-usage" aria-label="Recent runs">
              <div className="mt-card-head">
                <h2 className="mt-card-title">Recent runs</h2>
                <span className="mt-card-sub">{runs.length}</span>
              </div>
              <ul className="mt-rows">
                {runs.map((run) => (
                  <li key={run.key} className="mt-row">
                    <span className="mt-row-main">
                      <span className="mt-row-title mt-mono mt-usage-run-id">{run.runId ?? "run unknown"}</span>
                      <span className="mt-row-sub">
                        {run.taskId ? `Task ${run.taskId}` : "task unknown"}
                        {run.provider ? ` · ${run.provider}` : ""}
                      </span>
                      <span className="mt-row-sub mt-mono">
                        {`in ${tokenText(run.tokens.input)} · out ${tokenText(run.tokens.output)}`}
                      </span>
                      <span className="mt-row-sub"><CostLine cost={run.cost} /></span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}
      </div>
    </MobileSurface>
  );
}
