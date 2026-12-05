import { describe, expect, it } from "vitest";
import type { HostProfile, HostTool, HostToolCandidate } from "../api/types";
import {
  HARNESS_NAMES,
  WORKER_PROVIDERS,
  harnessRows,
  hardwareSummary,
  isLocalWorkerModel,
  runtimeRows,
  shortHostId,
  staleness,
  toolRows,
  validateModelId,
} from "./model";

function candidate(path: string, over: Partial<HostToolCandidate> = {}): HostToolCandidate {
  return { path, auto_select: true, version: null, ...over };
}

function harness(over: Partial<HostTool> = {}): HostTool {
  return { role: "harness", found: [], selected: null, ...over };
}

function emptyProfile(over: Partial<HostProfile> = {}): HostProfile {
  return {
    host_id: "h-0123456789abcdef0123",
    name: null,
    discovered_utc: "2026-12-05T12:00:00Z",
    python: "C:/Python/python.exe",
    data_root: "C:/Users/owner/.dcc",
    hardware: { os: "Windows-11", machine: "AMD64", logical_cpus: 16 },
    tools: {},
    notes: [],
    ...over,
  };
}

const PRINCIPAL_ERROR =
  "the principal runs on the Claude subscription route: use a Claude model alias (opus, sonnet, haiku) or a claude-* id";
const MODEL_ID_ERROR = "model must be a provider model id";

function workerError(provider: string): string {
  return (
    `provider '${provider}' is not an authorized worker route (allowed: deepseek, ollama, lmstudio, llamacpp); ` +
    "the server would refuse it — adding one needs the owner's billing authorization (D14)"
  );
}

describe("harnessRows", () => {
  it("labels a found harness with an adapter and the selected candidate version", () => {
    const p = emptyProfile({
      tools: {
        claude: harness({
          found: [candidate("C:/tools/claude.exe", { version: "2.1.0" })],
          selected: "C:/tools/claude.exe",
          harness: "claude-code",
          adapter_manifest: true,
        }),
      },
    });
    const row = harnessRows(p).find((r) => r.key === "claude");
    expect(row).toEqual({
      key: "claude",
      name: "Claude Code",
      found: true,
      selected: "C:/tools/claude.exe",
      version: "2.1.0",
      adapter: true,
      adapterText: "NEXUS can drive it",
      shims: [],
      candidates: p.tools.claude.found,
    });
  });

  it("labels a found harness without an adapter manifest", () => {
    const p = emptyProfile({
      tools: {
        codex: harness({
          found: [candidate("C:/tools/codex.exe", { version: "1.2.3" })],
          selected: "C:/tools/codex.exe",
          adapter_manifest: false,
        }),
      },
    });
    const row = harnessRows(p).find((r) => r.key === "codex")!;
    expect(row.found).toBe(true);
    expect(row.version).toBe("1.2.3");
    expect(row.adapter).toBe(false);
    expect(row.adapterText).toBe("no adapter yet");
  });

  it("reports a shim-only harness as not found and flags the shim path", () => {
    const p = emptyProfile({
      tools: {
        kilo: harness({
          found: [candidate("C:/Users/owner/AppData/Roaming/npm/kilo.cmd", { auto_select: false })],
          selected: null,
          harness: "kilo",
          adapter_manifest: true,
        }),
      },
    });
    const row = harnessRows(p).find((r) => r.key === "kilo")!;
    expect(row.found).toBe(false);
    expect(row.selected).toBeNull();
    expect(row.version).toBeNull();
    expect(row.shims).toEqual(["C:/Users/owner/AppData/Roaming/npm/kilo.cmd"]);
  });

  it("creates a not-found row for every known harness missing from the profile", () => {
    const rows = harnessRows(emptyProfile({ tools: { git: { role: "tool", found: [], selected: null } } }));
    expect(rows.map((r) => r.key)).toEqual(["claude", "kilo", "codex", "gemini", "opencode"]);
    for (const row of rows) {
      expect(row.found).toBe(false);
      expect(row.selected).toBeNull();
      expect(row.version).toBeNull();
      expect(row.adapterText).toBe("no adapter yet");
      expect(row.shims).toEqual([]);
      expect(row.candidates).toEqual([]);
    }
  });

  it("appends unknown harness tools after the known ones using the key as name", () => {
    const p = emptyProfile({
      tools: {
        windsurf: harness({ harness: "windsurf", selected: "C:/tools/windsurf.exe",
                            found: [candidate("C:/tools/windsurf.exe")] }),
        claude: harness({ harness: "claude-code", selected: null }),
      },
    });
    const rows = harnessRows(p);
    expect(rows.map((r) => r.key)).toEqual(["claude", "kilo", "codex", "gemini", "opencode", "windsurf"]);
    const unknown = rows[rows.length - 1];
    expect(unknown.name).toBe("windsurf");
    expect(unknown.found).toBe(true);
  });

  it("returns no rows for a null profile", () => {
    expect(harnessRows(null)).toEqual([]);
  });

  it("keeps display order for the known names", () => {
    expect(Object.keys(HARNESS_NAMES).slice(0, 5)).toEqual(["claude", "kilo", "codex", "gemini", "opencode"]);
  });
});

