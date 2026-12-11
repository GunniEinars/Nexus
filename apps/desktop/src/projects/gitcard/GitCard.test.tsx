// G4: the repository state card renders the read-only git-state contract in plain words, says a calm one-line
// notice on an older NEXUS, turns git errors into an amber note (never an error alert), and has no owner actions.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { GitState } from "../../api/bridge";
import {
  comparisonLines, commitsText, fileChangesText, GIT_STATE_READ_FAILED, GIT_STATE_UNAVAILABLE, GitCard, lastFetchText,
} from "./GitCard";

const PROJECT = "demo-project";
const FETCH = "2026-12-09T18:55:00Z";

function state(over: Partial<GitState> = {}): GitState {
  return {
    branch: "n05-git-card", head: "abc1234", dirty_files: 3,
    remote: { name: "origin", url: "https://example.test/nexus.git" },
    upstream: "origin/n05-git-card", ahead: 2, behind: 1,
    main: { exists: true, ahead_of_integration: 2, behind_integration: 4 },
    integration: { exists: true, ahead: 4, behind: 2 },
    last_fetch_utc: FETCH, errors: [],
    ...over,
  };
}

function bridgeWith(gitState: GitState | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, gitStateInfo: { [PROJECT]: gitState } });
}

afterEach(cleanup);

describe("GitCard", () => {
  it("shows the branch, uncommitted files, remote, upstream, main comparison and last fetch", async () => {
    const bridge = bridgeWith(state());
    render(<GitCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText("3 uncommitted files")).toBeTruthy();
    expect(screen.getByText("n05-git-card")).toBeTruthy();
    expect(screen.getByText("origin (https://example.test/nexus.git)")).toBeTruthy();
    expect(screen.getByText(/2 commits ahead of origin\/n05-git-card and 1 commit behind/)).toBeTruthy();
    expect(screen.getByText("The team has 4 changes waiting.")).toBeTruthy();
    expect(screen.getByText("Main has 2 commits the team has not seen.")).toBeTruthy();
    expect(screen.getByText(new Date(FETCH).toLocaleString())).toBeTruthy();
    expect(screen.queryByLabelText("Repository warnings")).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("shows a calm one-line notice when the API is an older NEXUS without the route", async () => {
    const bridge = bridgeWith(null);
    render(<GitCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(GIT_STATE_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByLabelText("Repository warnings")).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("says clean, no remote, no upstream and never fetched", async () => {
    render(<GitCard bridge={bridgeWith(state({
      dirty_files: 0, remote: { name: null, url: null }, upstream: null, ahead: null, behind: null,
      last_fetch_utc: null,
    }))} projectId={PROJECT} />);

    expect(await screen.findByText("clean")).toBeTruthy();
    expect(screen.getByText("No remote is set up.")).toBeTruthy();
    expect(screen.getByText("No upstream is set up.")).toBeTruthy();
    expect(screen.getByText("never")).toBeTruthy();
  });

  it("shows git errors as a calm warning, not as an error alert", async () => {
    render(<GitCard bridge={bridgeWith(state({
      errors: ["The remote could not be read", "The last fetch time is unknown"],
    }))} projectId={PROJECT} />);

    const warnings = await screen.findByRole("status", { name: "Repository warnings" });
    expect(warnings.textContent).toContain("The remote could not be read");
    expect(warnings.textContent).toContain("The last fetch time is unknown");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("explains when main or the team branch does not exist", async () => {
    render(<GitCard bridge={bridgeWith(state({
      main: { exists: false, ahead_of_integration: null, behind_integration: null },
    }))} projectId={PROJECT} />);
    expect(await screen.findByText("There is no main branch yet.")).toBeTruthy();
    cleanup();

    render(<GitCard bridge={bridgeWith(state({
      integration: { exists: false, ahead: null, behind: null },
    }))} projectId={PROJECT} />);
    expect(await screen.findByText("There is no team integration branch yet.")).toBeTruthy();
    cleanup();

    render(<GitCard bridge={bridgeWith(state({
      main: { exists: false, ahead_of_integration: null, behind_integration: null },
      integration: { exists: false, ahead: null, behind: null },
    }))} projectId={PROJECT} />);
    expect(await screen.findByText("Neither a main branch nor a team branch exists yet.")).toBeTruthy();
  });

  it("keeps a calm message when the read itself fails", async () => {
    const bridge = bridgeWith(state());
    vi.spyOn(bridge, "gitState").mockRejectedValueOnce(new Error("HTTP 500"));
    render(<GitCard bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(GIT_STATE_READ_FAILED)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("falls back to the team branch counters when main's counters are unknown", () => {
    expect(comparisonLines(state({
      main: { exists: true, ahead_of_integration: null, behind_integration: null },
    }))).toEqual([
      "The team has 4 changes waiting.",
      "Main has 2 commits the team has not seen.",
    ]);
  });

  it("uses singular words for one file and one commit", () => {
    expect(fileChangesText(1)).toBe("1 uncommitted file");
    expect(fileChangesText(0)).toBe("clean");
    expect(commitsText(1)).toBe("1 commit");
    expect(lastFetchText(null)).toBe("never");
  });
});
