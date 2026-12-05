// Connections and Team Builder model helpers (W5A, D62).
//
// Pure functions only: no React, no DOM, no I/O. Everything that comes from a host profile or the
// server (paths, versions, endpoints, error strings, model ids) is untrusted display text.
import type { HostProfile, HostTool, HostToolCandidate } from "../api/types";

/** Display names for the `tools` keys in `config/discovery.json`, in display order. */
export const HARNESS_NAMES = {
  claude: "Claude Code",
  kilo: "Kilo",
  codex: "Codex",
  gemini: "Gemini",
  opencode: "opencode",
  ollama: "Ollama",
  lms: "LM Studio",
  git: "git",
} as const;

/** Known harness keys, in display order (the first five `discovery.json` entries). */
const HARNESS_KEYS = ["claude", "kilo", "codex", "gemini", "opencode"] as const;

/** Known local-runtime keys, in display order. */
const RUNTIME_KEYS = ["ollama", "lms"] as const;

const ADAPTER_TEXT = { yes: "NEXUS can drive it", no: "no adapter yet" } as const;

export interface HarnessRow {
  key: string;
  name: string;
  found: boolean;
  selected: string | null;
  version: string | null;
  adapter: boolean;
  adapterText: "NEXUS can drive it" | "no adapter yet";
  shims: string[];
  candidates: HostToolCandidate[];
}

export interface RuntimeRow {
  key: string;
  name: string;
  installed: boolean;
  selected: string | null;
  endpoint: string | null;
  reachable: boolean | null;
  version: string | null;
  modelsListed: number | null;
  error: string | null;
}

export interface ToolRow {
  key: string;
  name: string;
  found: boolean;
  selected: string | null;
  version: string | null;
}

export interface HardwareSummary {
  os: string;
  machine: string;
  cpus: string;
  ram: string;
  gpus: string[];
  gpuNote: string | null;
}

export type Role = "principal" | "worker";

export const WORKER_PROVIDERS = ["deepseek", "ollama", "lmstudio", "llamacpp"] as const;

const MODEL_ID_RE = /^[A-Za-z0-9._:/-]{1,100}$/;
const PRINCIPAL_MODEL_RE = /^(opus|sonnet|haiku|claude-[a-z0-9.-]{3,60})$/;

/** Exact client-side text of the server's model rejections (commands.py / orch.py, D62). */
const MODEL_ID_ERROR = "model must be a provider model id";
const PRINCIPAL_ERROR =
  "the principal runs on the Claude subscription route: use a Claude model alias (opus, sonnet, haiku) or a claude-* id";

function workerRouteError(provider: string): string {
  return (
    `provider '${provider || "(none)"}' is not an authorized worker route ` +
    "(allowed: deepseek, ollama, lmstudio, llamacpp); the server would refuse it — adding one needs the owner's billing " +
    "authorization (D14)"
  );
}

function candidatesOf(tool: HostTool | undefined): HostToolCandidate[] {
  return tool?.found ? tool.found.slice() : [];
}

/** The version of the selected candidate, or null when none was selected or it was not read. */
function selectedVersion(tool: HostTool | undefined): string | null {
  if (!tool?.selected) return null;
  const hit = candidatesOf(tool).find((c) => c.path === tool.selected);
  return hit?.version ?? null;
}

function shimPaths(tool: HostTool | undefined): string[] {
  return candidatesOf(tool)
    .filter((c) => c.auto_select === false)
    .map((c) => c.path);
}

function harnessRow(key: string, name: string, tool: HostTool | undefined): HarnessRow {
  const selected = tool?.selected ?? null;
  const adapter = tool?.adapter_manifest === true;
  return {
    key,
    name,
    found: selected !== null,
    selected,
    version: selectedVersion(tool),
    adapter,
    adapterText: adapter ? ADAPTER_TEXT.yes : ADAPTER_TEXT.no,
    shims: shimPaths(tool),
    candidates: candidatesOf(tool),
  };
}

/**
 * One row per harness: the known ones in display order (a not-found row when the profile does not
 * have them), then any unknown harness the profile reports. A null profile yields no rows.
 */
export function harnessRows(profile: HostProfile | null): HarnessRow[] {
  if (!profile) return [];
  const tools = profile.tools ?? {};
  const present = Object.entries(tools).filter(([, t]) => t.role === "harness");
  const presentKeys = new Set(present.map(([key]) => key));
  const rows: HarnessRow[] = [];
  for (const key of HARNESS_KEYS) {
    rows.push(harnessRow(key, HARNESS_NAMES[key], presentKeys.has(key) ? tools[key] : undefined));
  }
  for (const [key, tool] of present) {
    if (!(HARNESS_KEYS as readonly string[]).includes(key)) rows.push(harnessRow(key, key, tool));
  }
  return rows;
}

function runtimeRow(key: string, name: string, tool: HostTool | undefined): RuntimeRow {
  const service = tool?.service;
  return {
    key,
    name,
    installed: tool?.selected != null,
    selected: tool?.selected ?? null,
    endpoint: tool?.endpoint ?? null,
    reachable: service ? service.reachable : null,
    version: service?.version ?? null,
    modelsListed: service?.models_listed ?? null,
    error: service?.error ?? null,
  };
}