describe("runtimeRows", () => {
  it("lists an installed, reachable runtime with version and model count", () => {
    const p = emptyProfile({
      tools: {
        ollama: {
          role: "local_runtime",
          found: [candidate("C:/Ollama/ollama.exe", { version: "0.6.2" })],
          selected: "C:/Ollama/ollama.exe",
          endpoint: "http://127.0.0.1:11434/api/version",
          service: { reachable: true, status: 200, version: "0.6.2", models_listed: 3 },
        },
      },
    });
    const row = runtimeRows(p).find((r) => r.key === "ollama")!;
    expect(row).toEqual({
      key: "ollama",
      name: "Ollama",
      installed: true,
      selected: "C:/Ollama/ollama.exe",
      endpoint: "http://127.0.0.1:11434/api/version",
      reachable: true,
      version: "0.6.2",
      modelsListed: 3,
      error: null,
    });
  });

  it("lists an installed, unreachable runtime with its error", () => {
    const p = emptyProfile({
      tools: {
        lms: {
          role: "local_runtime",
          found: [candidate("C:/Users/owner/.lmstudio/bin/lms.exe")],
          selected: "C:/Users/owner/.lmstudio/bin/lms.exe",
          endpoint: "http://127.0.0.1:1234/v1/models",
          service: { reachable: false, error: "URLError" },
        },
      },
    });
    const row = runtimeRows(p).find((r) => r.key === "lms")!;
    expect(row.name).toBe("LM Studio");
    expect(row.installed).toBe(true);
    expect(row.reachable).toBe(false);
    expect(row.version).toBeNull();
    expect(row.modelsListed).toBeNull();
    expect(row.error).toBe("URLError");
  });

  it("keeps Ollama and LM Studio as not-installed rows when missing", () => {
    const rows = runtimeRows(emptyProfile());
    expect(rows.map((r) => r.key)).toEqual(["ollama", "lms"]);
    expect(rows.map((r) => r.name)).toEqual(["Ollama", "LM Studio"]);
    for (const row of rows) {
      expect(row.installed).toBe(false);
      expect(row.selected).toBeNull();
      expect(row.endpoint).toBeNull();
      expect(row.reachable).toBeNull();
      expect(row.version).toBeNull();
      expect(row.modelsListed).toBeNull();
      expect(row.error).toBeNull();
    }
  });

  it("leaves reachable null when the runtime was not probed", () => {
    const p = emptyProfile({
      tools: {
        ollama: {
          role: "local_runtime",
          found: [candidate("C:/Ollama/ollama.exe")],
          selected: "C:/Ollama/ollama.exe",
          endpoint: "http://127.0.0.1:11434/api/version",
        },
      },
    });
    const row = runtimeRows(p).find((r) => r.key === "ollama")!;
    expect(row.installed).toBe(true);
    expect(row.endpoint).toBe("http://127.0.0.1:11434/api/version");
    expect(row.reachable).toBeNull();
  });

  it("returns no rows for a null profile", () => {
    expect(runtimeRows(null)).toEqual([]);
  });
});

