import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));

import { invoke } from "@tauri-apps/api/core";
import { FakeBridge, TauriBridge } from "../api/bridge";
import type { TaskDiff } from "../api/types";
import { parseUnifiedDiff } from "./diff";

const lines = (...rows: string[]) => rows.join("\n") + "\n";

describe("parseUnifiedDiff", () => {
  it("parses multiple files with their own paths and hunks", () => {
    const patch = lines(
      "diff --git a/a.txt b/a.txt",
      "index 1111111..2222222 100644",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -1,2 +1,2 @@",
      " one",
      "-two",
      "+TWO",
      " three",
      "diff --git a/b.txt b/b.txt",
      "--- a/b.txt",
      "+++ b/b.txt",
      "@@ -1 +1,2 @@",
      "-x",
      "+x",
      "+y",
    );

    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(2);
    expect(files[0]).toMatchObject({ oldPath: "a.txt", newPath: "a.txt", status: "modified" });
    expect(files[1]).toMatchObject({ oldPath: "b.txt", newPath: "b.txt", status: "modified" });
    expect(files[0].hunks).toHaveLength(1);
    expect(files[1].hunks).toHaveLength(1);
    expect(files[1].hunks[0].lines.map((l) => l.text)).toEqual(["x", "x", "y"]);
  });

  it("parses a rename without a content change", () => {
    const patch = lines(
      "diff --git a/old.txt b/new.txt",
      "similarity index 100%",
      "rename from old.txt",
      "rename to new.txt",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0]).toMatchObject({ oldPath: "old.txt", newPath: "new.txt", status: "renamed", hunks: [] });
  });

  it("parses a rename with a content change", () => {
    const patch = lines(
      "diff --git a/old.txt b/new.txt",
      "similarity index 90%",
      "rename from old.txt",
      "rename to new.txt",
      "--- a/old.txt",
      "+++ b/new.txt",
      "@@ -1 +1 @@",
      "-a",
      "+b",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0]).toMatchObject({ oldPath: "old.txt", newPath: "new.txt", status: "renamed" });
    expect(files[0].hunks[0].lines.map((l) => [l.kind, l.text])).toEqual([["del", "a"], ["add", "b"]]);
  });

  it("parses a new file with no old side", () => {
    const patch = lines(
      "diff --git a/new.txt b/new.txt",
      "new file mode 100644",
      "index 0000000..abc1234",
      "--- /dev/null",
      "+++ b/new.txt",
      "@@ -0,0 +1,2 @@",
      "+hello",
      "+world",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0]).toMatchObject({ oldPath: null, newPath: "new.txt", status: "added" });
    const hunk = files[0].hunks[0];
    expect(hunk.oldStart).toBe(0);
    expect(hunk.lines.map((l) => [l.kind, l.oldNo, l.newNo])).toEqual([
      ["add", null, 1],
      ["add", null, 2],
    ]);
  });

  it("parses a deleted file with no new side", () => {
    const patch = lines(
      "diff --git a/gone.txt b/gone.txt",
      "deleted file mode 100644",
      "--- a/gone.txt",
      "+++ /dev/null",
      "@@ -1,2 +0,0 @@",
      "-line1",
      "-line2",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0]).toMatchObject({ oldPath: "gone.txt", newPath: null, status: "deleted" });
    expect(files[0].hunks[0].lines.map((l) => [l.kind, l.oldNo, l.newNo])).toEqual([
      ["del", 1, null],
      ["del", 2, null],
    ]);
  });

  it("marks a binary patch as binary and keeps no hunks", () => {
    const patch = lines(
      "diff --git a/img.png b/img.png",
      "index 1111111..2222222 100644",
      "Binary files a/img.png and b/img.png differ",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0]).toMatchObject({ oldPath: "img.png", newPath: "img.png", status: "binary", hunks: [] });
  });

  it("marks a GIT binary patch as binary", () => {
    const patch = lines(
      "diff --git a/blob.bin b/blob.bin",
      "index 1111111..2222222 100644",
      "GIT binary patch",
      "literal 4",
      "LcmZ?wbhEHb0000",
    );
    const files = parseUnifiedDiff(patch);
    expect(files[0].status).toBe("binary");
    expect(files[0].hunks).toEqual([]);
  });

  it("treats a mode-only change as modified with no hunks", () => {
    const patch = lines(
      "diff --git a/script.sh b/script.sh",
      "old mode 100644",
      "new mode 100755",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0]).toMatchObject({ oldPath: "script.sh", newPath: "script.sh", status: "modified", hunks: [] });
  });

  it("renders the no-newline marker as a meta line without advancing numbers", () => {
    const patch = lines(
      "diff --git a/a.txt b/a.txt",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -1 +1 @@",
      "-old",
      "\\ No newline at end of file",
      "+new",
      "\\ No newline at end of file",
    );
    const hunk = parseUnifiedDiff(patch)[0].hunks[0];
    expect(hunk.lines.map((l) => [l.kind, l.text, l.oldNo, l.newNo])).toEqual([
      ["del", "old", 1, null],
      ["meta", "No newline at end of file", null, null],
      ["add", "new", null, 1],
      ["meta", "No newline at end of file", null, null],
    ]);
  });

  it("strips CRLF terminators but keeps embedded carriage returns", () => {
    const patch =
      "diff --git a/a.txt b/a.txt\r\n" +
      "--- a/a.txt\r\n" +
      "+++ b/a.txt\r\n" +
      "@@ -1 +1 @@\r\n" +
      "-old\r\n" +
      "+a\rb\r\n";
    const files = parseUnifiedDiff(patch);
    const add = files[0].hunks[0].lines.find((l) => l.kind === "add");
    expect(add?.text).toBe("a\rb");
    for (const line of files[0].hunks[0].lines) expect(line.text.endsWith("\r")).toBe(false);
  });

  it("returns what was parsed for a truncated final hunk", () => {
    const patch = lines(
      "diff --git a/a.txt b/a.txt",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -1,3 +1,3 @@",
      " one",
      "-two",
      "+THREE",
    );
    const files = parseUnifiedDiff(patch);
    expect(files).toHaveLength(1);
    expect(files[0].hunks[0].lines.map((l) => [l.kind, l.text])).toEqual([
      ["ctx", "one"],
      ["del", "two"],
      ["add", "THREE"],
    ]);
  });

  it("returns [] for empty input", () => {
    expect(parseUnifiedDiff("")).toEqual([]);
  });

  it("handles a header without line counts (counts default to 1)", () => {
    const patch = lines(
      "diff --git a/a.txt b/a.txt",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -5 +7 @@ section heading",
      " same",
    );
    const hunk = parseUnifiedDiff(patch)[0].hunks[0];
    expect(hunk.header).toBe("@@ -5 +7 @@ section heading");
    expect(hunk.oldStart).toBe(5);
    expect(hunk.newStart).toBe(7);
    expect(hunk.lines.map((l) => [l.kind, l.oldNo, l.newNo])).toEqual([["ctx", 5, 7]]);
  });

  it("numbers old and new lines exactly across two hunks", () => {
    const patch = lines(
      "diff --git a/a.txt b/a.txt",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -1,2 +1,2 @@",
      "-a",
      "+b",
      " c",
      "@@ -10,2 +10,2 @@",
      " d",
      "-e",
      "+f",
    );
    const hunks = parseUnifiedDiff(patch)[0].hunks;
    expect(hunks).toHaveLength(2);
    expect(hunks[0].lines.map((l) => [l.oldNo, l.newNo])).toEqual([
      [1, null],
      [null, 1],
      [2, 2],
    ]);
    expect(hunks[1].lines.map((l) => [l.oldNo, l.newNo])).toEqual([
      [10, 10],
      [11, null],
      [null, 11],
    ]);
  });

  it("keeps malicious text verbatim as plain strings", () => {
    const payloads = ['<img src=x onerror=alert(1)>', "</script>"];
    const patch = lines(
      "diff --git a/a.txt b/a.txt",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -1,2 +1,2 @@",
      `-${payloads[0]}`,
      `+${payloads[1]}`,
      " context",
    );
    const hunk = parseUnifiedDiff(patch)[0].hunks[0];
    expect(hunk.lines[0].text).toBe(payloads[0]);
    expect(hunk.lines[1].text).toBe(payloads[1]);
  });
});

