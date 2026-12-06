import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent, Snapshot } from "../api/types";
import { QualityView } from "./QualityView";

afterEach(cleanup);

function event(seq: number, kind: string, over: Partial<DccEvent> = {}): DccEvent {
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: "2026-12-04T10:00:00Z",
    recorded_at_utc: "2026-12-04T10:00:00Z",
    project_id: "p1",
    mission_id: null,
    task_id: "T1",
    attempt: 1,
    run_id: null,
    source: "supervisor",
    actor_role: "supervisor",
    actor_id: null,
    provider: null,
    model: null,
    session_id: null,
    provenance: "supervisor_measured",
    visibility: "project_local",
    payload: {},
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

function transition(seq: number, fromState: string, toState: string, over: Partial<DccEvent> = {}): DccEvent {
  return event(seq, "task.transition", {
    payload: { from_state: fromState, to_state: toState, by: "supervisor" },
    ...over,
  });
}

function snapshot(): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "2026-12-04T18:00:00Z",
    supervisor: {
      running: true,
      pid: 42,
      last_tick: "2026-12-04T18:00:00Z",
      paused: false,
      stop_requested: false,
      runtime: "rt",
    },
    tasks: [],
    tasks_source: "sqlite (authoritative)",
    runs: [],
    head_seq: 6,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: null,
      architect_model: null,
      max_workers: 1,
      auto_architect: false,
      source: "test",
    },
  };
}

