// N24 (FINISH_PLAN, audit 4.2): one compact line in the header with the day's facts: Claude usage for the active
// account, DeepSeek spend today, workers active now against the configured cap, and merges waiting for the owner.
// Each fact is a button that opens its full view ("usage", "team" or "plan"). Everything shown is plain words; a null
// answer from the bridge means an older NEXUS without that route, so the item is hidden and a calm notice replaces it.
import { useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, ClaudeAccountsInfo, UsageReport } from "../../api/bridge";
import type { Snapshot } from "../../api/types";
import "./TodayStrip.css";

/** Never refresh more often than this (the assignment fixes the cadence at 60 s). */
export const TODAY_REFRESH_MS = 60_000;
/** Shown when an older NEXUS has no usage routes, in place of the hidden items. */
export const USAGE_UNAVAILABLE = "Usage details need a newer NEXUS";

export type TodaySection = "usage" | "team" | "plan";

export interface TodayStripProps {
  bridge: Bridge;
  projectId: string;
  snapshot: Snapshot;
  onOpen: (section: TodaySection) => void;
}

/** The local day's start as ISO UTC, for the usage report's `since` bound. */
export function localMidnightIso(now: number = Date.now()): string {
  const start = new Date(now);
  start.setHours(0, 0, 0, 0);
  return start.toISOString();
}

/** A reported utilisation (a fraction) as a whole percent, clamped like the accounts panel. */
function percentOf(utilization: number): number {
  if (!Number.isFinite(utilization)) return 0;
  return Math.max(0, Math.min(100, Math.round(utilization * 100)));
}

/** "Claude 12% 5h · 34% wk", only the windows that were reported; null when there is nothing to show. */
export function claudeUsageText(info: ClaudeAccountsInfo | null): string | null {
  const active = info?.accounts.find((account) => account.active) ?? null;
  if (!active) return null;
  const parts: string[] = [];
  if (active.five_hour) parts.push(`${percentOf(active.five_hour.utilization)}% 5h`);
  if (active.seven_day) parts.push(`${percentOf(active.seven_day.utilization)}% wk`);
  return parts.length > 0 ? `Claude ${parts.join(" · ")}` : null;
}

/** A cost with two decimals ("$0.00" style), as the owner reads money. */
export function formatSpend(cost: number): string {
  return `$${cost.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** The worker role's cost for today, labelled as an estimate; null when the report or its cost is missing. */
export function deepseekSpendText(report: UsageReport | null): string | null {
  const cost = report?.by_role?.worker?.cost ?? null;
  if (cost === null || !Number.isFinite(cost)) return null;
  return `DeepSeek ${formatSpend(cost)} est.`;
}

/** "2 of 3 workers", or just the count when the cap is not configured. */
export function workersText(snapshot: Snapshot): string {
  const running = snapshot.tasks.filter((task) => task.state === "RUNNING").length;
  const max = snapshot.configured?.max_workers ?? null;
  return max !== null && max > 0 ? `${running} of ${max} workers` : `${running} workers`;
}

/** How many tasks are waiting for the owner to accept or merge them. */
export function mergesWaiting(snapshot: Snapshot): number {
  return snapshot.tasks.filter((task) => task.state === "ACCEPTED" || task.state === "WORKER_DONE").length;
}

export function TodayStrip({ bridge, projectId, snapshot, onOpen }: TodayStripProps): JSX.Element {
  const [accounts, setAccounts] = useState<ClaudeAccountsInfo | null>(null);
  const [usage, setUsage] = useState<UsageReport | null>(null);
  const [answered, setAnswered] = useState(false);
  const [accountUnavailable, setAccountUnavailable] = useState(false);
  const [usageUnavailable, setUsageUnavailable] = useState(false);

  useEffect(() => {
    let alive = true;
    setAccounts(null);
    setUsage(null);
    setAnswered(false);
    setAccountUnavailable(false);
    setUsageUnavailable(false);
    const load = async () => {
      const since = localMidnightIso();
      const [accountResult, usageResult] = await Promise.allSettled([
        bridge.claudeAccounts(),
        bridge.usageReport(projectId, { since }),
      ]);
      if (!alive) return;
      if (accountResult.status === "fulfilled") {
        setAccounts(accountResult.value);
        setAccountUnavailable(accountResult.value === null);
      }
      if (usageResult.status === "fulfilled") {
        setUsage(usageResult.value);
        setUsageUnavailable(usageResult.value === null);
      }
      setAnswered(true);
    };
    void load();
    const timer = setInterval(() => void load(), TODAY_REFRESH_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [bridge, projectId]);

  const claude = claudeUsageText(accounts);
  const spend = deepseekSpendText(usage);
  const merges = mergesWaiting(snapshot);
  const unavailable = answered && (accountUnavailable || usageUnavailable);

  return (
    <div className="today-strip" role="group" aria-label="Today">
      {claude && (
        <button type="button" className="btn ghost today-item" onClick={() => onOpen("usage")}>
          {claude}
        </button>
      )}
      {spend && (
        <button type="button" className="btn ghost today-item" onClick={() => onOpen("usage")}>
          {spend}
        </button>
      )}
      <button type="button" className="btn ghost today-item" onClick={() => onOpen("team")}>
        {workersText(snapshot)}
      </button>
      {merges > 0 && (
        <button type="button" className="btn ghost today-item" onClick={() => onOpen("plan")}>
          {merges === 1 ? "1 merge waiting" : `${merges} merges waiting`}
        </button>
      )}
      {unavailable && <span className="today-strip-note">{USAGE_UNAVAILABLE}</span>}
    </div>
  );
}
