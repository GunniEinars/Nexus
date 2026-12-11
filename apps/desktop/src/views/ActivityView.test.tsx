import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { DccEvent } from "../api/types";
import { ActivityView, PAGE, filterEvents, visibleRange, type ActivityFilter } from "./ActivityView";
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
  // Timeline entries only (day separators are presentational; expanded raw events are a nested list).
  const entries = () => ([...screen.getByRole("list", { name: "Events" }).children] as HTMLElement[])
    .filter((li) => li.tagName === "LI" && li.getAttribute("role") !== "presentation");

  it("renders a bounded page of entries for 10 000 events, newest first, and pages older entries on request", () => {
    const events = Array.from({ length: 10000 }, (_, i) =>
      event(i + 1, { kind: i % 2 === 0 ? "task.created" : "run.ended" }),
    );
    render(<ActivityView events={events} />);

    // run.ended (clean exit) is a low-level step: hidden by default and said so.
    expect(screen.getByText("5,000 of 10,000 events")).toBeTruthy();
    expect(screen.getByText("5,000 low-level steps hidden")).toBeTruthy();
    expect(entries().length).toBe(PAGE);

    // Newest first: the first entry's raw evidence is seq 9999 (the newest task.created).
    fireEvent.click(within(entries()[0]).getByRole("button", { expanded: false }));
    expect(screen.getByText("#9999")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: `Show ${PAGE} older entries` }));
    expect(entries().length).toBe(2 * PAGE);
  }, 30_000);  // explicit budget: this test is CPU-heavy and failed only under machine load (owner-decisions #9)

  it("updates the count line and rows when a filter is selected", () => {
    const events = [
      event(1, { kind: "<b>bold</b>", task_id: "<script>alert(1)</script>", actor_role: "worker", model: "m1",
                 payload: { note: "<img src=x onerror=alert(1)>" } }),
      event(2, { kind: "task.created", task_id: null, actor_role: "supervisor" }),
      event(3, { kind: "legacy.scope_wait", task_id: "T2", actor_role: "worker" }),
      event(4, { kind: "run.ended", task_id: "T1", actor_role: "supervisor" }),
    ];
    const { container } = render(<ActivityView events={events} />);

    expect(screen.getByText("3 of 4 events")).toBeTruthy();
    expect(screen.getByText("1 low-level step hidden")).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "Show low-level steps" }));
    expect(screen.getByText("4 of 4 events")).toBeTruthy();

    // Untrusted text is rendered literally, not parsed as markup — in titles, chips and the raw inspection.
    const list = screen.getByRole("list", { name: "Events" });
    expect(within(list).getByText("<b>bold</b>").tagName).toBe("SPAN");
    expect(within(list).getByText("<script>alert(1)</script>").tagName).toBe("SPAN");
    fireEvent.click(within(list).getByText("<b>bold</b>"));
    const raw = within(list).getByRole("list", { name: "Raw events for <b>bold</b>" });
    expect(within(raw).getByText("<b>bold</b>").tagName).toBe("SPAN");
    expect(within(raw).getByText("#1")).toBeTruthy();
    expect(within(raw).getByText("supervisor_measured")).toBeTruthy();
    expect(within(raw).getByText(/<img src=x onerror=alert\(1\)>/).tagName).toBe("PRE");
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("img")).toBeNull();

    fireEvent.change(screen.getByLabelText("Actor role"), { target: { value: "worker" } });

    expect(screen.getByText("2 of 4 events")).toBeTruthy();
    expect(entries()).toHaveLength(2);
    expect(within(list).getAllByText("<b>bold</b>").length).toBeGreaterThan(0);
    expect(within(list).getAllByText("T2").length).toBeGreaterThan(0);
    expect(within(list).queryAllByText("T1")).toHaveLength(0);
  });

  it("filters by lens and search, and offers to clear filters when nothing matches", () => {
    const events = [
      event(1, { kind: "owner.instruction", actor_role: "owner", payload: { mode: "mission" } }),
      event(2, { kind: "error.provider", actor_role: "worker", payload: { category: "rate_limited" } }),
      event(3, { kind: "task.transition", task_id: "T5", payload: { from_state: "ACCEPTED", to_state: "MERGED" } }),
    ];
    render(<ActivityView events={events} />);
    expect(entries()).toHaveLength(3);

    fireEvent.click(screen.getByRole("radio", { name: /^Errors/ }));
    expect(entries()).toHaveLength(1);
    expect(screen.getByText("Provider error: rate_limited")).toBeTruthy();

    fireEvent.click(screen.getByRole("radio", { name: /^Owner/ }));
    expect(screen.getByText("Owner sent a mission")).toBeTruthy();

    fireEvent.click(screen.getByRole("radio", { name: /^All/ }));
    fireEvent.change(screen.getByLabelText("Search activity"), { target: { value: "integrated" } });
    expect(entries()).toHaveLength(1);
    expect(screen.getByText("T5 integrated")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Search activity"), { target: { value: "nothing like this" } });
    expect(screen.getByText("Nothing matches these filters")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(entries()).toHaveLength(3);
  });

  it("derives filter options from the events and deduplicates seqs", () => {
    const events = [
      event(1, { kind: "legacy.scope_wait", task_id: null }),
      event(1, { kind: "legacy.scope_wait", task_id: null }),
      event(2, { kind: "task.created", task_id: "T9" }),
    ];
    render(<ActivityView events={events} />);

    expect(screen.getByText("2 of 2 events")).toBeTruthy();
    expect(entries()).toHaveLength(2);
    const task = screen.getByLabelText("Task") as HTMLSelectElement;
    expect([...task.options].map((o) => o.value)).toEqual(["all", "T9", "(no task)"]);
    const family = screen.getByLabelText("Kind family") as HTMLSelectElement;
    expect([...family.options].map((o) => o.value)).toEqual(["all", "legacy", "task"]);
  });

  it("collapses a deploy burst into one row that expands to the individual events", () => {
    const at = (s: number) => new Date(Date.parse("2026-01-01T00:00:00Z") + s * 1000).toISOString();
    const lifecycle = (seq: number, kind: string, s: number) =>
      event(seq, { kind, actor_role: "supervisor", task_id: null, observed_at_utc: at(s) });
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

  it("shows a designed empty state without events", () => {
    render(<ActivityView events={[]} />);
    expect(screen.getByText("No activity yet")).toBeTruthy();
    expect(screen.getByText("0 of 0 events")).toBeTruthy();
  });

  it("does not use HTML injection in the component source", () => {
    expect(activitySource).not.toContain("dangerouslySetInnerHTML");
    expect(activitySource).not.toContain("innerHTML");
  });
});
