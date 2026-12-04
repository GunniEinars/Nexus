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
  it("renders the four evidence panels with absolute counts and source lines", () => {
    const { container } = render(<QualityView events={events} snapshot={snapshot()} />);

    for (const title of ["Merges per day", "Corrections after review", "Run outcomes", "Failures", "Test results"]) {
      expect(screen.getByRole("heading", { name: title })).toBeTruthy();
    }

    const merges = panel("Merges per day");
    expect(within(merges).getByText("2")).toBeTruthy();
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
    expect(within(outcomes).getByText("0 · timeout")).toBeTruthy();
    expect(
      within(outcomes).getByText(
        /Source: 2 events of kinds legacy\.worker_failed, run\.ended, seq 4–5, 2026-12-04 11:00 UTC/,
      ),
    ).toBeTruthy();

    const failurePanel = panel("Failures");
    expect(within(failurePanel).getByText("legacy.worker_failed")).toBeTruthy();
    expect(within(failurePanel).getByText("error.provider")).toBeTruthy();
    expect(
      within(failurePanel).getByText(
        /Source: 2 events of kinds error\.provider, legacy\.worker_failed, seq 5–6/,
      ),
    ).toBeTruthy();

    expect(panel("Test results").textContent).toContain("No test receipts recorded yet");

    expect(container.textContent ?? "").not.toContain("%");
  });

  it("gives every chart an accessible text alternative listing the values", () => {
    render(<QualityView events={events} snapshot={snapshot()} />);
    expect(screen.getByRole("img", { name: "Merges per day: 2026-12-04: 2" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Corrections after review: T7: 1" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Run outcomes: 0 · timeout: 1" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Failures: legacy.worker_failed: 1; error.provider: 1" })).toBeTruthy();
  });

  it("drills down to the contributing event seqs behind a figure", () => {
    render(<QualityView events={events} snapshot={snapshot()} />);
    const merges = panel("Merges per day");
    fireEvent.click(within(merges).getByRole("button", { name: "Show events" }));

    const list = within(merges).getByRole("list", { name: "Contributing events for Merges per day" });
    expect(within(list).getByText("#1")).toBeTruthy();
    expect(within(list).getByText("#2")).toBeTruthy();
    expect(within(merges).getByRole("button", { name: "Hide events" })).toBeTruthy();

    fireEvent.click(within(merges).getByRole("button", { name: "Hide events" }));
    expect(within(merges).queryByRole("list", { name: "Contributing events for Merges per day" })).toBeNull();
  });

  it("shows every empty state when no events are retained", () => {
    const { container } = render(<QualityView events={[]} snapshot={snapshot()} />);
    expect(screen.getByText("No merges in the retained events")).toBeTruthy();
    expect(screen.getByText("No corrections after review in the retained events")).toBeTruthy();
    expect(screen.getByText("No completed runs in the retained events")).toBeTruthy();
    expect(screen.getByText("No failures in the retained events")).toBeTruthy();
    expect(screen.getByText("No test receipts recorded yet")).toBeTruthy();
    expect(screen.queryAllByRole("button", { name: "Show events" })).toHaveLength(0);
    expect(container.textContent ?? "").not.toContain("Source:");
    expect(container.textContent ?? "").not.toContain("%");
  });
});