describe("task diff bridge", () => {
  const sample: TaskDiff = {
    task: "T-1",
    base: "main",
    branch: "task/T-1",
    files: [{ path: "src/a.ts", additions: 2, deletions: 1 }],
    commits: [{ sha: "abc1234", subject: "add a" }],
    patch: "diff --git a/src/a.ts b/src/a.ts\n",
    truncated: false,
    trust: "untrusted",
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("FakeBridge returns a configured diff and null when missing", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {}, diffs: { "proj-abc:T-1": sample },
    });
    await expect(bridge.taskDiff("proj-abc", "T-1")).resolves.toEqual(sample);
    await expect(bridge.taskDiff("proj-abc", "T-404")).resolves.toBeNull();
  });

  it("TauriBridge rejects invalid task ids before calling invoke", async () => {
    const bridge = new TauriBridge();
    const mockInvoke = vi.mocked(invoke);
    for (const bad of ["../x", "a b", "a".repeat(65)]) {
      await expect(bridge.taskDiff("proj-abc", bad)).rejects.toThrow("invalid task id");
    }
    expect(mockInvoke).not.toHaveBeenCalled();
  });

  it("TauriBridge calls the task diff path for a valid id", async () => {
    const mockInvoke = vi.mocked(invoke);
    mockInvoke.mockResolvedValue(JSON.stringify(sample));
    const bridge = new TauriBridge();
    await expect(bridge.taskDiff("proj-abc", "T-1")).resolves.toEqual(sample);
    expect(mockInvoke).toHaveBeenCalledWith("api_get", { path: "/v1/projects/proj-abc/tasks/T-1/diff" });
  });

  it("TauriBridge maps an HTTP 404 rejection to null", async () => {
    const mockInvoke = vi.mocked(invoke);
    mockInvoke.mockRejectedValue("HTTP 404: task not found");
    const bridge = new TauriBridge();
    await expect(bridge.taskDiff("proj-abc", "T-1")).resolves.toBeNull();
  });

  it("TauriBridge rethrows any other error", async () => {
    const mockInvoke = vi.mocked(invoke);
    mockInvoke.mockRejectedValue("HTTP 500: boom");
    const bridge = new TauriBridge();
    await expect(bridge.taskDiff("proj-abc", "T-1")).rejects.toBe("HTTP 500: boom");
  });

  it("TauriBridge rejects an invalid project id", async () => {
    const bridge = new TauriBridge();
    await expect(bridge.taskDiff("BAD ID", "T-1")).rejects.toThrow("invalid project id");
  });
});
