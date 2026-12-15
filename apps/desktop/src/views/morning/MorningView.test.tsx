// N61: the morning page. Every read goes through the existing FakeBridge; the page itself owns no action, it only
// lays out the unblock queue, the questions slot and the morning report in that order and forwards `onOpen` and
// `onAnswer`. A null answer from the bridge (an older NEXUS) is a calm notice, never an error.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { MorningReport, OwnerAlert } from "../../api/bridge";
import type { Snapshot } from "../../api/types";
import { MorningView } from "./MorningView";

const PROJECT = "p1";

function snapshotWith(): Snapshot {
  return {
    api_version: 1,
    project_id: PROJECT,
    generated_at_utc: "2026-12-11T06:00:00Z",
    supervisor: { running: true, pid: 1, last_tick: null, paused: false, stop_requested: false, runtime: null },
    tasks: [],
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: null,
    drift: null,
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: null, architect_model: null, max_workers: null, auto_architect: null, source: "test",
    },
  };
}

function report(over: Partial<MorningReport> = {}): MorningReport {
  return {
    since_utc: "2026-12-10T18:00:00Z",
    done: [{ task: "n01-alpha", title: "A finished task", evidence: "tests passed" }],
    rejected: [],
    parked: [{ task: "n03-gamma", reason: "Needs your decision on the account" }],
    usage: null,
    hours_unattended: 9.5,
    ...over,
  };
}

/** A bridge whose reads answer "empty" unless overridden; `null` seeds an older NEXUS without the route. */
function bridgeWith(over: { alerts?: OwnerAlert[] | null; morning?: MorningReport | null } = {}): FakeBridge {
  const alerts = over.alerts === undefined ? [] : over.alerts;
  const morning = over.morning === undefined ? report() : over.morning;
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    alertsInfo: alerts === null ? null : { alerts },
    providerHoldsInfo: { holds: [] },
    gatesInfo: { waiting: [] },
    goals: { [PROJECT]: { goals: [], schema: "v4" } },
    remotePending: [],
    morningReportInfo: { [PROJECT]: morning },
    ownerActionCalls: [],
  });
}

function show(bridge: FakeBridge) {
  const onOpen = vi.fn();
  const onAnswer = vi.fn();
  render(
    <MorningView bridge={bridge} projectId={PROJECT} snapshot={snapshotWith()}
                 onAnswer={onAnswer} onOpen={onOpen} />,
  );
  return { onOpen, onAnswer };
}

afterEach(cleanup);

describe("MorningView", () => {
  it("renders what waits for you, the questions, then the night, in that order", async () => {
    const bridge = bridgeWith({ alerts: [{ id: "a1", message: "A task needs you", since: null }] });
    show(bridge);

    expect(await screen.findByText("Unattended for 9.5 hours.")).toBeTruthy();
    expect(screen.getByText("A finished task")).toBeTruthy();
    expect(screen.getByText("Needs your decision on the account")).toBeTruthy();

    const headings = Array.from(document.querySelectorAll(".morning-view h2"))
      .map((heading) => heading.textContent);
    expect(headings).toEqual(["Waiting on you", "Questions waiting for you", "Handback report"]);

    const review = screen.getByRole("button", { name: "Review and merge" });
    const night = screen.getByRole("heading", { name: "Handback report" });
    expect(night.compareDocumentPosition(review) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("forwards the queue and both footer buttons through onOpen without changing anything", async () => {
    const bridge = bridgeWith({ alerts: [{ id: "a1", message: "A task needs you", since: null }] });
    const { onOpen } = show(bridge);

    fireEvent.click(await screen.findByRole("button", { name: "Open" }));
    expect(onOpen).toHaveBeenCalledWith("mission");

    fireEvent.click(screen.getByRole("button", { name: "Review and merge" }));
    expect(onOpen).toHaveBeenCalledWith("projects");

    fireEvent.click(screen.getByRole("button", { name: "See usage" }));
    expect(onOpen).toHaveBeenCalledWith("usage");

    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("is calm when an older NEXUS cannot answer: older-checks and older-report notices, no error", async () => {
    const bridge = bridgeWith({ alerts: null, morning: null });
    show(bridge);

    expect(await screen.findByText("Some checks need a newer NEXUS")).toBeTruthy();
    expect(await screen.findByText("Handback reports need a newer NEXUS")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(await screen.findByText("Questions waiting for you need a newer NEXUS")).toBeTruthy();
  });

  // The decisions folder (N40's OwnerQuestionsPanel) is not in this checkout, so the page keeps a passive questions
  // slot. The slot takes the exact `onAnswer` contract the real panel expects; the principal swaps it after the
  // parts are merged, and the answer click is covered by the panel's own tests. Here we prove `onAnswer` is accepted
  // and that the slot sits between the queue and the report rather than being wired to a fake action.
  it("accepts onAnswer for the questions slot and calls nothing on load", async () => {
    const { onAnswer } = show(bridgeWith());

    expect(await screen.findByText("Questions waiting for you need a newer NEXUS")).toBeTruthy();
    const headings = Array.from(document.querySelectorAll(".morning-view h2"))
      .map((heading) => heading.textContent);
    expect(headings[0]).toBe("Waiting on you");
    expect(headings[1]).toBe("Questions waiting for you");
    expect(onAnswer).not.toHaveBeenCalled();
  });
});