describe("toolRows", () => {
  it("reports git with the selected version", () => {
    const p = emptyProfile({
      tools: {
        git: {
          role: "tool",
          found: [candidate("C:/Program Files/Git/cmd/git.exe", { version: "git version 2.47.0" })],
          selected: "C:/Program Files/Git/cmd/git.exe",
        },
        claude: harness({ selected: null }),
      },
    });
    expect(toolRows(p)).toEqual([
      {
        key: "git",
        name: "git",
        found: true,
        selected: "C:/Program Files/Git/cmd/git.exe",
        version: "git version 2.47.0",
      },
    ]);
  });

  it("returns no rows for a null profile", () => {
    expect(toolRows(null)).toEqual([]);
  });
});

describe("hardwareSummary", () => {
  it("formats the full summary and keeps the GPU note verbatim", () => {
    const note = "AdapterRAM from Win32_VideoController is capped at 4 GB by the API; not a VRAM measurement";
    const p = emptyProfile({
      hardware: {
        os: "Windows-11-10.0.26100",
        machine: "AMD64",
        logical_cpus: 16,
        ram_gb: 31.7,
        ram_available_gb: 12.4,
        gpus: [
          { name: "NVIDIA RTX 4070", adapter_ram_gb: 12 },
          { name: "Intel UHD Graphics", adapter_ram_gb: null },
        ],
        gpu_note: note,
      },
    });
    expect(hardwareSummary(p)).toEqual({
      os: "Windows-11-10.0.26100",
      machine: "AMD64",
      cpus: "16 logical CPUs",
      ram: "31.7 GB total, 12.4 GB free",
      gpus: ["NVIDIA RTX 4070 (12 GB)", "Intel UHD Graphics (memory unknown)"],
      gpuNote: note,
    });
  });

  it("reports missing parts as unknown", () => {
    const p = emptyProfile({
      hardware: { os: "Windows-11", machine: "AMD64", logical_cpus: null, ram_gb: 31.7, gpus: null },
    });
    const summary = hardwareSummary(p)!;
    expect(summary.cpus).toBe("unknown");
    expect(summary.ram).toBe("31.7 GB total, unknown free");
    expect(summary.gpus).toEqual([]);
    expect(summary.gpuNote).toBeNull();
  });

  it("keeps the gpu_note even when the GPU list is null", () => {
    const p = emptyProfile({
      hardware: {
        os: "Windows-11",
        machine: "AMD64",
        logical_cpus: 8,
        gpus: null,
        gpu_note: "caveat kept verbatim",
      },
    });
    expect(hardwareSummary(p)!.gpuNote).toBe("caveat kept verbatim");
    expect(hardwareSummary(p)!.gpus).toEqual([]);
  });

  it("returns null for a null profile", () => {
    expect(hardwareSummary(null)).toBeNull();
  });
});