const events: DccEvent[] = [
  transition(1, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-04T10:02:00Z" }),
  transition(2, "REVIEWING", "MERGED", { observed_at_utc: "2026-12-04T17:40:00Z" }),
  transition(3, "WORKER_DONE", "CONTINUE", { task_id: "T7", observed_at_utc: "2026-12-04T12:00:00Z" }),
  event(4, "run.ended", {
    task_id: "T1",
    attempt: 1,
    observed_at_utc: "2026-12-04T11:00:00Z",
    payload: { exit_code: 0, duration_s: 42 },
  }),
  event(5, "legacy.worker_failed", {
    task_id: "T1",
    attempt: 1,
    observed_at_utc: "2026-12-04T11:00:00Z",
    payload: { ended_by: "timeout" },
  }),
  event(6, "error.provider", {
    observed_at_utc: "2026-12-04T12:30:00Z",
    payload: { category: "rate_limited" },
  }),
];

function panel(title: string): HTMLElement {
  const heading = screen.getByRole("heading", { name: title });
  const section = heading.closest("section");
  if (!section) throw new Error(`no panel for ${title}`);
  return section;
}


describe("QualityView", () => {
  it("renders the evidence cards with absolute counts and source lines", () => {
    const { container } = render(<QualityView events={events} snapshot={snapshot()} />);

    for (const title of ["Integration throughput", "Corrections after review", "Run outcomes", "Failures", "Test results",
                         "Run durations", "Gates & integrity"]) {
      expect(screen.getByRole("heading", { name: title })).toBeTruthy();
    }

    const merges = panel("Integration throughput");
    expect(within(merges).getByRole("img", { name: "Integration throughput: 2026-12-04: 2" })).toBeTruthy();
    expect(
      within(merges).getByText(
        "Source: 2 task.transition events (to MERGED), seq 1–2, 2026-12-04 10:02–17:40 UTC, from the 6 events retained in this view.",
      ),
    ).toBeTruthy();

    const reviews = panel("Corrections after review");
    expect(within(reviews).getByText("T7")).toBeTruthy();
    expect(within(reviews).getByText("1")).toBeTruthy();
    expect(
      within(reviews).getByText(
        /Source: 1 task\.transition event \(CONTINUE after review\), seq 3, 2026-12-04 12:00 UTC/,
      ),
    ).toBeTruthy();

    const outcomes = panel("Run outcomes");
    expect(within(outcomes).getByText("exit 0 · timeout")).toBeTruthy();
    expect(within(outcomes).getByText("Failed or stopped")).toBeTruthy();
    expect(
      within(outcomes).getByText(
        /Source: 2 events of kinds legacy\.worker_failed, run\.ended, seq 4–5, 2026-12-04 11:00 UTC/,
      ),
    ).toBeTruthy();

    const failurePanel = panel("Failures");
    // Human label first; the raw kind stays inspectable on the row.
    expect(within(failurePanel).getByText("Worker failed").closest("[title]")?.getAttribute("title")).toBe("legacy.worker_failed");
    expect(within(failurePanel).getByText("Provider error").closest("[title]")?.getAttribute("title")).toBe("error.provider");
    expect(
      within(failurePanel).getByText(
        /Source: 2 events of kinds error\.provider, legacy\.worker_failed, seq 5–6/,
      ),
    ).toBeTruthy();

    expect(panel("Test results").textContent).toContain("No test receipts recorded yet");

    expect(container.textContent ?? "").not.toContain("%");
  });

  it("shows absolute KPI counts: integrated tasks, first pass, corrections, failures, receipts", () => {
    render(<QualityView events={events} snapshot={snapshot()} />);
    const kpi = (label: string) => screen.getByText(label, { selector: ".kpi-label" }).closest(".kpi") as HTMLElement;
    expect(kpi("Integrated tasks").querySelector(".kpi-value")?.textContent).toBe("1"); // T1 merged twice: one task
    expect(kpi("Integrated first pass").querySelector(".kpi-value")?.textContent).toBe("1of 1");
    expect(kpi("Corrections").querySelector(".kpi-value")?.textContent).toBe("1");
    expect(kpi("Failures").querySelector(".kpi-value")?.textContent).toBe("2");
    expect(kpi("Test receipts").querySelector(".kpi-value")?.textContent).toBe("0");
  });

  it("gives every chart an accessible text alternative listing the values", () => {
    render(<QualityView events={events} snapshot={snapshot()} />);
    expect(screen.getByRole("img", { name: "Integration throughput: 2026-12-04: 2" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Corrections after review: T7: 1" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Run outcomes: exit 0 · timeout: 1" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Failures: Worker failed: 1; Provider error: 1" })).toBeTruthy();
  });

  it("labels test receipts as worker-reported or principal-verified and renders commands as text", () => {
    const receipts = [
      event(10, "test.result", { task_id: "T2", actor_role: "worker", provenance: "provider_reported",
        payload: { command: "<img src=x onerror=alert(1)>", exit_code: 1, passed: 3, failed: 2 } }),
      event(11, "test.result", { task_id: "T2", actor_role: "principal", provenance: "principal_verified",
        payload: { command: "pytest -q", exit_code: 0, passed: 5 } }),
    ];
    const { container } = render(<QualityView events={receipts} snapshot={snapshot()} />);
    const card = panel("Test results");
    expect(within(card).getByText("Worker-reported")).toBeTruthy();
    expect(within(card).getByText("Principal-verified")).toBeTruthy();
    expect(within(card).getByText("3 passed · 2 failed")).toBeTruthy();
    expect(within(card).getByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
    expect(within(card).getByText(/Source: 2 test\.result events, seq 10–11/)).toBeTruthy();
    expect(screen.getByText("1 passed · 1 failed · 0 unknown")).toBeTruthy();
    expect(within(card).getByText("1 worker-reported")).toBeTruthy();
    expect(within(card).getByText("1 principal-verified")).toBeTruthy();
  });

  it("counts unknown receipts as their own class and failed receipts as failures (D3, D4)", () => {
    const receipts = [
      event(10, "test.result", { payload: { command: "pytest", exit_code: 0, passed: 6 } }),
      event(11, "test.result", { payload: { command: "vitest", exit_code: 1, passed: 2, failed: 3 } }),
      event(12, "test.result", { payload: { command: "tsc", passed: 4 } }),
    ];
    render(<QualityView events={receipts} snapshot={snapshot()} />);

    const kpi = (label: string) => screen.getByText(label, { selector: ".kpi-label" }).closest(".kpi") as HTMLElement;
    expect(kpi("Test receipts").querySelector(".kpi-value")?.textContent).toBe("3");
    expect(kpi("Test receipts").querySelector(".kpi-sub")?.textContent).toBe("1 passed · 1 failed · 1 unknown");
    // Unknown is never folded into "passed": one passed receipt, one unknown.
    expect(kpi("Failures").querySelector(".kpi-value")?.textContent).toBe("1");

    const card = panel("Test results");
    expect(within(card).getByText("1 passed")).toBeTruthy();
    expect(within(card).getByText("1 failed")).toBeTruthy();
    expect(within(card).getByText("1 unknown")).toBeTruthy();
    const failuresCard = panel("Failures");
    expect(within(failuresCard).getByText("Failed test receipts")).toBeTruthy();
    expect(
      within(failuresCard).getByText(/Source: 1 test\.result event, seq 11/),
    ).toBeTruthy();
  });

  it("shows run durations from the snapshot's recorded start and end times only", () => {
    const snap = snapshot();
    const run = (id: string, started: string | null, ended: string | null) => ({
      run_id: id, task_id: "T1", attempt: 1, role: "worker", provider: null, model: null, session_id: null,
      started_utc: started, ended_utc: ended, exit_code: null, last_seq: 1 });
    snap.runs = [run("a", "2026-12-04T10:00:00Z", "2026-12-04T10:03:00Z"), run("b", "2026-12-04T10:00:00Z", null)];
    render(<QualityView events={events} snapshot={snap} />);
    const card = panel("Run durations");
    expect(within(card).getByText(/1 finished run · shortest 3m 0s · longest 3m 0s/)).toBeTruthy();
    expect(within(card).getByText(/1 running or without recorded times not counted/)).toBeTruthy();
  });

  it("drills down to the contributing event seqs behind a figure", () => {
    render(<QualityView events={events} snapshot={snapshot()} />);
    const merges = panel("Integration throughput");
    fireEvent.click(within(merges).getByRole("button", { name: "Show events" }));

    const list = within(merges).getByRole("list", { name: "Contributing events for Integration throughput" });
    expect(within(list).getByText("#1")).toBeTruthy();
    expect(within(list).getByText("#2")).toBeTruthy();
    expect(within(merges).getByRole("button", { name: "Hide events" })).toBeTruthy();

    fireEvent.click(within(merges).getByRole("button", { name: "Hide events" }));
    expect(within(merges).queryByRole("list", { name: "Contributing events for Integration throughput" })).toBeNull();
  });

  it("shows every empty state when no events are retained", () => {
    const { container } = render(<QualityView events={[]} snapshot={snapshot()} />);
    expect(screen.getByText("No merges in the retained events")).toBeTruthy();
    expect(screen.getByText("No corrections after review in the retained events")).toBeTruthy();
    expect(screen.getByText("No completed runs in the retained events")).toBeTruthy();
    expect(screen.getByText("No failures in the retained events")).toBeTruthy();
    expect(screen.getByText("No test receipts recorded yet")).toBeTruthy();
    expect(screen.getByText("No finished runs with recorded times")).toBeTruthy();
    expect(screen.queryAllByRole("button", { name: "Show events" })).toHaveLength(0);
    expect(container.textContent ?? "").not.toContain("Source:");
    expect(container.textContent ?? "").not.toContain("%");
  });

  it("keeps unknown integrity facts visibly unknown without a snapshot", () => {
    render(<QualityView events={[]} />);
    const card = panel("Gates & integrity");
    expect(within(card).getAllByText("unknown").length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText("Run timings unavailable")).toBeTruthy();
  });
});
