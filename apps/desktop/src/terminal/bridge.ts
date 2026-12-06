// Integrated terminal IPC surface (R4A, D90; contract in docs/research/terminal.md §7).
//
// The PTY lives in the Tauri Rust process. The webview can only call these five session commands and listen to the
// one `nexus-terminal` event; it can never supply a program, arguments, environment or working directory (only ids).
// No terminal byte is persisted: the bridge returns text and the view writes it into xterm only.
import type { Unsubscribe } from "../api/bridge";

export type TerminalProfile = "owner" | "task-low";
export type TerminalIntegrity = "medium" | "low";
export type TerminalState = "running" | "closing" | "ended";

/** A write is at most 64 KiB of UTF-8 per IPC call; the bridge splits larger input. */
export const MAX_WRITE_BYTES = 64 * 1024;
export const MIN_COLS = 20;
export const MAX_COLS = 400;
export const MIN_ROWS = 5;
export const MAX_ROWS = 200;
/** D90 bounds the number of concurrent terminal sessions; the backend enforces the same cap. */
export const MAX_SESSIONS = 4;

export interface TerminalOpenArgs {
  projectId: string;
  taskId: string | null;
  profile: TerminalProfile;
  cols: number;
  rows: number;
}

/** `terminal_open` result. Fields are snake_case because they are produced by the Rust command. */
export interface TerminalOpened {
  session_id: string;
  profile: TerminalProfile;
  integrity: TerminalIntegrity;
  cwd: string;
  shell: string;
  project_id: string;
  task_id: string | null;
}

/** One entry of `terminal_list` (surviving sessions after a webview reload; D90 shows them, never hides them). */
export interface TerminalSessionInfo {
  session_id: string;
  project_id: string;
  task_id: string | null;
  profile: TerminalProfile;
  integrity: TerminalIntegrity;
  started_utc: string | null;
  state: TerminalState;
  exit_code: number | null;
}

/** The one event channel. `detail` is a short untrusted code, never terminal content. */
export interface TerminalEventPayload {
  session_id: string;
  kind: "data" | "exit" | "error" | "closed";
  data?: string;
  exit_code?: number;
  detail?: string;
}

export type TerminalEventHandler = (event: TerminalEventPayload) => void;
export type TerminalUnsubscribe = Unsubscribe;

/** The view depends on this interface so tests can inject `FakeTerminalBridge`. */
export interface TerminalBridge {
  open(args: TerminalOpenArgs): Promise<TerminalOpened>;
  /** Send owner input. Implementations split `data` into <= 64 KiB UTF-8 chunks. */
  write(sessionId: string, data: string): Promise<void>;
  /** Resize the PTY. Implementations clamp cols 20–400 and rows 5–200. */
  resize(sessionId: string, cols: number, rows: number): Promise<void>;
  /** Idempotent close; the session stays listed until it reports ended. */
  close(sessionId: string): Promise<void>;
  /** Close every session of one project with one profile and resolve with how many were closed (D90 emergency
   *  stop closes `task-low` only; `owner` sessions are never closed by a project stop). */
  closeProject(projectId: string, profile: TerminalProfile): Promise<number>;
  /** Close every session (desktop exit / explicit owner action). */
  closeAll(): Promise<void>;
  /** Surviving sessions, state as reported. No reattachment is implied. */
  list(): Promise<TerminalSessionInfo[]>;
  /** Subscribe to `nexus-terminal`; resolves with an unsubscribe function. */
  subscribe(handler: TerminalEventHandler): Promise<TerminalUnsubscribe>;
}

export function clampCols(cols: number): number {
  if (!Number.isFinite(cols)) return MIN_COLS;
  return Math.min(MAX_COLS, Math.max(MIN_COLS, Math.trunc(cols)));
}

export function clampRows(rows: number): number {
  if (!Number.isFinite(rows)) return MIN_ROWS;
  return Math.min(MAX_ROWS, Math.max(MIN_ROWS, Math.trunc(rows)));
}

/**
 * Split owner input on UTF-8 byte boundaries so no IPC call exceeds `maxBytes` and no code point is cut in half.
 * Iterating the string yields code points, and a single code point is at most 4 bytes, so every emitted chunk fits.
 */
export function chunkUtf8(data: string, maxBytes = MAX_WRITE_BYTES): string[] {
  if (data === "") return [];
  const encoder = new TextEncoder();
  const chunks: string[] = [];
  let current = "";
  let bytes = 0;
  for (const char of data) {
    const size = encoder.encode(char).length;
    if (bytes + size > maxBytes && current !== "") {
      chunks.push(current);
      current = "";
      bytes = 0;
    }
    current += char;
    bytes += size;
  }
  if (current !== "") chunks.push(current);
  return chunks;
}

