import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CommandKind, TaskDiff } from "../api/types";
import { DiffView } from "./DiffView";
import { composeNotesMessage } from "./notes";

const PROJECT = "proj-1";
const TASK = "T1";

const PATCH = [
  "diff --git a/src/a.ts b/src/a.ts",
  "index 1111111..2222222 100644",
  "--- a/src/a.ts",
  "+++ b/src/a.ts",
  "@@ -1,2 +1,2 @@",
  "-line one",
  "+LINE ONE",
  " context",
  "@@ -10,2 +10,2 @@ heading",
  " ctx ten",
  "-old eleven",
  "+NEW ELEVEN",
].join("\n") + "\n";

function fixture(overrides: Partial<TaskDiff> = {}): TaskDiff {
  return {
    task: "T1",
    base: "main",
    branch: "w1c-diff-view",
    files: [{ path: "src/a.ts", additions: 2, deletions: 2 }],
    commits: [{ sha: "abcdef1234567890", subject: "Change a" }],
    patch: PATCH,
    truncated: false,
    trust: "untrusted",
    ...overrides,
  };
}

function setup(
  diff: TaskDiff | null,
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void =
    vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => {}),
) {
  const bridge = new FakeBridge({
    projects: [], snapshots: {}, events: {},
    diffs: diff ? { [`${PROJECT}:${TASK}`]: diff } : {},
  });
  const view = render(<DiffView bridge={bridge} projectId={PROJECT} taskId={TASK} submit={submit} />);
  return { ...view, bridge, submit };
}

let scrollIntoView: ReturnType<typeof vi.fn>;

beforeEach(() => {
  scrollIntoView = vi.fn();
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
    configurable: true, writable: true, value: scrollIntoView,
  });
});

afterEach(() => cleanup());

