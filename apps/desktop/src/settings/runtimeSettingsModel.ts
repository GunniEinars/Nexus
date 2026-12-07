// R20A/D117: pure helpers for the Settings → Operations runtime settings panel.
//
// The registry comes from the API (`runtime_settings.REGISTRY`); nothing here hard-codes the setting list. The same
// bounds are validated again by the server on submission and at execution, so this client check only saves a round
// trip and gives the owner an immediate message; it is never the authority.
import type { RuntimeSettingEntry, RuntimeSettingValue } from "../api/types";

/** `runtime_settings.HOST_RE`: the host:port shape the server accepts in `host_map` values. */
export const HOST_RE = /^[A-Za-z0-9.-]{1,253}:\d{1,5}$/;
/** `runtime_settings._check`: a provider key in a `host_map` (`[a-z0-9_-]{1,32}`). */
export const PROVIDER_KEY_RE = /^[a-z0-9_-]{1,32}$/;
/** Decimal numbers only: `Number()` alone would accept `0x10`, `Infinity` and an empty string. */
const DECIMAL_RE = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

/** The in-progress editor state for one setting; the type tag decides which control renders. */
export type Draft =
  | { kind: "int" | "float"; text: string }
  | { kind: "bool"; value: boolean }
  | { kind: "int_list"; text: string }
  | { kind: "host_map"; rows: { provider: string; host: string }[] };

export interface ResolvedDraft {
  value?: RuntimeSettingValue;
  error?: string;
}

