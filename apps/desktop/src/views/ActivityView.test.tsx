import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent } from "../api/types";
import { ActivityView, filterEvents, visibleRange, type ActivityFilter } from "./ActivityView";
// Vite raw import so the test can assert the component source never uses HTML injection.
// @ts-ignore -- no node type declarations in this workspace; Vite resolves the ?raw suffix.
import activitySource from "./ActivityView.tsx?raw";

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

const filter = (over: Partial<ActivityFilter> = {}): ActivityFilter => ({
  family: null,
  taskId: null,
  actorRole: null,
  provenance: null,
  ...over,
});

describe("visibleRange", () => {
  it("starts at the top with overscan before the first visible row", () => {
    expect(visibleRange(10000, 0, 480, 24, 10)).toEqual([0, 30]);
  });

  it("renders a bounded window around the middle", () => {
    expect(visibleRange(10000, 24 * 5000, 480, 24, 10)).toEqual([4990, 5030]);
  });

  it("clamps at the end of the list", () => {
    expect(visibleRange(10000, 24 * 9999, 480, 24, 10)).toEqual([9989, 10000]);
  });

  it("clamps overscan to the event count", () => {
    expect(visibleRange(5, 0, 480, 24, 10)).toEqual([0, 5]);
  });

  it("returns an empty range for no events", () => {
    expect(visibleRange(0, 0, 480, 24, 10)).toEqual([0, 0]);
  });
});

describe("filterEvents", () => {
  const events = [
    event(1, { kind: "task.created", task_id: "T1", actor_role: "supervisor", provenance: "supervisor_measured" }),
    event(2, { kind: "task.transition", task_id: "T2", actor_role: "supervisor", provenance: "supervisor_measured" }),
    event(3, { kind: "legacy.scope_wait", task_id: null, actor_role: "principal", provenance: "owner_stated" }),
    event(4, { kind: "run.ended", task_id: "T1", actor_role: "worker", provenance: "provider_reported" }),
  ];

  it("filters by kind family (text before the first dot)", () => {
    expect(filterEvents(events, filter({ family: "legacy" })).map((e) => e.seq)).toEqual([3]);
    expect(filterEvents(events, filter({ family: "task" })).map((e) => e.seq)).toEqual([1, 2]);
  });

  it("filters by task, including the no-task option", () => {
    expect(filterEvents(events, filter({ taskId: "T1" })).map((e) => e.seq)).toEqual([1, 4]);
    expect(filterEvents(events, filter({ taskId: "(no task)" })).map((e) => e.seq)).toEqual([3]);
  });

  it("filters by actor role and provenance", () => {
    expect(filterEvents(events, filter({ actorRole: "worker" })).map((e) => e.seq)).toEqual([4]);
    expect(filterEvents(events, filter({ provenance: "owner_stated" })).map((e) => e.seq)).toEqual([3]);
  });

  it("combines filters with AND semantics", () => {
    expect(
      filterEvents(events, filter({ family: "task", taskId: "T2", actorRole: "supervisor" })).map((e) => e.seq),
    ).toEqual([2]);
    expect(filterEvents(events, filter({ family: "task", actorRole: "worker" }))).toEqual([]);
  });

  it("returns the input unchanged for an empty filter", () => {
    expect(filterEvents(events, filter())).toEqual(events);
  });
});

describe("ActivityView", () => {
  it("renders only the visible window for 10 000 events", () => {
    const events = Array.from({ length: 10000 }, (_, i) =>
      event(i + 1, { kind: i % 2 === 0 ? "task.created" : "run.ended" }),
    );
    render(<ActivityView events={events} />);

    const list = screen.getByRole("list", { name: "Events" });
    const bound = Math.ceil(480 / 24) + 2 * 10 + 1;
    expect(screen.getAllByRole("listitem").length).toBeLessThanOrEqual(bound);
    // Newest first: seq 10000 is the first row at scrollTop 0.
    expect(screen.getByText("#10000")).toBeTruthy();

    fireEvent.scroll(list, { target: { scrollTop: 24 * 5000 } });

    expect(screen.getByText("#5000")).toBeTruthy();
    expect(screen.queryByText("#10000")).toBeNull();
    expect(screen.getAllByRole("listitem").length).toBeLessThanOrEqual(bound);
  });

  it("updates the count line and rows when a filter is selected", () => {
    const events = [
      event(1, { kind: "<b>bold</b>", task_id: "<script>alert(1)</script>", actor_role: "worker", model: "m1" }),
      event(2, { kind: "task.created", task_id: null, actor_role: "supervisor" }),
      event(3, { kind: "legacy.scope_wait", task_id: "T2", actor_role: "worker" }),
      event(4, { kind: "run.ended", task_id: "T1", actor_role: "supervisor" }),
    ];
    const { container } = render(<ActivityView events={events} />);

    expect(screen.getByText("4 of 4 events")).toBeTruthy();
    // Untrusted text is rendered literally, not parsed as markup.
    const list = screen.getByRole("list", { name: "Events" });
    expect(within(list).getByText("<b>bold</b>").tagName).toBe("SPAN");
    expect(within(list).getByText("<script>alert(1)</script>").tagName).toBe("SPAN");
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();

    fireEvent.change(screen.getByLabelText("Actor role"), { target: { value: "worker" } });

    expect(screen.getByText("2 of 4 events")).toBeTruthy();
    const rows = screen.getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(screen.getByText("#3")).toBeTruthy();
    expect(screen.getByText("#1")).toBeTruthy();
    expect(screen.queryByText("#4")).toBeNull();
  });

  it("derives filter options from the events and deduplicates seqs", () => {
    const events = [
      event(1, { kind: "legacy.scope_wait", task_id: null }),
      event(1, { kind: "legacy.scope_wait", task_id: null }),
      event(2, { kind: "task.created", task_id: "T9" }),
    ];
    render(<ActivityView events={events} />);

    expect(screen.getByText("2 of 2 events")).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    const task = screen.getByLabelText("Task") as HTMLSelectElement;
    expect([...task.options].map((o) => o.value)).toEqual(["all", "T9", "(no task)"]);
    const family = screen.getByLabelText("Kind family") as HTMLSelectElement;
    expect([...family.options].map((o) => o.value)).toEqual(["all", "legacy", "task"]);
  });

  it("does not use HTML injection in the component source", () => {
    expect(activitySource).not.toContain("dangerouslySetInnerHTML");
    expect(activitySource).not.toContain("innerHTML");
  });
});
