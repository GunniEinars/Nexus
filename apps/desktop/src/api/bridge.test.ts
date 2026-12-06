// G6h/D84: the pending-device bridge. The Tauri command `api_remote_confirm` is the only POST route the desktop
// has for this; its error convention is the same as `api_post_command` (`HTTP <code>: <body>`).
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));

import { invoke } from "@tauri-apps/api/core";
import { FakeBridge, TauriBridge } from "./bridge";
import type { GoalTreeInfo, PendingDevice, PreviewStatus, PreviewsInfo } from "./types";

const DEVICE: PendingDevice = {
  device_id: "dev-0123456789",
  name: "Pixel 9",
  projects: ["proj-alpha"],
  redeemed_utc: "2026-12-06T06:00:00Z",
  confirmation_code: "123456",
};

const CONFIRM_OK = JSON.stringify({ device_id: DEVICE.device_id, status: "active", confirmed_by: "desktop" });

beforeEach(() => {
  vi.clearAllMocks();
});

describe("TauriBridge remote pending", () => {
  it("parses the pending list from GET /v1/remote/pending", async () => {
    const mockInvoke = vi.mocked(invoke);
    mockInvoke.mockResolvedValue(JSON.stringify({ pending: [DEVICE] }));

    await expect(new TauriBridge().remotePending()).resolves.toEqual([DEVICE]);
    expect(mockInvoke).toHaveBeenCalledWith("api_get", { path: "/v1/remote/pending" });
  });

  it("resolves an empty list when an older API has no pending route (404)", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 404: not found");
    await expect(new TauriBridge().remotePending()).resolves.toEqual([]);
  });

  it("propagates any other pending error", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 500: boom");
    await expect(new TauriBridge().remotePending()).rejects.toBe("HTTP 500: boom");
  });
});

describe("TauriBridge remote confirm", () => {
  it("invokes api_remote_confirm with the device and code and maps 200 to confirmed", async () => {
    const mockInvoke = vi.mocked(invoke);
    mockInvoke.mockResolvedValue(CONFIRM_OK);

    await expect(new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toEqual({ outcome: "confirmed", device_id: DEVICE.device_id });
    expect(mockInvoke).toHaveBeenCalledWith("api_remote_confirm", {
      deviceId: DEVICE.device_id, confirmationCode: DEVICE.confirmation_code,
    });
  });

  it("maps an HTTP 409 rejection to mismatch", async () => {
    vi.mocked(invoke).mockRejectedValue('HTTP 409: {"error": "no pending device with that id and code"}');
    await expect(new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toMatchObject({ outcome: "mismatch" });
  });

  it("maps an HTTP 400 rejection to invalid", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 400: bad request");
    await expect(new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toMatchObject({ outcome: "invalid" });
  });

  it("maps an HTTP 429 rejection to rate_limited", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 429: too many commands");
    await expect(new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toMatchObject({ outcome: "rate_limited" });
  });

  it("maps any other rejection to failed with the message", async () => {
    vi.mocked(invoke).mockRejectedValue("API unreachable: connection refused");
    await expect(new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toEqual({ outcome: "failed", detail: "API unreachable: connection refused" });
  });

  it("truncates a long failure detail to 300 characters", async () => {
    vi.mocked(invoke).mockRejectedValue("x".repeat(500));
    const result = await new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code);
    expect(result.outcome).toBe("failed");
    expect("detail" in result ? result.detail.length : -1).toBe(300);
  });

  it("rejects a malformed device id or code locally without invoking", async () => {
    const bridge = new TauriBridge();
    const cases: [string, string][] = [
      ["dev-XYZ", "123456"],
      ["device-0123456789", "123456"],
      [DEVICE.device_id, "12ab56"],
      [DEVICE.device_id, "12345"],
      [DEVICE.device_id, "1234567"],
    ];
    for (const [id, code] of cases) {
      await expect(bridge.remoteConfirm(id, code)).resolves.toMatchObject({ outcome: "invalid" });
    }
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });

  it("resolves a successful body that does not report the device id", async () => {
    vi.mocked(invoke).mockResolvedValue("not json");
    await expect(new TauriBridge().remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toEqual({ outcome: "confirmed", device_id: DEVICE.device_id });
  });
});

describe("FakeBridge remote pending", () => {
  it("returns copies of the seeded devices and records a confirmed removal", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {}, remotePending: [DEVICE],
    });
    const list = await bridge.remotePending();
    expect(list).toEqual([DEVICE]);
    expect(list[0]).not.toBe(DEVICE);

    await expect(bridge.remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toEqual({ outcome: "confirmed", device_id: DEVICE.device_id });
    await expect(bridge.remotePending()).resolves.toEqual([]);
    expect(bridge.remoteConfirms).toEqual([{ deviceId: DEVICE.device_id, code: DEVICE.confirmation_code }]);
  });

  it("resolves mismatch for a wrong code and keeps the device", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, remotePending: [DEVICE] });
    await expect(bridge.remoteConfirm(DEVICE.device_id, "000000")).resolves.toMatchObject({ outcome: "mismatch" });
    await expect(bridge.remotePending()).resolves.toHaveLength(1);
  });

  it("allows a test to force an outcome", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, remotePending: [DEVICE] });
    bridge.remoteConfirmError = { outcome: "rate_limited", detail: "slow down" };
    await expect(bridge.remoteConfirm(DEVICE.device_id, DEVICE.confirmation_code))
      .resolves.toEqual({ outcome: "rate_limited", detail: "slow down" });
    await expect(bridge.remotePending()).resolves.toHaveLength(1);
  });
});

