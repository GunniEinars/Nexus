// G3/R2/R13: the merge panel. It renders only the `MergeStatus` contract in plain words, offers "Merge into main"
// only when the server says it is possible (and never over conflicts or a dirty checkout), offers "Push main" after
// a merge or when main is ahead of its remote, asks for confirmation before either audited owner action, shows the
// result message, and reads the status again after each action.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { GitState, MergeStatus } from "../api/bridge";
import {
  MERGE_READ_FAILED,
  MERGE_UNAVAILABLE,
  MergePanel,
  changesReadyText,
  mainAheadOfRemote,
  pushNoticeText,
  unseenCommitsText,
} from "./MergePanel";

const PROJECT = "proj";

function status(over: Partial<MergeStatus> = {}): MergeStatus {
  return {
    integration_branch: "nexus/integration", main_branch: "main",
    ahead: 3, behind: 0, conflicts: [], main_checked_out: true, main_dirty: false,
    can_merge: true, problem: null, ...over,
  };
}

function gitState(over: Partial<GitState> = {}): GitState {
  return {
    branch: "main", head: "abc1234", dirty_files: 0,
    remote: { name: "origin", url: "https://example.invalid/repo.git" }, upstream: "origin/main",
    ahead: 0, behind: 0,
    main: { exists: true, ahead_of_integration: 3, behind_integration: 0 },
    integration: { exists: true, ahead: 3, behind: 0 },
    last_fetch_utc: "2026-12-10T00:00:00Z", errors: [], ...over,
  };
}

function bridgeWith(mergeStatusInfo: Record<string, MergeStatus | null>,
                    gitStateInfo?: Record<string, GitState | null>): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, mergeStatusInfo, gitStateInfo });
}

afterEach(() => { cleanup(); });

