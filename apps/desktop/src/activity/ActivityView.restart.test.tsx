// N14: view-level proof that a deploy's supervisor/API stop/start burst is one expandable Activity row, while an
// isolated restart stays its own row. Lives beside the grouping logic so the view's own test file stays untouched.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent } from "../api/types";
import { ActivityView } from "../views/ActivityView";

afterEach(cleanup);

const event = (seq: number, over: Partial<DccEvent> = {}): DccEvent => ({
  seq,
  event_id: `e${seq}`,
  kind: "task.created",
  observed_at_utc: "2026-01-01T00:00:00Z",
  recorded_at_utc: "2026-01-01T00:00:00Z",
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
});

const at = (s: number) => new Date(Date.parse("2026-01-01T00:00:00Z") + s * 1000).toISOString();
const lifecycle = (seq: number, kind: string, s: number) =>
  event(seq, { kind, actor_role: "supervisor", task_id: null, observed_at_utc: at(s) });

// Timeline entries only (day separators are presentational; expanded raw events are a nested list).
const entries = () => ([...screen.getByRole("list", { name: "Events" }).children] as HTMLElement[])
  .filter((li) => li.tagName === "LI" && li.getAttribute("role") !== "presentation");

describe("Activity restart churn (N14)", () => {
  it("collapses a deploy burst into one row that expands to the individual events", () => {
    render(<ActivityView events={[
      lifecycle(1, "legacy.supervisor_stopped", 0),
      lifecycle(2, "legacy.api_stopped", 4),
      lifecycle(3, "legacy.api_started", 11),
      lifecycle(4, "legacy.supervisor_started", 18),
    ]} />);

    expect(screen.getByText("4 of 4 events")).toBeTruthy();
    expect(entries()).toHaveLength(1);
    expect(screen.getByText("NEXUS was updated and restarted (2 services)")).toBeTruthy();
    expect(screen.getByText("the supervisor and the local API")).toBeTruthy();

    fireEvent.click(within(entries()[0]).getByRole("button", { expanded: false }));
    const raw = screen.getByRole("list", { name: "Raw events for NEXUS was updated and restarted (2 services)" });
    expect(within(raw).getAllByRole("listitem")).toHaveLength(4);
    expect(within(raw).getByText("#1")).toBeTruthy();
    expect(within(raw).getByText("#4")).toBeTruthy();
  });

  it("keeps an isolated restart as its own row", () => {
    render(<ActivityView events={[lifecycle(1, "legacy.supervisor_started", 0)]} />);

    expect(screen.getByText("1 of 1 events")).toBeTruthy();
    expect(entries()).toHaveLength(1);
    expect(screen.getByText("Supervisor started")).toBeTruthy();
    expect(screen.queryByText(/NEXUS was updated and restarted/)).toBeNull();

    fireEvent.click(within(entries()[0]).getByRole("button", { expanded: false }));
    const raw = screen.getByRole("list", { name: "Raw events for Supervisor started" });
    expect(within(raw).getAllByRole("listitem")).toHaveLength(1);
  });
});
