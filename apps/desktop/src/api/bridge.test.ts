// G6h/D84: the pending-device bridge. The Tauri command `api_remote_confirm` is the only POST route the desktop
// has for this; its error convention is the same as `api_post_command` (`HTTP <code>: <body>`).
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));

import { invoke } from "@tauri-apps/api/core";
import { FakeBridge, TauriBridge } from "./bridge";
import type {
  ConversationItem, CredentialService, GoalTreeInfo, PendingDevice, PreviewStatus, PreviewsInfo, ProvidersInfo,
  RuntimeSettingsInfo,
} from "./types";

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

describe("R20A runtime settings bridge", () => {
  const SETTINGS: RuntimeSettingsInfo = {
    settings: [
      { key: "max_auto_retries", group: "recovery", type: "int", label: "Retries", min: 0, max: 10, value: 3, default: 3 },
      { key: "auto_architect", group: "autonomy", type: "bool", label: "Auto principal", value: false, default: false },
    ],
    groups: ["recovery", "autonomy", "resources"],
    applies: "next supervisor tick",
  };

  it("TauriBridge reads GET /v1/projects/{id}/settings", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(SETTINGS));
    await expect(new TauriBridge().runtimeSettings("proj-alpha")).resolves.toEqual(SETTINGS);
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_get", { path: "/v1/projects/proj-alpha/settings" });
  });

  it("TauriBridge resolves null when an older API has no settings route (404)", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 404: not found");
    await expect(new TauriBridge().runtimeSettings("proj-alpha")).resolves.toBeNull();
  });

  it("setRuntimeSettings posts only the changed keys and polls the command to success", async () => {
    const calls: { command: string; args: Record<string, unknown> }[] = [];
    let postedId = "";
    vi.mocked(invoke).mockImplementation(((command: string, args: Record<string, unknown>) => {
      calls.push({ command, args });
      if (command === "api_post_command") {
        postedId = (JSON.parse(String(args.body)) as { command_id: string }).command_id;
        return Promise.resolve(JSON.stringify({ command_id: postedId, state: "accepted", duplicate: false,
          supervisor_running: true, note: "accepted" }));
      }
      return Promise.resolve(JSON.stringify({
        command_id: postedId, kind: "set_runtime_settings", args: {}, issued_by: "owner",
        issued_at_utc: "2026-12-07T00:00:00Z", state: "succeeded",
        result: { before: { max_auto_retries: 3 }, after: { max_auto_retries: 5 },
                  applies: "next supervisor tick (no restart)" },
        updated_at_utc: "2026-12-07T00:00:01Z",
      }));
    }) as unknown as typeof invoke);

    const result = await new TauriBridge().setRuntimeSettings("proj-alpha", { max_auto_retries: 5 }, "tune retries");
    expect(result).toEqual({
      outcome: "applied", before: { max_auto_retries: 3 }, after: { max_auto_retries: 5 },
      applies: "next supervisor tick (no restart)",
    });
    const post = calls.find((c) => c.command === "api_post_command");
    expect(post).toBeDefined();
    const body = JSON.parse(String(post!.args.body)) as { kind: string; args: Record<string, unknown> };
    expect(body.kind).toBe("set_runtime_settings");
    expect(body.args).toEqual({ settings: { max_auto_retries: 5 }, reason: "tune retries" });
    expect(calls.some((c) => c.command === "api_get" && String(c.args.path).endsWith(`/commands/${postedId}`))).toBe(true);
  });

  it("setRuntimeSettings surfaces the server's rejection text", async () => {
    const record = {
      command_id: "c-rejected", kind: "set_runtime_settings", args: {}, issued_by: "owner",
      issued_at_utc: "2026-12-07T00:00:00Z", state: "rejected",
      result: { error: "max_auto_retries must be a whole number from 0 to 10" },
      updated_at_utc: "2026-12-07T00:00:01Z",
    };
    vi.mocked(invoke).mockImplementation(((command: string) => {
      if (command === "api_post_command") {
        return Promise.resolve(JSON.stringify({ command_id: "c-rejected", state: "accepted", duplicate: false,
          supervisor_running: true, note: "" }));
      }
      return Promise.resolve(JSON.stringify(record));
    }) as unknown as typeof invoke);

    await expect(new TauriBridge().setRuntimeSettings("proj-alpha", { max_auto_retries: 99 }))
      .resolves.toEqual({ outcome: "rejected",
        message: "max_auto_retries must be a whole number from 0 to 10" });
  });

  it("setRuntimeSettings refuses an empty request locally without invoking", async () => {
    await expect(new TauriBridge().setRuntimeSettings("proj-alpha", {}))
      .resolves.toMatchObject({ outcome: "failed" });
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });

  it("FakeBridge records the exact changed keys and updates the seeded registry", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {},
      runtimeSettingsInfo: { "proj-alpha": SETTINGS } });
    await expect(bridge.setRuntimeSettings("proj-alpha", { max_auto_retries: 5 }, "tune"))
      .resolves.toMatchObject({ outcome: "applied" });
    expect(bridge.runtimeSettingCalls).toEqual([
      { projectId: "proj-alpha", settings: { max_auto_retries: 5 }, reason: "tune" },
    ]);
    expect(bridge.submitted[0]).toMatchObject({ kind: "set_runtime_settings",
      args: { settings: { max_auto_retries: 5 }, reason: "tune" } });
    const reloaded = await bridge.runtimeSettings("proj-alpha");
    expect(reloaded?.settings.find((s) => s.key === "max_auto_retries")?.value).toBe(5);
  });
});