async function addNote(lineLabel: string, text: string) {
  fireEvent.click(await screen.findByRole("button", { name: lineLabel }));
  const textarea = await screen.findByRole("textbox", { name: /Note for src\/a\.ts line/ });
  expect((screen.getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(textarea, { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
}

describe("DiffView", () => {
  it("renders both hunks with the correct old and new line numbers", async () => {
    const { container } = setup(fixture());

    expect(await screen.findByRole("button", { name: "Add note to src/a.ts line 1 (old side)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 1 (new side)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 2 (new side)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 10 (new side)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 11 (old side)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 11 (new side)" })).toBeTruthy();

    expect(screen.getByText("@@ -1,2 +1,2 @@")).toBeTruthy();
    expect(screen.getByText("@@ -10,2 +10,2 @@ heading")).toBeTruthy();
    expect(container.querySelectorAll(".dv-row")).toHaveLength(6);
  });

  it("keeps add, delete and context rows distinguishable by class, data attribute and marker", async () => {
    const { container } = setup(fixture());
    await screen.findByRole("button", { name: "Add note to src/a.ts line 1 (old side)" });

    const adds = container.querySelectorAll<HTMLElement>('[data-kind="add"]');
    const dels = container.querySelectorAll<HTMLElement>('[data-kind="del"]');
    const ctx = container.querySelectorAll<HTMLElement>('[data-kind="ctx"]');
    expect(adds).toHaveLength(2);
    expect(dels).toHaveLength(2);
    expect(ctx).toHaveLength(2);
    expect(adds[0].className).toContain("dv-row-add");
    expect(within(adds[0]).getByText("+")).toBeTruthy();
    expect(dels[0].className).toContain("dv-row-del");
    expect(within(dels[0]).getByText("−")).toBeTruthy();
  });

  it("lists file counts and jumps to the file's section", async () => {
    const { container } = setup(fixture());
    const files = await screen.findByRole("navigation", { name: "Changed files" });
    expect(within(files).getByText("+2")).toBeTruthy();
    expect(within(files).getByText("−2")).toBeTruthy();

    fireEvent.click(within(files).getByRole("button", { name: /src\/a\.ts/ }));
    const section = container.querySelector<HTMLElement>('[data-file-index="0"]');
    expect(section).not.toBeNull();
    expect(document.activeElement).toBe(section);
    expect(scrollIntoView).toHaveBeenCalled();
  });

  it("collapses and expands a file section with a real aria-expanded button", async () => {
    setup(fixture());
    const collapse = await screen.findByRole("button", { name: "Collapse src/a.ts" });
    expect(collapse.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 1 (old side)" })).toBeTruthy();

    fireEvent.click(collapse);
    const expand = screen.getByRole("button", { name: "Expand src/a.ts" });
    expect(expand.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("button", { name: "Add note to src/a.ts line 1 (old side)" })).toBeNull();

    fireEvent.click(expand);
    expect(screen.getByRole("button", { name: "Add note to src/a.ts line 1 (old side)" })).toBeTruthy();
  });

  it("adds, edits and deletes a note", async () => {
    setup(fixture());
    await addNote("Add note to src/a.ts line 1 (new side)", "Please explain this.");

    const panel = screen.getByLabelText("Review notes");
    expect(within(panel).getByText("Please explain this.")).toBeTruthy();
    expect(within(panel).getByText("src/a.ts:1 (new side)")).toBeTruthy();
    // Inline under the line and in the panel.
    expect(screen.getAllByText("Please explain this.")).toHaveLength(2);

    fireEvent.click(within(panel).getByRole("button", { name: "Edit note for src/a.ts line 1 (new side)" }));
    const editBox = screen.getByRole("textbox", { name: "Note for src/a.ts line 1" }) as HTMLTextAreaElement;
    expect(editBox.value).toBe("Please explain this.");
    fireEvent.change(editBox, { target: { value: "Revised note." } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(within(panel).getByText("Revised note.")).toBeTruthy();
    expect(within(panel).queryByText("Please explain this.")).toBeNull();

    fireEvent.click(within(panel).getByRole("button", { name: "Delete note for src/a.ts line 1 (new side)" }));
    expect(within(panel).getByText("No notes yet.")).toBeTruthy();
    expect(screen.queryByText("Revised note.")).toBeNull();
  });

  it("sends exactly one composed owner_message and clears drafts", async () => {
    const submit = vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => {});
    setup(fixture(), submit);
    await addNote("Add note to src/a.ts line 1 (new side)", "Explain this line.");

    fireEvent.click(screen.getByRole("button", { name: /Send 1 note to the principal/ }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));

    const expected = composeNotesMessage("T1", "w1c-diff-view", "abcdef1234567890", [
      { id: "ignored", path: "src/a.ts", side: "new", line: 1, code: "LINE ONE", text: "Explain this line." },
    ]);
    const [kind, args] = submit.mock.calls[0];
    expect(kind).toBe("owner_message");
    expect(args?.mode).toBe("message");
    expect(args?.text).toBe(expected);

    expect(await screen.findByText("Sent to the principal — accepted, not yet answered")).toBeTruthy();
    const panel = screen.getByLabelText("Review notes");
    expect(within(panel).getByText("No notes yet.")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Send 0 notes to the principal/ }).hasAttribute("disabled")).toBe(true);
  });

  it("guards double clicks so one owner_message is sent", async () => {
    let release: () => void = () => undefined;
    const submit = vi.fn((_kind: CommandKind, _args?: Record<string, unknown>) =>
      new Promise<void>((resolve) => { release = resolve; }));
    setup(fixture(), submit);
    await addNote("Add note to src/a.ts line 1 (new side)", "Send once.");

    const send = screen.getByRole("button", { name: /Send 1 note to the principal/ });
    fireEvent.click(send);
    fireEvent.click(send);
    expect(submit).toHaveBeenCalledTimes(1);

    release();
    await waitFor(() => expect(screen.getByRole("button", { name: /Send 0 notes to the principal/ })).toBeTruthy());
  });

  it("keeps the drafts and shows the error when submit rejects", async () => {
    const submit = vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => {
      throw new Error("network down");
    });
    setup(fixture(), submit);
    await addNote("Add note to src/a.ts line 1 (new side)", "Keep me.");

    fireEvent.click(screen.getByRole("button", { name: /Send 1 note to the principal/ }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("network down");

    const panel = screen.getByLabelText("Review notes");
    expect(within(panel).getByText("Keep me.")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Send 1 note to the principal/ }).hasAttribute("disabled")).toBe(false);
    expect(screen.queryByText("Sent to the principal — accepted, not yet answered")).toBeNull();
  });

  it("shows the no-branch state for a null diff", async () => {
    setup(null);
    expect(await screen.findByText("No branch yet — this task has no changes to review")).toBeTruthy();
  });

  it("shows the no-changes state for an empty patch and file list", async () => {
    setup(fixture({ files: [], patch: "", commits: [] }));
    expect(await screen.findByText("No changes against base")).toBeTruthy();
  });

  it("shows a visible banner when the diff was truncated", async () => {
    setup(fixture({ truncated: true }));
    expect(await screen.findByText("The diff was truncated at 400 kB; some files or lines are missing")).toBeTruthy();
  });

  it("renders malicious patch text as text, never as elements", async () => {
    const patch = [
      "diff --git a/src/a.ts b/src/a.ts",
      "--- a/src/a.ts",
      "+++ b/src/a.ts",
      "@@ -1,2 +1,2 @@",
      "-safe",
      "+<img src=x onerror=alert(1)>",
      "+<script>alert(2)</script>",
    ].join("\n") + "\n";
    setup(fixture({ patch, files: [{ path: "src/a.ts", additions: 2, deletions: 1 }] }));

    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(screen.getByText("<script>alert(2)</script>")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("script")).toBeNull();
  });

  it("shows binary and unknown instead of zero for missing line counts", async () => {
    const patch = [
      "diff --git a/img.png b/img.png",
      "Binary files a/img.png and b/img.png differ",
    ].join("\n") + "\n";
    setup(fixture({ patch, files: [{ path: "img.png", additions: null, deletions: null }] }));

    const files = await screen.findByRole("navigation", { name: "Changed files" });
    expect(within(files).getByText("binary")).toBeTruthy();
    expect(within(files).queryByText("+0")).toBeNull();
    expect(await screen.findByText("Binary file — no text diff")).toBeTruthy();
  });
});

describe("integrated tasks (D55)", () => {
  it("labels a merged task's diff as integrated", async () => {
    const { render, screen } = await import("@testing-library/react");
    const { FakeBridge } = await import("../api/bridge");
    const { DiffView } = await import("./DiffView");
    const patch = "diff --git a/f.txt b/f.txt\nnew file mode 100644\n--- /dev/null\n+++ b/f.txt\n@@ -0,0 +1 @@\n+hello\n";
    const b = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    (b.data as unknown as { diffs: Record<string, unknown> }).diffs = { "p1:T1": { task: "T1", base: "main", branch: "t1",
      files: [{ path: "f.txt", additions: 1, deletions: 0 }], commits: [{ sha: "abc1234", subject: "T1: f" }], patch,
      truncated: false, trust: "untrusted", integrated: { merge: "0123456789ab", subject: "Merge T1" } } };
    render(<DiffView bridge={b} projectId="p1" taskId="T1" submit={() => undefined} />);
    expect(await screen.findByText(/Integrated in/)).toBeTruthy();
    expect(screen.getByText("0123456789ab")).toBeTruthy();
  });
});