/** Tauri implementation: dynamic imports keep the webview free of Tauri code until a terminal is actually used. */
export class TauriTerminalBridge implements TerminalBridge {
  async open(args: TerminalOpenArgs): Promise<TerminalOpened> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<TerminalOpened>("terminal_open", {
      projectId: args.projectId,
      taskId: args.taskId,
      profile: args.profile,
      cols: args.cols,
      rows: args.rows,
    });
  }

  async write(sessionId: string, data: string): Promise<void> {
    const { invoke } = await import("@tauri-apps/api/core");
    for (const chunk of chunkUtf8(data)) {
      await invoke("terminal_write", { sessionId, data: chunk });
    }
  }

  async resize(sessionId: string, cols: number, rows: number): Promise<void> {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("terminal_resize", { sessionId, cols: clampCols(cols), rows: clampRows(rows) });
  }

  async close(sessionId: string): Promise<void> {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("terminal_close", { sessionId });
  }

  async closeProject(projectId: string, profile: TerminalProfile): Promise<number> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<number>("terminal_close_project", { projectId, profile });
  }

  async closeAll(): Promise<void> {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("terminal_close_all");
  }

  async list(): Promise<TerminalSessionInfo[]> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<TerminalSessionInfo[]>("terminal_list");
  }

  async subscribe(handler: TerminalEventHandler): Promise<TerminalUnsubscribe> {
    const { listen } = await import("@tauri-apps/api/event");
    return listen<TerminalEventPayload>("nexus-terminal", (event) => handler(event.payload));
  }
}

/**
 * In-memory bridge for tests (and only tests): it records every call and can emit `nexus-terminal` events.
 * It uses the same `chunkUtf8` splitting as the Tauri bridge so write-size tests exercise the contract.
 */
export class FakeTerminalBridge implements TerminalBridge {
  opens: TerminalOpenArgs[] = [];
  writes: { sessionId: string; data: string; bytes: number }[] = [];
  resizes: { sessionId: string; cols: number; rows: number }[] = [];
  closes: string[] = [];
  closeProjectCalls: { projectId: string; profile: TerminalProfile }[] = [];
  closeAllCalls = 0;
  listCalls = 0;
  sessions: TerminalSessionInfo[];
  private handlers = new Set<TerminalEventHandler>();
  private sequence = 0;

  constructor(seed: { sessions?: TerminalSessionInfo[] } = {}) {
    this.sessions = (seed.sessions ?? []).map((s) => ({ ...s }));
  }

  async open(args: TerminalOpenArgs): Promise<TerminalOpened> {
    this.opens.push({ ...args });
    this.sequence += 1;
    const session_id = `fake-${this.sequence}`;
    const opened: TerminalOpened = {
      session_id,
      profile: args.profile,
      integrity: args.profile === "owner" ? "medium" : "low",
      cwd: args.profile === "owner" ? `C:\\work\\${args.projectId}` : `C:\\work\\${args.projectId}\\task-${args.taskId ?? "main"}`,
      shell: "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
      project_id: args.projectId,
      task_id: args.taskId,
    };
    this.sessions.push({
      session_id,
      project_id: opened.project_id,
      task_id: opened.task_id,
      profile: opened.profile,
      integrity: opened.integrity,
      started_utc: new Date().toISOString(),
      state: "running",
      exit_code: null,
    });
    return opened;
  }

  async write(sessionId: string, data: string): Promise<void> {
    for (const chunk of chunkUtf8(data)) {
      this.writes.push({ sessionId, data: chunk, bytes: new TextEncoder().encode(chunk).length });
    }
  }

  async resize(sessionId: string, cols: number, rows: number): Promise<void> {
    this.resizes.push({ sessionId, cols, rows });
  }

  async close(sessionId: string): Promise<void> {
    this.closes.push(sessionId);
    this.sessions = this.sessions.map((s) => (s.session_id === sessionId ? { ...s, state: "ended" } : s));
  }

  async closeProject(projectId: string, profile: TerminalProfile): Promise<number> {
    this.closeProjectCalls.push({ projectId, profile });
    const closed = this.sessions.filter((s) => s.project_id === projectId && s.profile === profile);
    const ids = new Set(closed.map((s) => s.session_id));
    this.sessions = this.sessions.map((s) => (ids.has(s.session_id) ? { ...s, state: "ended" } : s));
    // The Rust side emits exit/closed for every session it ends; the view learns the state from these events.
    for (const session of closed) this.emit({ session_id: session.session_id, kind: "closed" });
    return closed.length;
  }

  async closeAll(): Promise<void> {
    this.closeAllCalls += 1;
    this.sessions = this.sessions.map((s) => ({ ...s, state: "ended" }));
  }

  async list(): Promise<TerminalSessionInfo[]> {
    this.listCalls += 1;
    return this.sessions.map((s) => ({ ...s }));
  }

  async subscribe(handler: TerminalEventHandler): Promise<TerminalUnsubscribe> {
    this.handlers.add(handler);
    return () => { this.handlers.delete(handler); };
  }

  /** Test helper: how many listeners are currently attached. */
  get subscriberCount(): number {
    return this.handlers.size;
  }

  /** Test helper: deliver one `nexus-terminal` event to every subscriber. */
  emit(event: TerminalEventPayload): void {
    for (const handler of this.handlers) handler(event);
  }
}
