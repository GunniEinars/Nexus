import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FileBrowser, fileLines, formatSize, sortEntries } from "./FileBrowser";
import { FakeBridge } from "../api/bridge";
import type { TaskFile, TaskRef, TaskTree, TaskTreeEntry } from "../api/types";
// @ts-ignore -- Vite inlines the source as a string; tsconfig lists only vitest globals.
import fileBrowserSource from "./FileBrowser.tsx?raw";

const PROJECT = "p1";
const TASK = "T1";
const NOTE = "Only committed content of the task branch is shown; uncommitted worktree changes are not shown.";
const IMG_PAYLOAD = "<img src=x onerror=alert(1)>";

function entry(name: string, type: TaskTreeEntry["type"], size: number | null = null): TaskTreeEntry {
  return { name, path: name, type, size };
}

function tree(ref: TaskRef, path: string, entries: TaskTreeEntry[], overrides: Partial<TaskTree> = {}): TaskTree {
  return {
    task: TASK,
    ref,
    ref_name: ref === "branch" ? "w6a-file-browser" : "main",
    path,
    entries,
    truncated: false,
    note: NOTE,
    ...overrides,
  };
}

function file(ref: TaskRef, path: string, text: string | null, overrides: Partial<TaskFile> = {}): TaskFile {
  return {
    task: TASK,
    ref,
    ref_name: ref === "branch" ? "w6a-file-browser" : "main",
    path,
    size: text === null ? 0 : text.length,
    binary: text === null,
    text,
    truncated: false,
    trust: "untrusted",
    ...overrides,
  };
}

type TreeKey = [ref: TaskRef, path: string];
type FileKey = [ref: TaskRef, path: string];

function bridgeWith(trees: Partial<Record<string, TaskTree>>, files: Partial<Record<string, TaskFile>> = {}): FakeBridge {
  const treeData: Record<string, TaskTree> = {};
  const fileData: Record<string, TaskFile> = {};
  for (const [key, value] of Object.entries(trees)) {
    if (value) treeData[`${PROJECT}:${TASK}:${key}`] = value;
  }
  for (const [key, value] of Object.entries(files)) {
    if (value) fileData[`${PROJECT}:${TASK}:${key}`] = value;
  }
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, trees: treeData, files: fileData });
}

/** FakeBridge keys are "<project>:<task>:<ref>:<path>"; these helpers build the suffix. */
const tk = ([ref, path]: TreeKey) => `${ref}:${path}`;
const fk = ([ref, path]: FileKey) => `${ref}:${path}`;

function entryNames(container: HTMLElement): string[] {
  return Array.from(container.querySelectorAll(".fb-entry .fb-name")).map((el) => el.textContent ?? "");
}

afterEach(() => cleanup());

describe("FileBrowser helpers", () => {
  it("splits lines without an extra numbered line for a trailing newline", () => {
    expect(fileLines("one\ntwo\nthree\n")).toEqual(["one", "two", "three"]);
    expect(fileLines("one\ntwo\nthree")).toEqual(["one", "two", "three"]);
    expect(fileLines("")).toEqual([]);
    // A file that is a single newline still has one (empty) line.
    expect(fileLines("\n")).toEqual([""]);
  });

  it("formats sizes as bytes or KiB and never guesses a missing size", () => {
    expect(formatSize(null)).toBe("size unknown");
    expect(formatSize(0)).toBe("0 B");
    expect(formatSize(1023)).toBe("1023 B");
    expect(formatSize(1024)).toBe("1.0 KiB");
    expect(formatSize(2048)).toBe("2.0 KiB");
  });

  it("orders directories first, then files, each by name", () => {
    const sorted = sortEntries([
      entry("b.txt", "file"), entry("src", "dir"), entry("a.txt", "file"), entry("docs", "dir"),
    ]);
    expect(sorted.map((e) => e.name)).toEqual(["docs", "src", "a.txt", "b.txt"]);
  });
});