describe("R20A provider policy bridge", () => {
  const PROVIDERS: ProvidersInfo = {
    providers: [
      { provider: "deepseek", mode: "paid_capped", configured_mode: "paid_capped", mechanism: "prepaid",
        budgets: { daily: 5 }, models: ["deepseek-chat"], problems: [] },
    ],
    legacy: "providers without an entry keep their existing behaviour",
    modes: ["disabled", "free_only", "paid_uncapped", "paid_capped"],
    mechanisms: ["free_tier", "prepaid", "pay_as_you_go", "subscription", "local"],
  };

  it("TauriBridge reads GET /v1/providers", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(PROVIDERS));
    await expect(new TauriBridge().providers()).resolves.toEqual(PROVIDERS);
    expect(vi.mocked(invoke)).toHaveBeenCalledWith("api_get", { path: "/v1/providers" });
  });

  it("TauriBridge resolves null when an older API has no providers route (404)", async () => {
    vi.mocked(invoke).mockRejectedValue("HTTP 404: not found");
    await expect(new TauriBridge().providers()).resolves.toBeNull();
  });

  it("setProviderPolicy posts the entry and polls the command to success", async () => {
    const calls: { command: string; args: Record<string, unknown> }[] = [];
    let postedId = "";
    vi.mocked(invoke).mockImplementation(((command: string, args: Record<string, unknown>) => {
      calls.push({ command, args });
      if (command === "api_post_command") {
        postedId = (JSON.parse(String(args.body)) as { command_id: string }).command_id;
        return Promise.resolve(JSON.stringify({ command_id: postedId, state: "accepted", duplicate: false,
          supervisor_running: true, note: "" }));
      }
      return Promise.resolve(JSON.stringify({
        command_id: postedId, kind: "set_provider_policy", args: {}, issued_by: "owner",
        issued_at_utc: "2026-12-07T00:00:00Z", state: "succeeded",
        result: { provider: "groq", before: "legacy", after: "free_only",
                  note: "budgets are estimates; provider billing is authoritative" },
        updated_at_utc: "2026-12-07T00:00:01Z",
      }));
    }) as unknown as typeof invoke);

    const entry = { mode: "free_only" as const, mechanism: "free_tier" as const };
    await expect(new TauriBridge().setProviderPolicy("proj-alpha", "groq", entry))
      .resolves.toEqual({ outcome: "applied", provider: "groq", before: "legacy", after: "free_only",
        note: "budgets are estimates; provider billing is authoritative" });
    const post = calls.find((c) => c.command === "api_post_command");
    const body = JSON.parse(String(post!.args.body)) as { kind: string; args: Record<string, unknown> };
    expect(body.kind).toBe("set_provider_policy");
    expect(body.args).toEqual({ provider: "groq", entry });
  });

  it("setProviderPolicy surfaces a rejection and refuses an empty provider locally", async () => {
    vi.mocked(invoke).mockImplementation(((command: string) => {
      if (command === "api_post_command") {
        return Promise.resolve(JSON.stringify({ command_id: "c1", state: "accepted", duplicate: false,
          supervisor_running: true, note: "" }));
      }
      return Promise.resolve(JSON.stringify({
        command_id: "c1", kind: "set_provider_policy", args: {}, issued_by: "owner",
        issued_at_utc: "2026-12-07T00:00:00Z", state: "rejected",
        result: { error: "a paid usage mode needs a paid billing mechanism" },
        updated_at_utc: "2026-12-07T00:00:01Z",
      }));
    }) as unknown as typeof invoke);

    await expect(new TauriBridge().setProviderPolicy("proj-alpha", "groq",
      { mode: "paid_capped", mechanism: "free_tier" }))
      .resolves.toEqual({ outcome: "rejected", message: "a paid usage mode needs a paid billing mechanism" });

    vi.mocked(invoke).mockClear();
    await expect(new TauriBridge().setProviderPolicy("proj-alpha", "  ",
      { mode: "free_only", mechanism: "free_tier" })).resolves.toMatchObject({ outcome: "failed" });
    expect(vi.mocked(invoke)).not.toHaveBeenCalled();
  });

  it("FakeBridge records the entry and updates the seeded report", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, providersInfo: PROVIDERS });
    const entry = { mode: "paid_capped" as const, mechanism: "prepaid" as const, budgets: { daily: 9 } };
    await expect(bridge.setProviderPolicy("proj-alpha", "deepseek", entry, "raise cap"))
      .resolves.toMatchObject({ outcome: "applied", provider: "deepseek", before: "paid_capped", after: "paid_capped" });
    expect(bridge.providerPolicyCalls).toEqual([
      { projectId: "proj-alpha", provider: "deepseek", entry, reason: "raise cap" },
    ]);
    expect(bridge.submitted[0]).toMatchObject({ kind: "set_provider_policy",
      args: { provider: "deepseek", entry, reason: "raise cap" } });
    const report = await bridge.providers();
    expect(report?.providers[0].budgets).toEqual({ daily: 9 });
  });
});

