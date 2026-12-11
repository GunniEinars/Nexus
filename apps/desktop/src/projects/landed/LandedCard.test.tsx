// 4.3 (FINISH_PLAN audit): the landed card shows the integration branch, the commits waiting for main and the
// repository folder in plain words; "Copy path" copies the folder; an older NEXUS shows a calm one-line notice.
// The card performs no owner action, so `ownerActionCalls` stays empty in every path.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { MergeStatus } from "../../api/bridge";
import type { ProjectSummary } from "../../api/types";
import {
  commitsWaitingText, goesStraightToMain, landedBranch, LandedCard, landedSentence, LANDED_READ_FAILED, LANDED_UNAVAILABLE,
} from "./LandedCard";

const PROJECT = "demo-project";
const REPO = "C:\\work\\alpha";

const SUPERVISOR = {
  running: false, pid: null, last_tick: null, paused: false, stop_requested: false, runtime: null,
};

function project(repo: string | null = REPO): ProjectSummary {
  return {
    id: PROJECT, name: "Alpha", repo, base_branch: "main", supervisor: SUPERVISOR, event_store: true, head_seq: 0,
  };
}

function status(over: Partial<MergeStatus> = {}): MergeStatus {
  return {
    integration_branch: "nexus/integration", main_branch: "main", ahead: 3, behind: 0,
    conflicts: [], main_checked_out: true, main_dirty: false, can_merge: true, problem: null,
    ...over,
  };
}

function bridgeWith(merge: MergeStatus | null, repo: string | null = REPO): FakeBridge {
  return new FakeBridge({
    projects: [project(repo)], snapshots: {}, events: {}, mergeStatusInfo: { [PROJECT]: merge },
  });
}

afterEach(cleanup);

describe("LandedCard", () => {
  it("shows the integration branch, the commits waiting for main and the repository folder", async () => {
    const bridge = bridgeWith(status());
    render(<LandedCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText("nexus/integration")).toBeTruthy();
    expect(screen.getByText("3 commits that main does not have yet")).toBeTruthy();
    expect(screen.getByText(REPO)).toBeTruthy();
    expect(screen.getByText(
      `NEXUS's finished work is on nexus/integration in ${REPO}; merge it to main below when you are happy.`,
    )).toBeTruthy();
    expect(screen.getByRole("button", { name: "Copy path" })).toBeTruthy();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("says the work goes straight onto main when there is no separate branch", async () => {
    const bridge = bridgeWith(status({ integration_branch: "main", ahead: 0 }));
    render(<LandedCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText("main")).toBeTruthy();
    expect(screen.getByText("NEXUS adds its finished work directly to main")).toBeTruthy();
    expect(screen.getByText(
      `NEXUS's finished work goes straight onto main in ${REPO}; there is no separate branch to merge.`,
    )).toBeTruthy();
    expect(screen.queryByText(/merge it to main below/)).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("copies the repository folder on request", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const bridge = bridgeWith(status());
    render(<LandedCard bridge={bridge} projectId={PROJECT} />);

    await screen.findByText(REPO);
    fireEvent.click(screen.getByRole("button", { name: "Copy path" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(REPO));
    expect(await screen.findByText("Copied")).toBeTruthy();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("shows a calm one-line notice when the API is an older NEXUS without the route", async () => {
    const bridge = bridgeWith(null);
    render(<LandedCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(LANDED_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button", { name: "Copy path" })).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("stays calm when the read itself fails", async () => {
    const bridge = bridgeWith(status());
    vi.spyOn(bridge, "mergeStatus").mockRejectedValueOnce(new Error("HTTP 500"));
    render(<LandedCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(LANDED_READ_FAILED)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("falls back to main and says the folder is unknown when it was not recorded", () => {
    const noBranch = status({ integration_branch: "" });
    expect(landedBranch(noBranch)).toBe("main");
    expect(goesStraightToMain(noBranch)).toBe(true);
    expect(commitsWaitingText(1, false)).toBe("1 commit that main does not have yet");
    expect(landedSentence("nexus/integration", null, false)).toBe(
      "NEXUS's finished work is on nexus/integration in an unknown folder; merge it to main below when you are happy.",
    );
  });
});
