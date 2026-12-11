// R13 conflict guidance: the guide appears only when main and the team's integration branch have drifted apart
// (files changed on both sides, or main commits the team has not seen). It explains the situation in the owner's
// words, offers one confirmed ask to the principal through the ordinary owner-message inbox path, and never offers
// a merge, a push or an overwrite of main.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { MergeStatus } from "../../api/bridge";
import {
  CONFLICT_READ_FAILED,
  CONFLICT_UNAVAILABLE,
  ConflictGuide,
  behindText,
  bothSidesText,
  updateRequestText,
} from "./ConflictGuide";

const PROJECT = "proj";

function status(over: Partial<MergeStatus> = {}): MergeStatus {
  return {
    integration_branch: "nexus/integration", main_branch: "main",
    ahead: 2, behind: 0, conflicts: [], main_checked_out: true, main_dirty: false,
    can_merge: true, problem: null, ...over,
  };
}

function bridgeWith(mergeStatusInfo: Record<string, MergeStatus | null>): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, mergeStatusInfo });
}

afterEach(() => { cleanup(); });

describe("ConflictGuide", () => {
  it("explains the conflict in plain words, lists the files and asks before messaging the principal", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ conflicts: ["README.md", "src/api/bridge.ts"] }) });
    render(<ConflictGuide bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(bothSidesText())).toBeTruthy();
    expect(screen.getByText("README.md")).toBeTruthy();
    expect(screen.getByText("src/api/bridge.ts")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    // This guide must never offer a merge, a push or an overwrite of main: the ask is the only action.
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(screen.queryByText(/Merge into main/)).toBeNull();
    expect(screen.queryByText(/Push main/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Ask the principal to update the team's branch" }));
    expect(bridge.submitted).toEqual([]); // the first click only asks for confirmation

    const dialog = screen.getByRole("alertdialog", { name: "Confirm asking the principal" });
    expect(dialog.textContent).toContain("Ask the principal to bring nexus/integration up to date with main?");
    expect(dialog.textContent).toContain("Main is not overwritten");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(bridge.submitted).toEqual([]);

    fireEvent.click(screen.getByRole("button", { name: "Ask the principal to update the team's branch" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Ask the principal" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0]).toMatchObject({
      projectId: PROJECT,
      kind: "owner_message",
      args: {
        text: "Please bring nexus/integration up to date with main and resolve: README.md, src/api/bridge.ts",
        mode: "mission",
      },
    });
    expect(await screen.findByText("Asked the principal to update the team's branch.")).toBeTruthy();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.queryByRole("button", { name: "Ask the principal to update the team's branch" })).toBeNull();
    // The ask is an owner message, not a branch-changing owner action.
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("explains main ahead of the team without a conflict and asks for the update", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ behind: 3 }) });
    render(<ConflictGuide bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(behindText("nexus/integration"))).toBeTruthy();
    expect(screen.queryByRole("list")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Ask the principal to update the team's branch" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Ask the principal" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].args).toEqual({
      text: "Please bring nexus/integration up to date with main.",
      mode: "mission",
    });
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("renders nothing when main and the team's branch have no conflicts and main is not ahead", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ conflicts: [], behind: 0 }) });
    const reads = vi.spyOn(bridge, "mergeStatus");
    const view = render(<ConflictGuide bridge={bridge} projectId={PROJECT} />);

    await waitFor(() => expect(reads).toHaveBeenCalledTimes(1));
    expect(view.container.textContent).toBe("");
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("says a newer NEXUS is needed when the API has no merge-status route", async () => {
    render(<ConflictGuide bridge={bridgeWith({ [PROJECT]: null })} projectId={PROJECT} />);

    expect(await screen.findByText(CONFLICT_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("stays calm when the status cannot be read", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ conflicts: ["README.md"] }) });
    vi.spyOn(bridge, "mergeStatus").mockRejectedValue(new Error("connection refused"));
    render(<ConflictGuide bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(CONFLICT_READ_FAILED)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText("connection refused")).toBeNull();
  });

  it("keeps the confirmation open and shows the error when the ask cannot be sent", async () => {
    const bridge = bridgeWith({ [PROJECT]: status({ conflicts: ["README.md"] }) });
    vi.spyOn(bridge, "command").mockRejectedValue(new Error("the supervisor is not reachable"));
    render(<ConflictGuide bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Ask the principal to update the team's branch" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Ask the principal" }));

    expect(await screen.findByText("the supervisor is not reachable")).toBeTruthy();
    expect(screen.getByRole("alertdialog")).toBeTruthy();
  });

  it("words the request from the contract's own branch names and files", () => {
    expect(updateRequestText(status({ integration_branch: "team", main_branch: "trunk", conflicts: ["a.txt"] })))
      .toBe("Please bring team up to date with trunk and resolve: a.txt");
    expect(updateRequestText(status({ behind: 1 })))
      .toBe("Please bring nexus/integration up to date with main.");
    expect(bothSidesText()).toBe("You changed main while the team worked; these files changed on both sides:");
    expect(behindText("team")).toBe("You changed main while the team worked; team does not have your latest changes yet.");
  });
});
