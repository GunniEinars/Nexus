// G3: the integration review panel. It renders the `GET /v1/projects/{id}/integration-diff` contract with a
// unified diff per file, the file list and totals, a bound notice, and two confirmed owner actions.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { IntegrationDiff, IntegrationDiffFile } from "../api/bridge";
import { NOTHING_TO_REVIEW, REJECTION_SENT, REVIEW_TRUNCATED, REVIEW_UNAVAILABLE, ReviewPanel } from "./ReviewPanel";

const PROJECT = "demo-project";

const ADDED = `diff --git a/src/new.ts b/src/new.ts
new file mode 100644
--- /dev/null
+++ b/src/new.ts
@@ -0,0 +1,2 @@
+hello
+world
`;
const MODIFIED = `diff --git a/src/app.ts b/src/app.ts
index 1111111..2222222 100644
--- a/src/app.ts
+++ b/src/app.ts
@@ -1,2 +1,2 @@
 keep
-old
+new
`;
const DELETED = `diff --git a/src/old.ts b/src/old.ts
deleted file mode 100644
--- a/src/old.ts
+++ /dev/null
@@ -1,2 +0,0 @@
-byebye
-gone
`;
const RENAMED = `diff --git a/src/a.ts b/src/b.ts
similarity index 90%
rename from src/a.ts
rename to src/b.ts
--- a/src/a.ts
+++ b/src/b.ts
@@ -1,1 +1,1 @@
-let a = 1;
+let b = 1;
`;

function file(path: string, status: IntegrationDiffFile["status"], patch: string): IntegrationDiffFile {
  return { path, status, patch };
}

function diff(over: Partial<IntegrationDiff> = {}): IntegrationDiff {
  return {
    base: "main",
    head: "abc1234",
    files: [
      file("src/new.ts", "added", ADDED),
      file("src/app.ts", "modified", MODIFIED),
      file("src/old.ts", "deleted", DELETED),
      file("src/b.ts", "renamed", RENAMED),
    ],
    truncated: false,
    ...over,
  };
}

function bridgeWith(info: IntegrationDiff | null): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {}, integrationDiffInfo: { [PROJECT]: info },
  });
}

beforeEach(() => {
  // jsdom has no canvas; the diff viewer measures text with one.
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    font: "", measureText: (text: string) => ({ width: text.length * 7 }),
  } as unknown as CanvasRenderingContext2D);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("ReviewPanel", () => {
  it("shows each changed file, its status, the totals and a unified diff", async () => {
    const { container } = render(<ReviewPanel bridge={bridgeWith(diff())} projectId={PROJECT} />);

    expect(await screen.findByText("4 files, +4 −4")).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "Changed files" })).toBeTruthy();
    expect(screen.getByLabelText("Added src/new.ts")).toBeTruthy();
    expect(screen.getByLabelText("Modified src/app.ts")).toBeTruthy();
    expect(screen.getByLabelText("Deleted src/old.ts")).toBeTruthy();
    expect(screen.getByLabelText("Renamed src/b.ts")).toBeTruthy();
    expect(screen.queryByText(REVIEW_TRUNCATED)).toBeNull();
    expect(container.querySelectorAll('[data-component="git-diff-view"]')).toHaveLength(4);
  });

  it("says nothing is waiting when the diff is empty", async () => {
    const bridge = bridgeWith(diff({ files: [] }));
    render(<ReviewPanel bridge={bridge} projectId={PROJECT} />);

    expect(await screen.findByText(NOTHING_TO_REVIEW)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("gives a calm one-line notice when the API has no review route", async () => {
    render(<ReviewPanel bridge={bridgeWith(null)} projectId={PROJECT} />);

    expect(await screen.findByText(REVIEW_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("asks for confirmation and sends a rejection note to the principal", async () => {
    const bridge = bridgeWith(diff());
    render(<ReviewPanel bridge={bridge} projectId={PROJECT} />);
    await screen.findByText("4 files, +4 −4");

    const note = screen.getByLabelText("Rejection note") as HTMLTextAreaElement;
    const reject = screen.getByRole("button", { name: "Reject with a note" }) as HTMLButtonElement;
    expect(reject.disabled).toBe(true);

    fireEvent.change(note, { target: { value: "  please fix the tests  " } });
    expect(reject.disabled).toBe(false);
    fireEvent.click(reject);
    expect(bridge.submitted).toHaveLength(0);

    const dialog = screen.getByRole("alertdialog", { name: "Reject these changes?" });
    expect(dialog.textContent).toContain("please fix the tests");
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm rejection" }));

    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0]).toMatchObject({
      projectId: PROJECT,
      kind: "owner_message",
      args: { text: "Rejected: please fix the tests", mode: "message" },
    });
    expect(await screen.findByText(REJECTION_SENT)).toBeTruthy();
    expect((screen.getByLabelText("Rejection note") as HTMLTextAreaElement).value).toBe("");
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("hands approval to the merge panel after a confirmation and merges nothing", async () => {
    const onApprove = vi.fn();
    const bridge = bridgeWith(diff());
    render(<ReviewPanel bridge={bridge} projectId={PROJECT} onApprove={onApprove} />);
    await screen.findByText("4 files, +4 −4");

    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(onApprove).not.toHaveBeenCalled();

    const dialog = screen.getByRole("alertdialog", { name: "Continue to approval" });
    expect(dialog.textContent).toContain("Nothing is merged yet");
    fireEvent.click(within(dialog).getByRole("button", { name: "Continue to merge" }));

    expect(onApprove).toHaveBeenCalledTimes(1);
    expect(bridge.submitted).toHaveLength(0);
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
  });

  it("shows a large diff with totals and the bound notice", async () => {
    const files = Array.from({ length: 50 }, (_, index) => file(
      `src/module-${index}.ts`,
      index % 2 === 0 ? "added" : "modified",
      `@@ -1,1 +1,3 @@\n-old ${index}\n+new ${index}\n+extra ${index}\n+last ${index}\n`,
    ));
    const { container } = render(
      <ReviewPanel bridge={bridgeWith(diff({ files, truncated: true }))} projectId={PROJECT} />,
    );

    expect(await screen.findByText("50 files, +150 −50")).toBeTruthy();
    expect(screen.getByText(REVIEW_TRUNCATED)).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(50);
    expect(container.querySelectorAll('[data-component="git-diff-view"]')).toHaveLength(50);
  });
});