describe("FileBrowser navigation", () => {
  it("lists directories first and navigates root → directory → breadcrumb back to root", async () => {
    const bridge = bridgeWith({
      [tk(["branch", ""])]: tree("branch", "", [
        entry("b.txt", "file", 12), entry("src", "dir"), entry("a.txt", "file", null), entry("docs", "dir"),
      ]),
      [tk(["branch", "src"])]: tree("branch", "src", [entry("inner.ts", "file", 5)]),
    });
    const { container } = render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    await screen.findByText("b.txt");
    expect(entryNames(container)).toEqual(["docs", "src", "a.txt", "b.txt"]);
    expect(screen.getByText(NOTE)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "src" }));
    await screen.findByText("inner.ts");
    // The breadcrumb gained the "src" segment.
    const crumbs = screen.getByLabelText("Breadcrumb");
    expect(within(crumbs).getByRole("button", { name: "root" })).toBeTruthy();
    expect(within(crumbs).getByRole("button", { name: "src" })).toBeTruthy();

    fireEvent.click(within(crumbs).getByRole("button", { name: "root" }));
    await screen.findByText("b.txt");
    expect(entryNames(container)).toEqual(["docs", "src", "a.txt", "b.txt"]);
  });

  it("shows the root and a missing-directory state when the directory is null on the other ref", async () => {
    const bridge = bridgeWith({
      [tk(["branch", ""])]: tree("branch", "", [entry("src", "dir")]),
      [tk(["branch", "src"])]: tree("branch", "src", [entry("inner.ts", "file", 5)]),
    });
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    fireEvent.click(await screen.findByRole("button", { name: "src" }));
    await screen.findByText("inner.ts");

    fireEvent.click(screen.getByRole("button", { name: "Before" }));
    expect(await screen.findByText(/This directory does not exist before this task/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Go to root" }));
    // The root is also missing on base, so the directory state is still reported, with the root offered.
    expect(await screen.findByText(/does not exist before this task/)).toBeTruthy();
  });

  it("shows the note and reports an empty directory", async () => {
    const bridge = bridgeWith({ [tk(["branch", ""])]: tree("branch", "", []) });
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    expect(await screen.findByText("This directory is empty.")).toBeTruthy();
    expect(screen.getByText(NOTE)).toBeTruthy();
  });

  it("shows the listing-truncated note", async () => {
    const bridge = bridgeWith({
      [tk(["branch", ""])]: tree("branch", "", [entry("a.txt", "file", 1)], { truncated: true }),
    });
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    expect(await screen.findByText("listing truncated")).toBeTruthy();
  });
});

describe("FileBrowser file view", () => {
  it("shows a file with ascending line numbers and no extra line for a trailing newline", async () => {
    const bridge = bridgeWith(
      { [tk(["branch", ""])]: tree("branch", "", [entry("hello.ts", "file", 14)]) },
      { [fk(["branch", "hello.ts"])]: file("branch", "hello.ts", "one\ntwo\nthree\n") },
    );
    const { container } = render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await screen.findByRole("button", { name: /hello\.ts/ }));
    await waitFor(() => expect(container.querySelectorAll(".fb-line-text")).toHaveLength(3));
    expect(Array.from(container.querySelectorAll(".fb-line-no")).map((el) => el.textContent)).toEqual(["1", "2", "3"]);
    expect(Array.from(container.querySelectorAll(".fb-line-text")).map((el) => el.textContent)).toEqual(["one", "two", "three"]);
  });

  it("says empty file for an empty file", async () => {
    const bridge = bridgeWith(
      { [tk(["branch", ""])]: tree("branch", "", [entry("empty.txt", "file", 0)]) },
      { [fk(["branch", "empty.txt"])]: file("branch", "empty.txt", "") },
    );
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    fireEvent.click(await screen.findByRole("button", { name: /empty\.txt/ }));
    expect(await screen.findByText("empty file")).toBeTruthy();
  });

  it("reports a binary file with its byte count", async () => {
    const bridge = bridgeWith(
      { [tk(["branch", ""])]: tree("branch", "", [entry("logo.bin", "file", 2048)]) },
      { [fk(["branch", "logo.bin"])]: file("branch", "logo.bin", null, { size: 2048, binary: true }) },
    );
    const { container } = render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    fireEvent.click(await screen.findByRole("button", { name: /logo\.bin/ }));
    expect(await screen.findByText("binary file, 2048 bytes — not shown")).toBeTruthy();
    expect(container.querySelectorAll(".fb-line")).toHaveLength(0);
  });

  it("shows the truncation banner for a truncated file", async () => {
    const bridge = bridgeWith(
      { [tk(["branch", ""])]: tree("branch", "", [entry("big.txt", "file", 300000)]) },
      { [fk(["branch", "big.txt"])]: file("branch", "big.txt", "start\n", { size: 300000, truncated: true }) },
    );
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    fireEvent.click(await screen.findByRole("button", { name: /big\.txt/ }));
    expect(await screen.findByText("File truncated: only the first 256 KiB are shown")).toBeTruthy();
  });
});