describe("validateModelId", () => {
  it("accepts the Claude subscription aliases and claude-* ids for the principal", () => {
    for (const id of ["opus", "sonnet", "haiku", "claude-opus-4-5"]) {
      expect(validateModelId("principal", id)).toBeNull();
    }
    expect(validateModelId("principal", "  opus  ")).toBeNull();
  });

  it("rejects non-Claude principal routes with the server's exact text", () => {
    for (const id of ["gpt-4o", "deepseek/x", "claude-", "openrouter/anthropic/claude-3"]) {
      expect(validateModelId("principal", id)).toBe(PRINCIPAL_ERROR);
    }
  });

  it("accepts the authorized worker providers", () => {
    expect(WORKER_PROVIDERS).toEqual(["deepseek", "ollama", "lmstudio", "llamacpp"]);
    for (const id of ["deepseek/deepseek-chat", "ollama/qwen3:8b", "lmstudio/x"]) {
      expect(validateModelId("worker", id)).toBeNull();
    }
  });

  it("rejects unauthorized or incomplete worker routes with the server's exact text", () => {
    expect(validateModelId("worker", "openrouter/x")).toBe(workerError("openrouter"));
    expect(validateModelId("worker", "gpt-4o")).toBe(workerError("(none)"));
    expect(validateModelId("worker", "deepseek/")).toBe(workerError("deepseek"));
  });

  it("rejects ids with characters outside the provider model id set", () => {
    expect(validateModelId("principal", "opus!")).toBe(MODEL_ID_ERROR);
    expect(validateModelId("worker", "deepseek/mo del")).toBe(MODEL_ID_ERROR);
    expect(validateModelId("principal", "")).toBe(MODEL_ID_ERROR);
  });

  it("recognises local worker models only when a model part is present", () => {
    expect(isLocalWorkerModel("ollama/qwen3:8b")).toBe(true);
    expect(isLocalWorkerModel("lmstudio/lmstudio-community/qwen")).toBe(true);
    expect(isLocalWorkerModel("deepseek/deepseek-chat")).toBe(false);
    expect(isLocalWorkerModel("openrouter/x")).toBe(false);
    expect(isLocalWorkerModel("ollama")).toBe(false);
    expect(isLocalWorkerModel("ollama/")).toBe(false);
  });
});

describe("staleness", () => {
  const now = new Date("2026-12-05T12:00:00Z");

  it("counts minutes, hours and days", () => {
    expect(staleness("2026-12-05T11:55:00Z", now)).toEqual({ text: "discovered 5 minutes ago", stale: false });
    expect(staleness("2026-12-05T11:59:00Z", now)).toEqual({ text: "discovered 1 minute ago", stale: false });
    expect(staleness("2026-12-05T09:00:00Z", now)).toEqual({ text: "discovered 3 hours ago", stale: false });
    expect(staleness("2026-12-03T12:00:00Z", now)).toEqual({ text: "discovered 2 days ago", stale: true });
  });

  it("reports just now for recent and future timestamps", () => {
    expect(staleness("2026-12-05T11:59:30Z", now)).toEqual({ text: "discovered just now", stale: false });
    expect(staleness("2026-12-05T12:00:00Z", now)).toEqual({ text: "discovered just now", stale: false });
    expect(staleness("2026-12-05T12:05:00Z", now)).toEqual({ text: "discovered just now", stale: false });
  });

  it("marks exactly 24 hours as not stale but anything older as stale", () => {
    expect(staleness("2026-12-04T12:00:00Z", now)).toEqual({ text: "discovered 1 day ago", stale: false });
    expect(staleness("2026-12-04T11:59:59Z", now)).toEqual({ text: "discovered 1 day ago", stale: true });
  });

  it("reports never discovered for null, undefined and invalid timestamps", () => {
    for (const value of [null, undefined, "", "not-a-date"]) {
      expect(staleness(value, now)).toEqual({ text: "never discovered", stale: true });
    }
  });
});

describe("shortHostId", () => {
  it("takes the first eight characters or the whole shorter id", () => {
    expect(shortHostId("h-0123456789abcdef0123")).toBe("h-012345");
    expect(shortHostId("h-abc")).toBe("h-abc");
  });
});

describe("untrusted text", () => {
  it("keeps a path exactly as plain data in rows", () => {
    const attack = "<img src=x onerror=alert(1)>";
    const p = emptyProfile({
      tools: {
        kilo: harness({
          found: [candidate(attack, { auto_select: false })],
          selected: null,
          harness: "kilo",
        }),
        ollama: {
          role: "local_runtime",
          found: [],
          selected: attack,
          endpoint: attack,
          service: { reachable: false, error: attack },
        },
      },
    });
    const harnessKilo = harnessRows(p).find((r) => r.key === "kilo")!;
    expect(harnessKilo.shims).toEqual([attack]);
    expect(harnessKilo.candidates[0].path).toBe(attack);
    const runtime = runtimeRows(p).find((r) => r.key === "ollama")!;
    expect(runtime.selected).toBe(attack);
    expect(runtime.endpoint).toBe(attack);
    expect(runtime.error).toBe(attack);
  });
});
