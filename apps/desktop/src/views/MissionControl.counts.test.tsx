import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { MissionControl } from "./MissionControl";
import { QualityView } from "./QualityView";

afterEach(cleanup);

function ev(seq: number, kind: string, over: Partial<DccEvent> = {}): DccEvent {
  const stamp = `2026-12-06T12:00:${String(seq % 60).padStart(2, "0")}Z`;
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: stamp,
    recorded_at_utc: stamp,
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
    provenance: "provider_reported",
    visibility: "project_local",
    payload: {},
    raw_ref: null,
    has_content: false,
    ...over,
  };
}

const passed = (seq: number) => ev(seq, "test.result", { payload: { command: "pytest", exit_code: 0, passed: 5 } });
/** Unknown: counts were reported but no decisive exit code was recorded. */
const unknown = (seq: number) => ev(seq, "test.result", { payload: { command: "tsc", passed: 3 } });
const failed = (seq: number) => ev(seq, "test.result", {
  payload: { command: "vitest", exit_code: 1, passed: 2, failed: 1 },
});

/** Mixed fixture used for both views: exactly one passed, one failed and one unknown receipt. */
const mixedReceipts = [passed(1), failed(2), unknown(3)];

function snapshot(tasks: TaskView[] = []): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "2026-12-06T12:05:00Z",
    supervisor: {
      running: true,
      pid: 4242,
      last_tick: "2026-12-06T12:05:00Z",
      paused: false,
      stop_requested: false,
      runtime: "python 3.12",
    },
    tasks,
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: 10,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: "deepseek/deepseek-flash",
      architect_model: "opus",
      max_workers: 3,
      auto_architect: false,
      source: "configuration, not an observation",
    },
  };
}

function kpi(label: string): HTMLElement {
  return screen.getByText(label, { selector: ".kpi-label" }).closest(".kpi") as HTMLElement;
}
const kpiValue = (label: string) => kpi(label).querySelector(".kpi-value")?.textContent;
const kpiSub = (label: string) => kpi(label).querySelector(".kpi-sub")?.textContent;

function renderMission(events: DccEvent[]): ReturnType<typeof render> {
  return render(
    <MissionControl snapshot={snapshot()} events={events} liveSeqs={new Set()} onOpen={vi.fn()} />,
  );
}

describe("test receipt counts are one classification (D3)", () => {
  it("renders identical passed, failed, unknown and total numbers in Mission Control and Quality", () => {
    const mission = renderMission(mixedReceipts);
    expect(kpiValue("Test receipts")).toBe("3");
    expect(kpiSub("Test receipts")).toBe("1 passed · 1 failed · 1 unknown");
    mission.unmount();

    render(<QualityView events={mixedReceipts} snapshot={snapshot()} />);
    expect(kpiValue("Test receipts")).toBe("3");
    expect(kpiSub("Test receipts")).toBe("1 passed · 1 failed · 1 unknown");

    const card = screen.getByRole("heading", { name: "Test results" }).closest("section") as HTMLElement;
    expect(within(card).getByText("1 passed")).toBeTruthy();
    expect(within(card).getByText("1 failed")).toBeTruthy();
    expect(within(card).getByText("1 unknown")).toBeTruthy();
  });

  it("never counts an unknown receipt as passing", () => {
    const mission = renderMission([unknown(1)]);
    expect(kpiValue("Test receipts")).toBe("1");
    expect(kpiSub("Test receipts")).toBe("0 passed · 0 failed · 1 unknown");
    mission.unmount();

    render(<QualityView events={[unknown(1)]} snapshot={snapshot()} />);
    expect(kpiSub("Test receipts")).toBe("0 passed · 0 failed · 1 unknown");
  });
});

describe("failed receipts are attention items and failures (D4)", () => {
  it("raises the attention count and names the failed receipts", () => {
    renderMission([passed(1), failed(2), failed(3), failed(4)]);

    expect(Number(kpiValue("Attention items"))).toBeGreaterThan(0);
    expect(kpiSub("Attention items")).toBe("3 failed test receipts");

    const attention = screen.getByRole("region", { name: "Needs attention" });
    expect(within(attention).getByText("3 failed test receipts")).toBeTruthy();
    expect(screen.queryByText("No failures, holds or drift.")).toBeNull();
  });

  it("keeps the existing all-clear text when nothing failed", () => {
    renderMission([passed(1), unknown(2)]);

    expect(kpiValue("Attention items")).toBe("0");
    expect(kpiSub("Attention items")).toBe("no failures, holds or drift");
    expect(screen.getByText("No failures, holds or drift.")).toBeTruthy();
  });

  it("counts failed receipts in the Quality Failures figure and names them in its card", () => {
    render(<QualityView events={[failed(2), failed(3), failed(4)]} snapshot={snapshot()} />);
    expect(kpiValue("Failures")).toBe("3");

    const card = screen.getByRole("heading", { name: "Failures" }).closest("section") as HTMLElement;
    expect(within(card).getByText("Failed test receipts")).toBeTruthy();
  });

  it("keeps Failures at zero when only passed and unknown receipts exist (legitimate path)", () => {
    render(<QualityView events={[passed(1), unknown(2)]} snapshot={snapshot()} />);
    expect(kpiValue("Failures")).toBe("0");
    expect(screen.getByText("No failures in the retained events")).toBeTruthy();
  });
});