function displayNumber(value: number): string {
  return String(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The initial editor state for one entry, from its effective value (or its default when the value is null). */
export function draftFromEntry(entry: RuntimeSettingEntry): Draft {
  const value = entry.value ?? entry.default;
  switch (entry.type) {
    case "bool":
      return { kind: "bool", value: value === true };
    case "int":
      return { kind: "int", text: typeof value === "number" ? displayNumber(value) : "" };
    case "float":
      return { kind: "float", text: typeof value === "number" ? displayNumber(value) : "" };
    case "int_list":
      return { kind: "int_list", text: Array.isArray(value) ? value.join(", ") : "" };
    case "host_map":
      return {
        kind: "host_map",
        rows: isRecord(value)
          ? Object.entries(value).map(([provider, host]) => ({ provider, host: String(host) }))
          : [],
      };
  }
}

function numberError(entry: RuntimeSettingEntry, value: number): string | null {
  if (entry.min !== undefined && value < entry.min) {
    return `${entry.label}: must be at least ${entry.min}.`;
  }
  if (entry.max !== undefined && value > entry.max) {
    return `${entry.label}: must be at most ${entry.max}.`;
  }
  return null;
}

/** Validate a draft and convert it to the JSON value the command sends. `error` is display text for the owner. */
export function resolveDraft(entry: RuntimeSettingEntry, draft: Draft): ResolvedDraft {
  const active = draftFromEntry(entry);
  // A draft whose kind does not match the registry type is a stale editor state; rebuild it defensively.
  const d = active.kind === draft.kind ? draft : active;
  switch (entry.type) {
    case "bool":
      return { value: (d as { kind: "bool"; value: boolean }).value === true };
    case "int": {
      const text = (d as { kind: "int"; text: string }).text.trim();
      if (!/^[+-]?\d+$/.test(text)) {
        return { error: `${entry.label}: enter a whole number${boundsText(entry)}.` };
      }
      const value = Number(text);
      if (!Number.isSafeInteger(value)) {
        return { error: `${entry.label}: enter a whole number${boundsText(entry)}.` };
      }
      const why = numberError(entry, value);
      return why ? { error: why } : { value };
    }
    case "float": {
      const text = (d as { kind: "float"; text: string }).text.trim();
      if (!text || !DECIMAL_RE.test(text)) {
        return { error: `${entry.label}: enter a number${boundsText(entry)}.` };
      }
      const value = Number(text);
      if (!Number.isFinite(value)) {
        return { error: `${entry.label}: enter a number${boundsText(entry)}.` };
      }
      const why = numberError(entry, value);
      return why ? { error: why } : { value };
    }
    case "int_list": {
      const text = (d as { kind: "int_list"; text: string }).text.trim();
      const parts = text === "" ? [] : text.split(",").map((s) => s.trim()).filter((s) => s !== "");
      if (parts.length === 0) {
        return { error: `${entry.label}: enter ${listBoundsText(entry)} whole numbers, comma-separated.` };
      }
      if (entry.max_len !== undefined && parts.length > entry.max_len) {
        return { error: `${entry.label}: enter at most ${entry.max_len} numbers.` };
      }
      const values: number[] = [];
      for (const part of parts) {
        if (!/^[+-]?\d+$/.test(part)) {
          return { error: `${entry.label}: every value must be a whole number.` };
        }
        const value = Number(part);
        if (!Number.isSafeInteger(value)) {
          return { error: `${entry.label}: every value must be a whole number.` };
        }
        const why = numberError(entry, value);
        if (why) return { error: why };
        values.push(value);
      }
      return { value: values };
    }
    case "host_map": {
      const rows = (d as { kind: "host_map"; rows: { provider: string; host: string }[] }).rows;
      const map: Record<string, string> = {};
      let filled = 0;
      for (const row of rows) {
        const provider = row.provider.trim();
        const host = row.host.trim();
        if (provider === "" && host === "") continue; // a blank "add" row is ignored
        filled += 1;
        if (!PROVIDER_KEY_RE.test(provider)) {
          return { error: `${entry.label}: provider keys use letters, digits, "_" or "-" (1..32).` };
        }
        if (!HOST_RE.test(host)) {
          return { error: `${entry.label}: "${host}" is not a host:port (for example api.example.com:443).` };
        }
        if (Object.prototype.hasOwnProperty.call(map, provider)) {
          return { error: `${entry.label}: provider "${provider}" is listed twice.` };
        }
        map[provider] = host;
      }
      if (filled === 0) {
        return { error: `${entry.label}: add at least one provider.` };
      }
      if (entry.max_len !== undefined && filled > entry.max_len) {
        return { error: `${entry.label}: add at most ${entry.max_len} providers.` };
      }
      return { value: map };
    }
    default:
      return { error: `${entry.label}: unsupported setting type ${String(entry.type)}.` };
  }
}

function boundsText(entry: RuntimeSettingEntry): string {
  if (entry.min !== undefined && entry.max !== undefined) return ` from ${entry.min} to ${entry.max}`;
  if (entry.min !== undefined) return ` of at least ${entry.min}`;
  if (entry.max !== undefined) return ` of at most ${entry.max}`;
  return "";
}

function listBoundsText(entry: RuntimeSettingEntry): string {
  const count = entry.max_len !== undefined ? `1..${entry.max_len}` : "one or more";
  return `${count} whole numbers${boundsText(entry)}`;
}

/** Order-insensitive structural equality for the JSON values the registry uses. */
export function sameValue(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    return a.every((item, i) => sameValue(item, b[i]));
  }
  if (isRecord(a) && isRecord(b)) {
    const ak = Object.keys(a).sort();
    const bk = Object.keys(b).sort();
    if (ak.length !== bk.length || ak.some((k, i) => k !== bk[i])) return false;
    return ak.every((k) => sameValue(a[k], b[k]));
  }
  return false;
}

/** Display text for an effective/default value: booleans become On/Off, lists and maps are joined. */
export function formatValue(value: RuntimeSettingValue | unknown): string {
  if (value === null || value === undefined) return "unknown";
  if (typeof value === "boolean") return value ? "On" : "Off";
  if (typeof value === "number") return String(value);
  if (Array.isArray(value)) return value.length ? value.map((v) => String(v)).join(", ") : "none";
  if (isRecord(value)) {
    const entries = Object.entries(value);
    return entries.length ? entries.map(([k, v]) => `${k}: ${String(v)}`).join(", ") : "none";
  }
  return String(value);
}