describe("R1B goal tree bridge", () => {
  const TREE: GoalTreeInfo = {
    tree: [{
      goal_id: "G1", title: "Root", level: "project", state: "active", parent_id: null,
      criteria: { total: 2, met: 1, items: [] }, depends_on: [], blocked_reason: null, children: [],
    }],
    count: 1, truncated: false, schema: "v4",
  };

  it("TauriBridge reads GET /v1/projects/{id}/goals/tree", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(TREE));
    await expect(new TauriBridge().goalTree("proj-alpha")).resolves.toEqual(TREE);
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_get", { path: "/v1/projects/proj-alpha/goals/tree" });
  });

  it("TauriBridge resolves null when an older API has no tree route (404)", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 404: not found");
    await expect(new TauriBridge().goalTree("proj-alpha")).resolves.toBeNull();
  });

  it("FakeBridge returns the seeded tree or null", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, goalTrees: { "proj-alpha": TREE } });
    await expect(bridge.goalTree("proj-alpha")).resolves.toEqual(TREE);
    await expect(bridge.goalTree("other")).resolves.toBeNull();
  });
});

describe("R1E previews bridge", () => {
  const RECORD: PreviewStatus = {
    task_id: "T1", name: "web", state: "ready", port: 41123, url: "http://127.0.0.1:41123/",
    pid: 123, started_at: "2026-12-06T00:00:00Z", ready_at: "2026-12-06T00:00:01Z", ended_at: null,
    detail: "ready",
  };
  const INFO: PreviewsInfo = { configured: ["web"], previews: [RECORD], launcher: "bound" };

  it("TauriBridge reads GET /v1/projects/{id}/tasks/{task}/previews", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(INFO));
    await expect(new TauriBridge().previews("proj-alpha", "T1")).resolves.toEqual(INFO);
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_get", {
      path: "/v1/projects/proj-alpha/tasks/T1/previews",
    });
  });

  it("start invokes api_preview_control with action start and parses the record", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(RECORD));
    await expect(new TauriBridge().previewStart("proj-alpha", "T1", "web"))
      .resolves.toEqual({ outcome: "started", preview: RECORD });
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_preview_control", {
      projectId: "proj-alpha", taskId: "T1", name: "web", action: "start",
    });
  });

  it("stop invokes api_preview_control with action stop", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify({ ...RECORD, state: "stopped", url: null }));
    await expect(new TauriBridge().previewStop("proj-alpha", "T1", "web"))
      .resolves.toMatchObject({ outcome: "stopped", preview: { state: "stopped" } });
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_preview_control", {
      projectId: "proj-alpha", taskId: "T1", name: "web", action: "stop",
    });
  });

  it("maps every HTTP failure to a typed outcome and never rejects", async () => {
    const cases: [string, string][] = [
      ["HTTP 503: {\"error\": \"preview launcher not configured\"}", "unconfigured"],
      ["HTTP 409: {\"error\": \"task is not live\"}", "conflict"],
      ["HTTP 404: {\"error\": \"unknown preview\"}", "not_found"],
      ["HTTP 429: {\"error\": \"too many commands\"}", "rate_limited"],
      ["HTTP 400: {\"error\": \"bad id\"}", "failed"],
      ["API unreachable: connection refused", "failed"],
    ];
    for (const [error, outcome] of cases) {
      vi.mocked(invoke).mockRejectedValue(error);
      await expect(new TauriBridge().previewStart("proj-alpha", "T1", "web"))
        .resolves.toMatchObject({ outcome });
    }
  });

  it("bounds a long failure detail to 300 characters", async () => {
    vi.mocked(invoke).mockRejectedValue("x".repeat(500));
    const result = await new TauriBridge().previewStart("proj-alpha", "T1", "web");
    expect(result.outcome).toBe("failed");
    expect(result.detail?.length).toBe(300);
  });

  it("refuses malformed ids locally without invoking", async () => {
    const bridge = new TauriBridge();
    expect((await bridge.previewStart("BAD", "T1", "web")).outcome).toBe("failed");
    expect((await bridge.previewStart("proj-alpha", "a/b", "web")).outcome).toBe("failed");
    expect((await bridge.previewStart("proj-alpha", "T1", "Web")).outcome).toBe("failed");
    expect((await bridge.previewStop("proj-alpha", "T1", "bad name")).outcome).toBe("failed");
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });

  it("FakeBridge seeds previews and records start/stop calls", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {}, previews: { "proj-alpha:T1": INFO },
    });
    await expect(bridge.previews("proj-alpha", "T1")).resolves.toEqual(INFO);
    await expect(bridge.previews("proj-alpha", "T2")).resolves.toEqual({
      configured: [], previews: [], launcher: "unbound",
    });
    await expect(bridge.previewStart("proj-alpha", "T1", "web")).resolves.toEqual({ outcome: "started" });
    bridge.previewResults.stop = { outcome: "rate_limited", detail: "slow down" };
    await expect(bridge.previewStop("proj-alpha", "T1", "web")).resolves.toEqual({
      outcome: "rate_limited", detail: "slow down",
    });
    expect(bridge.previewCalls).toEqual([
      { action: "start", projectId: "proj-alpha", taskId: "T1", name: "web" },
      { action: "stop", projectId: "proj-alpha", taskId: "T1", name: "web" },
    ]);
  });
});