describe("R22A service keys and NEXUS services bridge", () => {
  const DEEPSEEK: CredentialService = {
    name: "deepseek", label: "DeepSeek API", used_by: "Kilo workers on deepseek/* models",
    env: "DEEPSEEK_API_KEY", url: "https://platform.deepseek.com/api_keys",
    present: false, set_utc: null,
  };

  it("credentialServices invokes credential_services and parses the services", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify({ services: [DEEPSEEK] }));
    await expect(new TauriBridge().credentialServices()).resolves.toEqual([DEEPSEEK]);
    expect(invoke).toHaveBeenCalledWith("credential_services");
  });

  it("setCredential passes name and secret to credential_set and keeps only the stored result", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify({ name: "deepseek", stored: true }));
    await expect(new TauriBridge().setCredential("deepseek", "sk-secret"))
      .resolves.toEqual({ name: "deepseek", stored: true });
    expect(invoke).toHaveBeenCalledWith("credential_set", { name: "deepseek", secret: "sk-secret" });
  });

  it("removeCredential invokes credential_remove and parses the result", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify({ name: "deepseek", removed: true }));
    await expect(new TauriBridge().removeCredential("deepseek")).resolves.toEqual({ name: "deepseek", removed: true });
    expect(invoke).toHaveBeenCalledWith("credential_remove", { name: "deepseek" });
  });

  it("serviceControl invokes dcc_control with no project and parses JSON status", async () => {
    vi.mocked(invoke).mockResolvedValue(JSON.stringify({ enabled: true, running: true, services: { api: "ok" } }));
    await expect(new TauriBridge().serviceControl("keeper_status"))
      .resolves.toEqual({ enabled: true, running: true, services: { api: "ok" } });
    expect(invoke).toHaveBeenCalledWith("dcc_control", { action: "keeper_status", projectId: null });
  });

  it("serviceControl carries a plain-text API answer in message", async () => {
    vi.mocked(invoke).mockResolvedValue("API starting");
    await expect(new TauriBridge().serviceControl("api_start")).resolves.toEqual({ message: "API starting" });
    expect(invoke).toHaveBeenCalledWith("dcc_control", { action: "api_start", projectId: null });
  });

  it("propagates a launcher failure", async () => {
    vi.mocked(invoke).mockRejectedValue("no promoted DCC runtime (bin/launcher.json missing)");
    await expect(new TauriBridge().setCredential("deepseek", "sk-secret"))
      .rejects.toBe("no promoted DCC runtime (bin/launcher.json missing)");
  });

  it("FakeBridge records key calls, updates presence and drives the service state", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {}, credentialServicesInfo: [{ ...DEEPSEEK }],
      keeperInfo: { enabled: false, running: false }, autostartInfo: false,
    });
    await expect(bridge.setCredential("deepseek", "sk-secret")).resolves.toEqual({ name: "deepseek", stored: true });
    expect(bridge.setCredentialCalls).toEqual([{ name: "deepseek", secret: "sk-secret" }]);
    await expect(bridge.credentialServices()).resolves.toMatchObject([{ name: "deepseek", present: true }]);
    await expect(bridge.removeCredential("deepseek")).resolves.toEqual({ name: "deepseek", removed: true });
    expect(bridge.removeCredentialCalls).toEqual(["deepseek"]);
    await expect(bridge.credentialServices()).resolves.toMatchObject([{ name: "deepseek", present: false }]);

    await expect(bridge.serviceControl("keeper_enable")).resolves.toEqual({ enabled: true, started: true });
    await expect(bridge.serviceControl("keeper_status")).resolves.toMatchObject({ enabled: true, running: true });
    await expect(bridge.serviceControl("autostart_on")).resolves.toEqual({ autostart: true });
    await expect(bridge.serviceControl("autostart_status")).resolves.toEqual({ autostart: true });
    expect(bridge.serviceControlCalls).toEqual([
      "keeper_enable", "keeper_status", "autostart_on", "autostart_status",
    ]);
  });
});

