import { describe, expect, it } from "vitest";
import type { DccEvent } from "../api/types";
import {
  COST_NOT_REPORTED, costBasisLabel, costTotals, groupByProvider, groupByRun, groupByTask, localDayOf,
  tokenTotals, usageObservations, usageReport,
} from "./model";

/** Fixed local noon so "today" is the local day of the fixture timestamps, independent of the host timezone. */
const NOW = new Date(2026, 4, 15, 12, 0, 0, 0);
const atLocal = (year: number, month: number, day: number, hour = 12): string =>
  new Date(year, month, day, hour).toISOString();
const TODAY = atLocal(2026, 4, 15);
const YESTERDAY = atLocal(2026, 4, 14);

function event(seq: number, iso: string, payload: Record<string, unknown>, over: Partial<DccEvent> = {}): DccEvent {
  return {
    seq,
    event_id: `e${seq}`,
    kind: "usage.observed",
    observed_at_utc: iso,
    recorded_at_utc: iso,
    project_id: "p1",
    mission_id: null,
    task_id: "T1",
    attempt: 1,
    run_id: "R1",
    source: "claude",
    actor_role: "worker",
    actor_id: null,
    provider: "claude",
    model: "claude-opus-5-5",
    session_id: null,
    provenance: "provider_reported",
    visibility: "project_local",
    payload,
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

const allTokens = (input: number, output: number, reasoning: number, cacheRead: number, cacheWrite: number) => ({
  cost_basis: "provider_reported", input_tokens: input, output_tokens: output, reasoning_tokens: reasoning,
  cache_read_tokens: cacheRead, cache_write_tokens: cacheWrite,
});

describe("usage model", () => {
  it("aggregates per run, per task and per provider, and splits today from the whole project", () => {
    const events: DccEvent[] = [
      event(1, YESTERDAY, { ...allTokens(50, 10, 1, 5, 2), cost_basis: "estimated_subscription" }),
      event(2, TODAY, {
        ...allTokens(100, 20, 1, 5, 2), cost_basis: "provider_reported", cost: 0.1, currency: "USD",
      }),
      event(3, TODAY, { ...allTokens(7, 3, 0, 0, 0), cost_basis: "provider_reported", cost: 0.002 }, {
        task_id: "T2", run_id: "R2", provider: "kilo", source: "kilo", model: "deepseek/deepseek-flash",
      }),
    ];
    const report = usageReport(events, NOW.getTime());

    expect(report.todayKey).toBe(localDayOf(NOW.getTime()));
    expect(report.observations.map((o) => o.seq)).toEqual([1, 2, 3]);
    expect(report.retained).toBe(3);

    // Today: events 2 and 3 only.
    expect(report.today.observations).toBe(2);
    expect(report.today.input).toBe(107);
    expect(report.today.output).toBe(23);
    expect(report.today.reasoning).toBe(1);
    expect(report.today.cacheRead).toBe(5);
    expect(report.today.cacheWrite).toBe(2);

    // Project: all retained usage observations.
    expect(report.project.observations).toBe(3);
    expect(report.project.input).toBe(157);
    expect(report.project.output).toBe(33);
    expect(report.project.reasoning).toBe(2);

    // Per run: R1 has both days; R2 one event.
    expect(report.byRun.map((r) => [r.label, r.observations, r.tokens.input])).toEqual([
      ["R1", 2, 150],
      ["R2", 1, 7],
    ]);
    // Per task: T1 and T2.
    expect(report.byTask.map((r) => [r.label, r.observations, r.tokens.input])).toEqual([
      ["T1", 2, 150],
      ["T2", 1, 7],
    ]);
    // Per provider/harness.
    expect(report.byProvider.map((r) => [r.label, r.observations, r.tokens.input])).toEqual([
      ["claude", 2, 150],
      ["kilo", 1, 7],
    ]);
    expect(report.byRun[0].detail).toBe("claude · claude-opus-5-5");
  });

  it("sums cost only as reported, labels each basis, and keeps bases and currencies apart", () => {
    const events: DccEvent[] = [
      event(1, TODAY, { cost_basis: "provider_reported", cost: 0.1, currency: "USD" }),
      event(2, TODAY, { cost_basis: "provider_reported", cost: 0.2, currency: "USD" }),
      event(3, TODAY, { cost_basis: "provider_reported", cost: 0.002 }),          // Kilo: no currency key
      event(4, TODAY, { cost_basis: "estimated_subscription", cost: 2 }),
      event(5, TODAY, { cost_basis: "unknown", cost: 0.5 }),
      event(6, TODAY, { cost_basis: "provider_reported" }),                       // no cost reported
    ];
    const report = usageReport(events, NOW.getTime());

    expect(report.projectCost.observations).toBe(5);
    expect(report.projectCost.groups).toHaveLength(4); // provider_reported USD, provider_reported (none),
    // estimated_subscription (none), unknown (none) — the currency-less number is never added to USD.
    const byKey = (basis: string, currency: string | null) =>
      report.projectCost.groups.find((g) => g.basis === basis && g.currency === currency);
    expect(byKey("provider_reported", "USD")?.amount).toBeCloseTo(0.3, 10);
    expect(byKey("provider_reported", "USD")?.observations).toBe(2);
    expect(byKey("provider_reported", null)?.amount).toBeCloseTo(0.002, 10);
    expect(byKey("estimated_subscription", null)?.amount).toBeCloseTo(2, 10);
    expect(byKey("unknown", null)?.amount).toBeCloseTo(0.5, 10);

    expect(costBasisLabel("provider_reported")).toBe("provider reported");
    expect(costBasisLabel("estimated_subscription")).toBe("provider estimate (subscription, not billed)");
    expect(costBasisLabel("unknown")).toBe("cost basis unknown");
    expect(COST_NOT_REPORTED).toBe("cost not reported by this provider");
  });

  it("keeps missing token fields unknown instead of 0 and ignores garbage numbers", () => {
    const events: DccEvent[] = [
      event(1, TODAY, {
        cost_basis: "unknown",
        input_tokens: 10,
        output_tokens: "20",                 // numeric string: not coerced
        reasoning_tokens: -5,                // negative: ignored
        cache_read_tokens: Number.NaN,       // non-finite: ignored
        cache_write_tokens: Number.POSITIVE_INFINITY,
      }),
      event(2, TODAY, { cost_basis: "unknown", input_tokens: 5 }),
    ];
    const observations = usageObservations(events);
    expect(observations[0].inputTokens).toBe(10);
    expect(observations[0].outputTokens).toBeNull();
    expect(observations[0].reasoningTokens).toBeNull();
    expect(observations[0].cacheReadTokens).toBeNull();
    expect(observations[0].cacheWriteTokens).toBeNull();

    const totals = tokenTotals(observations);
    expect(totals.input).toBe(15);
    expect(totals.output).toBeNull();
    expect(totals.reasoning).toBeNull();
    expect(totals.cacheRead).toBeNull();
    expect(totals.cacheWrite).toBeNull();

    // A single observation with a real 0 reports 0; absent is never folded into it.
    const zeros = tokenTotals(usageObservations([
      event(3, TODAY, {
        cost_basis: "unknown", input_tokens: 0, output_tokens: 0, reasoning_tokens: 0,
        cache_read_tokens: 0, cache_write_tokens: 0,
      }),
    ]));
    expect(zeros).toMatchObject({ input: 0, output: 0, reasoning: 0, cacheRead: 0, cacheWrite: 0 });
  });

  it("ignores invalid cost numbers and treats an invalid basis as unknown", () => {
    const events: DccEvent[] = [
      event(1, TODAY, { cost_basis: "provider_reported", cost: -1 }),
      event(2, TODAY, { cost_basis: "provider_reported", cost: Number.NaN }),
      event(3, TODAY, { cost_basis: "guess", cost: 0.25 }),
      event(4, TODAY, { cost: 0.75 }),
    ];
    const report = usageReport(events, NOW.getTime());
    expect(report.projectCost.observations).toBe(2);
    expect(report.projectCost.groups).toEqual([
      { basis: "unknown", currency: null, amount: 1, observations: 2 },
    ]);
  });

  it("falls back to the event source for the provider and names unknown groups", () => {
    const events: DccEvent[] = [
      event(1, TODAY, { cost_basis: "unknown", input_tokens: 1 }, { provider: null, source: "codex", run_id: null, task_id: null }),
    ];
    const observations = usageObservations(events);
    expect(observations[0].provider).toBe("codex");
    expect(groupByProvider(observations).map((r) => r.label)).toEqual(["codex"]);
    expect(groupByRun(observations).map((r) => r.label)).toEqual(["run unknown"]);
    expect(groupByTask(observations).map((r) => r.label)).toEqual(["task unknown"]);
  });

  it("returns an empty, all-unknown report when nothing was observed", () => {
    const report = usageReport([], NOW.getTime());
    expect(report.observations).toEqual([]);
    expect(report.byRun).toEqual([]);
    expect(report.byTask).toEqual([]);
    expect(report.byProvider).toEqual([]);
    expect(report.project).toMatchObject({ observations: 0, input: null, output: null, reasoning: null });
    expect(report.today).toMatchObject({ observations: 0, input: null, output: null, reasoning: null });
    expect(report.projectCost).toEqual({ groups: [], observations: 0 });
    expect(report.from).toBeNull();
    expect(report.to).toBeNull();
    expect(costTotals([])).toEqual({ groups: [], observations: 0 });
  });

  it("ignores non-usage events and keeps the reported evidence span", () => {
    const events: DccEvent[] = [
      event(1, YESTERDAY, { cost_basis: "unknown", input_tokens: 1 }),
      event(2, TODAY, { cost_basis: "unknown", input_tokens: 2 }),
      event(3, TODAY, {}, { kind: "run.ended" }),
    ];
    const report = usageReport(events, NOW.getTime());
    expect(report.observations).toHaveLength(2);
    expect(report.retained).toBe(3);
    expect(report.from).toBe(YESTERDAY);
    expect(report.to).toBe(TODAY);
  });
});