describe("MergePanel", () => {
  it("shows the waiting changes, the owner's unseen commits and a usable merge action", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ ahead: 3, behind: 2 }) }, { [PROJECT]: gitState() });
    render(<MergePanel bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(changesReadyText(3, "nexus/integration"))).toBeTruthy();
    expect(screen.getByText(unseenCommitsText(2))).toBeTruthy();
    expect(screen.queryByRole("listitem")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();

    const merge = screen.getByRole("button", { name: "Merge into main" }) as HTMLButtonElement;
    expect(merge.disabled).toBe(false);
    // main is not ahead of its remote, and nothing was merged in this session.
    expect(screen.queryByRole("button", { name: "Push main" })).toBeNull();
  });

  it("uses singular words for one change and one unseen commit", async () => {
    render(<MergePanel bridge={bridgeWith(
      { [PROJECT]: status({ ahead: 1, behind: 1 }) }, { [PROJECT]: gitState() })} projectId={PROJECT} />);

    expect(await screen.findByText("1 change ready on nexus/integration")).toBeTruthy();
    expect(screen.getByText("Your main has 1 commit the team has not seen")).toBeTruthy();
  });

  it("says a newer NEXUS is needed when the API has no merge-status route", async () => {
    render(<MergePanel bridge={bridgeWith({ [PROJECT]: null })} projectId={PROJECT} />);

    expect(await screen.findByText(MERGE_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("stays calm when the status cannot be read", async () => {
    const bridge = bridgeWith({ [PROJECT]: status() });
    vi.spyOn(bridge, "mergeStatus").mockRejectedValue(new Error("connection refused"));
    render(<MergePanel bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(MERGE_READ_FAILED)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText("connection refused")).toBeNull();
  });

  it("asks first, names both branches, calls the owner action and refreshes the status", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ ahead: 2 }) }, { [PROJECT]: gitState() });
    bridge.data.ownerActionResult = { ok: true, message: "The team's work is now on main." };
    const reads = vi.spyOn(bridge, "mergeStatus");
    render(<MergePanel bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Merge into main" }));
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]); // the first click only asks
    expect(reads).toHaveBeenCalledTimes(1);

    const dialog = screen.getByRole("alertdialog", { name: "Confirm merge into main" });
    expect(dialog.textContent).toContain("Merge nexus/integration into main?");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);

    fireEvent.click(screen.getByRole("button", { name: "Merge into main" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm merge" }));
    await waitFor(() => expect(bridge.data.ownerActionCalls).toEqual([
      { action: "merge_integration", args: {}, projectId: PROJECT },
    ]));
    expect(await screen.findByText("The team's work is now on main.")).toBeTruthy();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    await waitFor(() => expect(reads).toHaveBeenCalledTimes(2));
    // After a merge the owner can publish main.
    expect(screen.getByRole("button", { name: "Push main" })).toBeTruthy();
  });

  it("keeps the confirmation open and explains when a merge is refused", async () => {
    const bridge = bridgeWith({ [PROJECT]: status() }, { [PROJECT]: gitState() });
    bridge.data.ownerActionResult = { ok: false, message: "main has uncommitted changes in your checkout." };
    render(<MergePanel bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Merge into main" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm merge" }));

    expect(await screen.findByText("main has uncommitted changes in your checkout.")).toBeTruthy();
    expect(screen.getByRole("alertdialog")).toBeTruthy();
    expect(bridge.data.ownerActionCalls).toHaveLength(1);
  });

  it("lists the conflicting files and never enables the merge", async () => {
    const problem = "1 file(s) were changed both on main and by NEXUS; ask the principal to update the integration branch first.";
    render(<MergePanel bridge={bridgeWith({
      [PROJECT]: status({ ahead: 1, conflicts: ["README.md"], can_merge: false, problem }),
    }, { [PROJECT]: gitState() })} projectId={PROJECT} />);

    expect(await screen.findByText("These files changed both on main and in the team's work")).toBeTruthy();
    expect(screen.getByText("README.md")).toBeTruthy();
    expect(screen.getByText(problem)).toBeTruthy();

    const merge = screen.getByRole("button", { name: "Merge into main" }) as HTMLButtonElement;
    expect(merge.disabled).toBe(true);
  });

  it("never enables the merge over a dirty checkout even if the server allowed it", async () => {
    render(<MergePanel bridge={bridgeWith({
      [PROJECT]: status({ can_merge: true, main_dirty: true }),
    }, { [PROJECT]: gitState({ dirty_files: 2 }) })} projectId={PROJECT} />);

    const merge = await screen.findByRole("button", { name: "Merge into main" }) as HTMLButtonElement;
    expect(merge.disabled).toBe(true);
  });

  it("never enables the merge over conflicts even when the server says it can merge", async () => {
    const bridge = bridgeWith({
      [PROJECT]: status({ can_merge: true, conflicts: ["README.md"], main_dirty: false, problem: null }),
    }, { [PROJECT]: gitState() });
    render(<MergePanel bridge={bridge} projectId={PROJECT} />);

    const merge = await screen.findByRole("button", { name: "Merge into main" }) as HTMLButtonElement;
    expect(merge.disabled).toBe(true);
    fireEvent.click(merge);
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("does not offer Push main while main is checked out and up to date, with no merge in this session", async () => {
    render(<MergePanel bridge={bridgeWith({
      [PROJECT]: status({ ahead: 0, can_merge: false, problem: "Nothing to merge: main already has all of NEXUS's work." }),
    }, { [PROJECT]: gitState({ branch: "main", ahead: 0, behind: 0 }) })} projectId={PROJECT} />);

    expect(await screen.findByText(changesReadyText(0, "nexus/integration"))).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Push main" })).toBeNull();
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("offers Push main when main is ahead of its remote, names the remote and confirms first", async () => {
    const bridge = bridgeWith({
      [PROJECT]: status({ ahead: 0, can_merge: false, problem: "Nothing to merge: main already has all of NEXUS's work." }),
    }, { [PROJECT]: gitState({ ahead: 2 }) });
    bridge.data.ownerActionResult = { ok: true, message: "Main was published." };
    render(<MergePanel bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Push main" }));
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]); // the first click only asks

    const dialog = screen.getByRole("alertdialog", { name: "Confirm pushing main" });
    expect(dialog.textContent).toContain("This publishes main to origin through your Git sign-in.");
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm push" }));

    await waitFor(() => expect(bridge.data.ownerActionCalls).toEqual([
      { action: "push_main", args: { confirmed: true }, projectId: PROJECT },
    ]));
    expect(await screen.findByText("Main was published.")).toBeTruthy();
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("describes the branches and remote in plain words and detects main's remote gap", () => {
    expect(changesReadyText(0, "nexus/integration")).toBe("No changes ready on nexus/integration");
    expect(changesReadyText(1, "nexus/integration")).toBe("1 change ready on nexus/integration");
    expect(unseenCommitsText(1)).toBe("Your main has 1 commit the team has not seen");
    expect(changesReadyText(4, "team")).toBe("4 changes ready on team");
    expect(unseenCommitsText(4)).toBe("Your main has 4 commits the team has not seen");
    expect(pushNoticeText(null)).toBe("This publishes main to its remote through your Git sign-in.");
    expect(pushNoticeText("origin")).toBe("This publishes main to origin through your Git sign-in.");
    expect(mainAheadOfRemote(status(), gitState({ ahead: 2 }))).toBe(true);
    expect(mainAheadOfRemote(status(), gitState({ ahead: 0 }))).toBe(false);
    expect(mainAheadOfRemote(status({ main_checked_out: false }), gitState({ ahead: 2 }))).toBe(false);
    expect(mainAheadOfRemote(status(), null)).toBe(false);
  });
});