describe("R25A/D134 latest-first conversation pages", () => {
  it("conversationLatest asks for the newest page with before=9007199254740991", async () => {
    const body = { items: [], next_after: 0, messages: [], earlier: false, first_seq: null };
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(body));
    await expect(new TauriBridge().conversationLatest("proj-alpha", 500)).resolves.toEqual(body);
    expect(invoke).toHaveBeenCalledWith("api_get", {
      path: "/v1/projects/proj-alpha/conversation?before=9007199254740991&limit=500",
    });
  });

  it("conversationBefore uses first_seq as the cursor and passes earlier/first_seq through", async () => {
    const body = {
      items: [], next_after: 900, messages: [], earlier: true, first_seq: 901,
    };
    vi.mocked(invoke).mockResolvedValue(JSON.stringify(body));
    await expect(new TauriBridge().conversationBefore("proj-alpha", 1200, 500)).resolves.toEqual(body);
    expect(invoke).toHaveBeenCalledWith("api_get", {
      path: "/v1/projects/proj-alpha/conversation?before=1200&limit=500",
    });
  });

  it("FakeBridge slices the seeded history the way before= does", async () => {
    const items = [1, 2, 3, 4, 5].map((seq) => ({ seq }) as unknown as ConversationItem);
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {},
      conversation: { p1: { items, next_after: 5, messages: [] } },
    });
    await expect(bridge.conversationLatest("p1", 2)).resolves.toMatchObject({
      items: [{ seq: 4 }, { seq: 5 }], earlier: true, first_seq: 4,
    });
    await expect(bridge.conversationBefore("p1", 4, 2)).resolves.toMatchObject({
      items: [{ seq: 2 }, { seq: 3 }], earlier: true, first_seq: 2,
    });
    await expect(bridge.conversationBefore("p1", 2, 2)).resolves.toMatchObject({
      items: [{ seq: 1 }], earlier: false, first_seq: 1,
    });
  });
});