describe("FileBrowser Before / After", () => {
  it("shows each version of a file present on both refs", async () => {
    const bridge = bridgeWith(
      {
        [tk(["branch", ""])]: tree("branch", "", [entry("app.ts", "file", 14)]),
        [tk(["base", ""])]: tree("base", "", [entry("app.ts", "file", 15)]),
      },
      {
        [fk(["branch", "app.ts"])]: file("branch", "app.ts", "after version\n"),
        [fk(["base", "app.ts"])]: file("base", "app.ts", "before version\n"),
      },
    );
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await screen.findByRole("button", { name: /app\.ts/ }));
    expect(await screen.findByText("after version")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Before" }));
    expect(await screen.findByText("before version")).toBeTruthy();
    expect(screen.queryByText("after version")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "After" }));
    expect(await screen.findByText("after version")).toBeTruthy();
  });

  it("says a file is not present before this task when it is missing on base", async () => {
    const bridge = bridgeWith(
      { [tk(["branch", ""])]: tree("branch", "", [entry("new.ts", "file", 6)]) },
      { [fk(["branch", "new.ts"])]: file("branch", "new.ts", "added\n") },
    );
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await screen.findByRole("button", { name: /new\.ts/ }));
    expect(await screen.findByText("added")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Before" }));
    expect(await screen.findByText("not present before this task")).toBeTruthy();
  });

  it("says a file was removed by this task when it is present only on base", async () => {
    const bridge = bridgeWith(
      {
        [tk(["branch", ""])]: tree("branch", "", []),
        [tk(["base", ""])]: tree("base", "", [entry("old.ts", "file", 8)]),
      },
      { [fk(["base", "old.ts"])]: file("base", "old.ts", "removed\n") },
    );
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await screen.findByRole("button", { name: "Before" }));
    fireEvent.click(await screen.findByRole("button", { name: /old\.ts/ }));
    expect(await screen.findByText("removed")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "After" }));
    expect(await screen.findByText("removed by this task")).toBeTruthy();
  });
});

describe("FileBrowser untrusted text", () => {
  it("renders an onerror payload in a file and a file name as plain text, never HTML", async () => {
    const bridge = bridgeWith(
      { [tk(["branch", ""])]: tree("branch", "", [entry(IMG_PAYLOAD, "file", IMG_PAYLOAD.length)]) },
      { [fk(["branch", IMG_PAYLOAD])]: file("branch", IMG_PAYLOAD, `${IMG_PAYLOAD}\n`) },
    );
    const { container } = render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    const name = await screen.findByText(IMG_PAYLOAD);
    fireEvent.click(name.closest("button") as HTMLButtonElement);

    await waitFor(() => {
      expect(container.querySelector(".fb-line-text")?.textContent).toBe(IMG_PAYLOAD);
    });
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelectorAll(".fb-line")).toHaveLength(1);
  });

  it("contains no HTML injection APIs", () => {
    expect(fileBrowserSource).not.toContain("dangerouslySetInnerHTML");
    expect(fileBrowserSource).not.toContain("innerHTML");
  });
});

describe("FileBrowser loading and errors", () => {
  it("shows a status while loading", () => {
    const bridge = bridgeWith({});
    vi.spyOn(bridge, "taskTree").mockReturnValue(new Promise<TaskTree | null>(() => undefined));
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    const status = screen.getByRole("status");
    expect(status.textContent).toContain("Loading files");
  });

  it("shows an alert with Retry and loads after a retry", async () => {
    const bridge = bridgeWith({});
    vi.spyOn(bridge, "taskTree")
      .mockRejectedValueOnce(new Error("tree offline"))
      .mockResolvedValueOnce(tree("branch", "", [entry("docs", "dir")]));
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("tree offline");
    fireEvent.click(within(alert).getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("docs")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the previous listing on an error and shows the new one after Retry", async () => {
    const bridge = bridgeWith({});
    vi.spyOn(bridge, "taskTree")
      .mockResolvedValueOnce(tree("branch", "", [entry("docs", "dir")]))
      .mockRejectedValueOnce(new Error("dir offline"))
      .mockResolvedValueOnce(tree("branch", "docs", [entry("inner.ts", "file", 5)]));
    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await screen.findByRole("button", { name: "docs" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("dir offline");
    // The previous root listing is still shown behind the alert.
    const listing = screen.getByLabelText("Directory listing");
    expect(within(listing).getByRole("button", { name: "docs" })).toBeTruthy();

    fireEvent.click(within(alert).getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("inner.ts")).toBeTruthy();
  });

  it("never lets a stale response overwrite a newer ref", async () => {
    const branchDeferred = defer<TaskTree | null>();
    const baseDeferred = defer<TaskTree | null>();
    const bridge = bridgeWith({});
    vi.spyOn(bridge, "taskTree")
      .mockReturnValueOnce(branchDeferred.promise)
      .mockReturnValueOnce(baseDeferred.promise);

    render(<FileBrowser bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    fireEvent.click(screen.getByRole("button", { name: "Before" }));

    await act(async () => {
      baseDeferred.resolve(tree("base", "", [entry("base-only.ts", "file", 1)]));
    });
    expect(await screen.findByText("base-only.ts")).toBeTruthy();

    // The old branch request resolves late: it must not replace the base listing.
    await act(async () => {
      branchDeferred.resolve(tree("branch", "", [entry("branch-only.ts", "file", 1)]));
    });
    expect(screen.queryByText("branch-only.ts")).toBeNull();
    expect(screen.getByText("base-only.ts")).toBeTruthy();
  });
});

function defer<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}
