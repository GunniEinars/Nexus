// R14B/D111: the bridge surface for checkpoints. The read is a GET through `api_get`; the write is the owner command
// `checkpoint_create` through `api_post_command`, then the command's result through `api_get` (no new Tauri command).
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
  function route(status: { state: string; result: Record<string, unknown> | null } | "404") {
    vi.mocked(invoke).mockImplementation(async (cmd: string, args?: unknown) => {
      if (cmd === "api_post_command") return JSON.stringify({ command_id: "x", state: "accepted", duplicate: false });
      if (cmd === "api_get" && String((args as { path: string }).path).includes("/commands/")) {
        if (status === "404") throw "HTTP 404: not found";
        return JSON.stringify({ command_id: "x", kind: "checkpoint_create", ...status });
      }
      throw new Error(`unexpected ${cmd}`);
    });
  }

  it("submits checkpoint_create through api_post_command and returns the created id", async () => {
    route({ state: "succeeded", result: { checkpoint_id: "CKPT-9", support: "partial" } });
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "before refactor", 1000, 1))
      .resolves.toEqual({ outcome: "created", checkpoint_id: "CKPT-9" });
    const post = vi.mocked(invoke).mock.calls.find((c) => c[0] === "api_post_command")!;
    const body = JSON.parse((post[1] as { body: string }).body);
    expect(body.kind).toBe("checkpoint_create");
    expect(body.args).toEqual({ task: TASK, label: "before refactor" });
  });

  it("maps a rejected command with a checkpoint code to a refusal", async () => {
    route({ state: "rejected", result: { error: "the worktree is not clean", code: "dirty_worktree" } });
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x", 1000, 1)).resolves.toEqual({
      outcome: "refused", code: "dirty_worktree", message: "the worktree is not clean",
    });
  });

  it("maps an API that does not know the command to unavailable", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 400: unknown command kind checkpoint_create");
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x", 1000, 1))
      .resolves.toEqual({ outcome: "unavailable", message: "checkpoints not available" });
  });

  it("reports a queued command honestly when no supervisor answers in time", async () => {
    route({ state: "accepted", result: null });
    const r = await new TauriBridge().createCheckpoint(PROJECT, TASK, "x", 20, 5);
    expect(r.outcome).toBe("failed");
    expect(r.outcome === "failed" && r.message).toContain("queued");
  });

  it("refuses an oversized label locally without a request", async () => {
    await expect(new TauriBridge().createCheckpoint(PROJECT, TASK, "x".repeat(201)))
      .resolves.toEqual({ outcome: "failed", message: "invalid checkpoint request" });
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });
});