/**
 * Ollama and LM Studio are always listed (not-installed rows when absent), followed by any other
 * local runtime in the profile. `reachable` stays null when the runtime was not probed.
 */
export function runtimeRows(profile: HostProfile | null): RuntimeRow[] {
  if (!profile) return [];
  const tools = profile.tools ?? {};
  const present = Object.entries(tools).filter(([, t]) => t.role === "local_runtime");
  const presentKeys = new Set(present.map(([key]) => key));
  const rows: RuntimeRow[] = [];
  for (const key of RUNTIME_KEYS) {
    rows.push(runtimeRow(key, HARNESS_NAMES[key], presentKeys.has(key) ? tools[key] : undefined));
  }
  for (const [key, tool] of present) {
    if (!(RUNTIME_KEYS as readonly string[]).includes(key)) {
      rows.push(runtimeRow(key, (HARNESS_NAMES as Record<string, string>)[key] ?? key, tool));
    }
  }
  return rows;
}

/** One row per tool role (`git`), in profile order. */
export function toolRows(profile: HostProfile | null): ToolRow[] {
  if (!profile) return [];
  const rows: ToolRow[] = [];
  for (const [key, tool] of Object.entries(profile.tools ?? {})) {
    if (tool.role !== "tool") continue;
    const selected = tool.selected ?? null;
    rows.push({
      key,
      name: (HARNESS_NAMES as Record<string, string>)[key] ?? key,
      found: selected !== null,
      selected,
      version: selectedVersion(tool),
    });
  }
  return rows;
}

function finite(value: number | null | undefined): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** CPU / RAM / GPU figures with one decimal for RAM; a missing part is reported as unknown. */
export function hardwareSummary(profile: HostProfile | null): HardwareSummary | null {
  if (!profile) return null;
  const hw = profile.hardware;
  const cpus = finite(hw.logical_cpus);
  const total = finite(hw.ram_gb);
  const free = finite(hw.ram_available_gb);

  let ram: string;
  if (total === null && free === null) {
    ram = "unknown";
  } else {
    const parts: string[] = [
      total !== null ? `${total.toFixed(1)} GB total` : "unknown total",
      free !== null ? `${free.toFixed(1)} GB free` : "unknown free",
    ];
    ram = parts.join(", ");
  }

  const gpus = (hw.gpus ?? []).map((g) => {
    const memory = finite(g.adapter_ram_gb);
    return memory !== null ? `${g.name} (${memory} GB)` : `${g.name} (memory unknown)`;
  });

  return {
    os: hw.os,
    machine: hw.machine,
    cpus: cpus !== null ? `${cpus} logical CPUs` : "unknown",
    ram,
    gpus,
    // The caveat about the GPU memory figure is never dropped.
    gpuNote: hw.gpu_note ?? null,
  };
}

/** Client-side mirror of the server's `set_model` route rules (commands.py, orch.py, D62). */
export function validateModelId(role: Role, model: string): string | null {
  const id = model.trim();
  if (!MODEL_ID_RE.test(id)) return MODEL_ID_ERROR;

  if (role === "principal") {
    return PRINCIPAL_MODEL_RE.test(id) ? null : PRINCIPAL_ERROR;
  }

  const slash = id.indexOf("/");
  const provider = slash >= 0 ? id.slice(0, slash) : "";
  const modelPart = slash >= 0 ? id.slice(slash + 1) : "";
  if (!(WORKER_PROVIDERS as readonly string[]).includes(provider) || !modelPart) {
    return workerRouteError(provider);
  }
  return null;
}

/** True for an `ollama/`, `lmstudio/` or `llamacpp/` worker id (mirrors localroute.split_model). */
export function isLocalWorkerModel(model: string): boolean {
  const id = model.trim();
  const slash = id.indexOf("/");
  if (slash < 0) return false;
  const provider = id.slice(0, slash);
  return (provider === "ollama" || provider === "lmstudio" || provider === "llamacpp") && id.slice(slash + 1).length > 0;
}

const MINUTE_MS = 60 * 1000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;

function plural(n: number, unit: string): string {
  return `${n} ${unit}${n === 1 ? "" : "s"} ago`;
}

/**
 * Relative age of a discovery timestamp. A missing or invalid timestamp is never discovered; a
 * future timestamp is "just now" (ages are never negative); older than 24 h is stale.
 */
export function staleness(
  discovered_utc: string | null | undefined,
  now: Date,
): { text: string; stale: boolean } {
  if (!discovered_utc) return { text: "never discovered", stale: true };
  const then = Date.parse(discovered_utc);
  if (!Number.isFinite(then)) return { text: "never discovered", stale: true };

  const age = now.getTime() - then;
  if (!Number.isFinite(age) || age <= 0) return { text: "discovered just now", stale: false };
  if (age < MINUTE_MS) return { text: "discovered just now", stale: false };
  if (age < HOUR_MS) return { text: `discovered ${plural(Math.floor(age / MINUTE_MS), "minute")}`, stale: false };
  if (age < DAY_MS) return { text: `discovered ${plural(Math.floor(age / HOUR_MS), "hour")}`, stale: false };
  return {
    text: `discovered ${plural(Math.floor(age / DAY_MS), "day")}`,
    stale: age > DAY_MS,
  };
}

/** First eight characters of a host id (the whole id when shorter). */
export function shortHostId(id: string): string {
  return id.slice(0, 8);
}
