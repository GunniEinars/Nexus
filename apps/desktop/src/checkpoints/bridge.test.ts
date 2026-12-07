// R14B: the bridge surface for checkpoints. The read is a GET through `api_get`; the write uses the dedicated
// `api_checkpoint_create` Tauri command (the webview has no generic POST) and maps its body/errors to a typed result.
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));

import { invoke } from "@tauri-apps/api/core";
import { TauriBridge } from "../api/bridge";
import type { CheckpointsInfo } from "../api/types";

const PROJECT = "proj-alpha";
const TASK = "T-1";

const INFO: CheckpointsInfo = {
  checkpoints: [{
    checkpoint_id: "CKPT-1", task_id: TASK, harness: "kilo", session_id: "s", state: "valid",
    label: "anchor", created_utc: "2026-12-07T01:00:00Z",
    git: { head: "abc", branch: "r14b" }, transcript: { support: "supported", kind: "kilo-sqlite" },
  }],
  support: { kilo: "supported" },
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("TauriBridge checkpoints read", () => {
  it("reads GET /v1/projects/{id}/checkpoints?task=<tid>", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(INFO));

    await expect(new TauriBridge().checkpoints(PROJECT, TASK)).resolves.toEqual(INFO);
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_get", {
      path: `/v1/projects/${PROJECT}/checkpoints?task=${TASK}`,
    });
  });

  it("resolves null on an older API without the route (404)", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 404: not found");
    await expect(new TauriBridge().checkpoints(PROJECT, TASK)).resolves.toBeNull();
  });

  it("propagates any other read error", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 500: boom");
    await expect(new TauriBridge().checkpoints(PROJECT, TASK)).rejects.toBe("HTTP 500: boom");
  });

  it("refuses a malformed task id locally without a request", async () => {
    await expect(new TauriBridge().checkpoints(PROJECT, "bad/id")).rejects.toThrow("invalid task id");
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });
});

describe("TauriBridge checkpoint create", () => {
  it("posts the task and label through api_checkpoint_create and parses the id", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify({ checkpoint_id: "CKPT-9" }));

    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "before refactor"))
      .resolves.toEqual({ outcome: "created", checkpoint_id: "CKPT-9" });
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_checkpoint_create", {
      projectId: PROJECT,
      body: JSON.stringify({ task: TASK, label: "before refactor" }),
    });
  });

  it("maps an HTTP error carrying a checkpoint code to a refusal", async () => {
    vi.mocked(invoke).mockRejectedValue(
      'HTTP 409: {"error": "the worktree is not clean", "code": "dirty_worktree"}');

    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x")).resolves.toEqual({
      outcome: "refused", code: "dirty_worktree", message: "the worktree is not clean",
    });
  });

  it("maps a 404 without a code to unavailable", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 404: not found");
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x"))
      .resolves.toEqual({ outcome: "unavailable", message: "checkpoints not available" });
  });

  it("maps an unparseable success body to failed", async () => {
    vi.mocked(invoke).mockResolvedValue("not json");
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x"))
      .resolves.toEqual({ outcome: "failed", message: "unexpected checkpoint response" });
  });

  it("refuses an oversized label locally without a request", async () => {
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x".repeat(201)))
      .resolves.toEqual({ outcome: "failed", message: "invalid checkpoint request" });
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });
});
