// The only way the UI reaches DCC. The bearer token never enters the webview: the Tauri side performs the
// HTTP calls (DECISIONS D23). Views depend on the `Bridge` interface so they can be tested with `FakeBridge`.
import type { CommandKind, CommandReceipt, CommandRecord, ConversationPage, DccEvent, EventContent, EventPage, ExecutionInfo,
  GoalsInfo, HostInfo, ProjectSummary, Snapshot, TaskDiff, TaskFile, TaskRef, TaskTree, VisualCapture,
  VisualImage } from "./types";

export type Unsubscribe = () => void;
export type ProjectAction = "validate" | "init" | "archive" | "restore" | "list";
/** Launcher actions (Tauri dcc_control). host_discover re-runs read-only discovery of this computer (D59). */
export type ControlAction = "supervisor_start" | "supervisor_stop" | "api_start" | "api_restart" | "host_discover";

export interface StreamStatus {
  state: "connecting" | "live" | "reconnecting" | "closed";
  lastSeq: number;
  detail?: string;
}

export interface Bridge {
  projects(): Promise<ProjectSummary[]>;
  snapshot(projectId: string): Promise<Snapshot>;
  events(projectId: string, after: number, limit?: number, taskId?: string, runId?: string): Promise<EventPage>;
  content(projectId: string, seq: number): Promise<EventContent | null>;
  /** Submit an owner command. Resolves with the inbox receipt ("accepted"), NOT with its execution. */
  command(projectId: string, kind: CommandKind, args: Record<string, unknown>, commandId?: string): Promise<CommandReceipt>;
  commandStatus(projectId: string, commandId: string): Promise<CommandRecord | null>;
  commands(projectId: string, limit?: number): Promise<CommandRecord[]>;
  conversation(projectId: string, after: number): Promise<ConversationPage>;
  /** Supervisor/API lifecycle through the DCC launcher (promoted runtime); resolves with the launcher's output. */
  control(action: ControlAction, projectId?: string): Promise<string>;
  /** This computer's identity and last discovered profile (harnesses, local runtimes, hardware). Read-only. */
  host(): Promise<HostInfo>;
  /** Execution options per role (manifests), overrides and last applied configuration (D50). Read-only. */
  execution(projectId: string): Promise<ExecutionInfo>;
  /** Unified diff of a task branch against its base (D41). A missing task resolves to null. Read-only, untrusted. */
  taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null>;
  /** Project onboarding through the DCC launcher (D42): validate writes nothing; init/archive/restore are registry
   *  operations that never move or delete repository files. Resolves with the launcher's stdout (JSON for validate/list). */
  project(action: ProjectAction, args: Record<string, string>): Promise<string>;
  /** Directory listing of a task's branch (or its base) at `path` (D70). Missing task/ref/path resolves to null. */
  taskTree(projectId: string, taskId: string, path?: string, ref?: TaskRef): Promise<TaskTree | null>;
  /** One file of a task's branch (or base), bounded; text is untrusted (D70). Missing resolves to null. */
  taskFile(projectId: string, taskId: string, path: string, ref?: TaskRef): Promise<TaskFile | null>;
  /** Goals with criteria and supervisor-measured evidence (D53). Read-only; completion is never a command. */
  goals(projectId: string): Promise<GoalsInfo>;
  /** Visual captures and their feedback, newest first (D58). Read-only; window titles are untrusted. */
  visualCaptures(projectId: string): Promise<VisualCapture[]>;
  /** One stored PNG of a capture: the original (file omitted) or an annotated variant listed in its feedback.
   *  Unknown capture or file resolves to null. */
  visualImage(projectId: string, captureId: string, file?: string): Promise<VisualImage | null>;
  /** Live events with seq > after, in order, without duplicates; resumes from the last delivered seq. */
  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void,
            onStatus: (s: StreamStatus) => void): Unsubscribe;
}

const ID_RE = /^[a-z0-9][a-z0-9-]{1,39}$/;
const TASK_ID_RE = /^[A-Za-z0-9_.-]{1,64}$/;
export const CAPTURE_ID_RE = /^V-\d{8}T\d{6}-[0-9a-f]{4}$/;
const CAPTURE_FILE_RE = /^V-\d{8}T\d{6}-[0-9a-f]{4}(\.fb\d{1,4})?\.png$/;

export function assertProjectId(id: string): string {
  if (!ID_RE.test(id)) throw new Error(`invalid project id: ${id}`);
  return id;
}

/** Tauri implementation: `api_get` (GET /v1/... only) and the `api_subscribe` stream bridge. */
export const CONVERSATION_PAGE = 1000;
const CONVERSATION_MAX_PAGES = 50;

/** Follow conversation pages to the newest item; delivery states come from the last page (they are not paged). */
export async function collectConversation(page: (after: number) => Promise<ConversationPage>, after: number,
                                          pageSize = CONVERSATION_PAGE): Promise<ConversationPage> {
  let cursor = after;
  const items: ConversationPage["items"] = [];
  let last: ConversationPage = { items: [], next_after: after, messages: [] };
  for (let i = 0; i < CONVERSATION_MAX_PAGES; i++) {
    last = await page(cursor);
    items.push(...last.items);
    if (last.items.length < pageSize || last.next_after <= cursor) break;
    cursor = last.next_after;
  }
  return { items, next_after: items.length ? items[items.length - 1].seq : after, messages: last.messages };
}

export class TauriBridge implements Bridge {
  private async get<T>(path: string): Promise<T> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("api_get", { path });
    return JSON.parse(text) as T;
  }

  async projects(): Promise<ProjectSummary[]> {
    return (await this.get<{ projects: ProjectSummary[] }>("/v1/projects")).projects;
  }

  snapshot(projectId: string): Promise<Snapshot> {
    return this.get<Snapshot>(`/v1/projects/${assertProjectId(projectId)}/snapshot`);
  }

  events(projectId: string, after: number, limit = 500, taskId?: string, runId?: string): Promise<EventPage> {
    const q = new URLSearchParams({ after: String(after), limit: String(limit) });
    if (taskId) q.set("task", taskId);
    if (runId) q.set("run", runId);
    return this.get<EventPage>(`/v1/projects/${assertProjectId(projectId)}/events?${q}`);
  }

  async command(projectId: string, kind: CommandKind, args: Record<string, unknown>,
                commandId: string = newCommandId()): Promise<CommandReceipt> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("api_post_command", {
      projectId: assertProjectId(projectId), body: JSON.stringify({ command_id: commandId, kind, args }),
    });
    return JSON.parse(text) as CommandReceipt;
  }

  async commandStatus(projectId: string, commandId: string): Promise<CommandRecord | null> {
    try {
      return await this.get<CommandRecord>(`/v1/projects/${assertProjectId(projectId)}/commands/${encodeURIComponent(commandId)}`);
    } catch {
      return null;
    }
  }

  async commands(projectId: string, limit = 50): Promise<CommandRecord[]> {
    return (await this.get<{ commands: CommandRecord[] }>(`/v1/projects/${assertProjectId(projectId)}/commands?limit=${limit}`)).commands;
  }

  host(): Promise<HostInfo> {
    return this.get<HostInfo>("/v1/host");
  }

  async control(action: ControlAction, projectId?: string): Promise<string> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<string>("dcc_control", { action, projectId: projectId ?? null });
  }

  execution(projectId: string): Promise<ExecutionInfo> {
    return this.get<ExecutionInfo>(`/v1/projects/${assertProjectId(projectId)}/execution`);
  }

  async taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const pid = assertProjectId(projectId);
    try {
      return await this.get<TaskDiff>(`/v1/projects/${pid}/tasks/${encodeURIComponent(taskId)}/diff`);
    } catch (err) {
      // `api_get` rejects with the plain string `HTTP <code>: <body>`; only a missing task is "no diff".
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 404:")) return null;
      throw err;
    }
  }

  async project(action: ProjectAction, args: Record<string, string>): Promise<string> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<string>("dcc_project", { action, args });
  }

  goals(projectId: string): Promise<GoalsInfo> {
    return this.get<GoalsInfo>(`/v1/projects/${assertProjectId(projectId)}/goals`);
  }

  private async getOrNull<T>(path: string): Promise<T | null> {
    try {
      return await this.get<T>(path);
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 404:")) return null;
      throw err;
    }
  }

  taskTree(projectId: string, taskId: string, path = "", ref: TaskRef = "branch"): Promise<TaskTree | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const q = new URLSearchParams({ path, ref });
    return this.getOrNull<TaskTree>(`/v1/projects/${assertProjectId(projectId)}/tasks/${encodeURIComponent(taskId)}/tree?${q}`);
  }

  taskFile(projectId: string, taskId: string, path: string, ref: TaskRef = "branch"): Promise<TaskFile | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const q = new URLSearchParams({ path, ref });
    return this.getOrNull<TaskFile>(`/v1/projects/${assertProjectId(projectId)}/tasks/${encodeURIComponent(taskId)}/file?${q}`);
  }

  async visualCaptures(projectId: string): Promise<VisualCapture[]> {
    return (await this.get<{ captures: VisualCapture[] }>(`/v1/projects/${assertProjectId(projectId)}/visual`)).captures;
  }

  async visualImage(projectId: string, captureId: string, file?: string): Promise<VisualImage | null> {
    if (!CAPTURE_ID_RE.test(captureId) || (file !== undefined && !CAPTURE_FILE_RE.test(file))) {
      throw new Error(`invalid capture reference: ${captureId} ${file ?? ""}`);
    }
    const q = file ? `?file=${encodeURIComponent(file)}` : "";
    try {
      return await this.get<VisualImage>(`/v1/projects/${assertProjectId(projectId)}/visual/${captureId}/image${q}`);
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 404:")) return null;
      throw err;
    }
  }

  /** All conversation items after `after`, newest included: the API pages by 1000, so follow `next_after` until a
   *  short page (bounded). Found in Mission 04 W2 review: a long history hid every message after the first page. */
  async conversation(projectId: string, after: number): Promise<ConversationPage> {
    return collectConversation((a) => this.get<ConversationPage>(
      `/v1/projects/${assertProjectId(projectId)}/conversation?after=${a}&limit=${CONVERSATION_PAGE}`), after);
  }

  async content(projectId: string, seq: number): Promise<EventContent | null> {
    try {
      return await this.get<EventContent>(`/v1/projects/${assertProjectId(projectId)}/events/${seq}/content`);
    } catch {
      return null;
    }
  }

  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void,
            onStatus: (s: StreamStatus) => void): Unsubscribe {
    let closed = false;
    let lastSeq = after;
    let unlisten: (() => void) | null = null;
    const streamId = `${assertProjectId(projectId)}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    (async () => {
      const { invoke } = await import("@tauri-apps/api/core");
      const { listen } = await import("@tauri-apps/api/event");
      unlisten = await listen<{ stream: string; kind: string; data?: string; detail?: string }>(
        "dcc-stream", (msg) => {
          const m = msg.payload;
          if (closed || m.stream !== streamId) return;
          if (m.kind === "event" && m.data) {
            const e = JSON.parse(m.data) as DccEvent;
            if (e.seq <= lastSeq) return; // replay after reconnect: drop duplicates
            lastSeq = e.seq;
            onEvent(e);
          } else if (m.kind === "status") {
            onStatus({ state: (m.detail as StreamStatus["state"]) ?? "live", lastSeq });
          }
        });
      onStatus({ state: "connecting", lastSeq });
      await invoke("api_subscribe", { stream: streamId, projectId, after });
    })().catch((err) => onStatus({ state: "closed", lastSeq, detail: String(err) }));
    return () => {
      closed = true;
      unlisten?.();
      import("@tauri-apps/api/core").then(({ invoke }) => invoke("api_unsubscribe", { stream: streamId }))
        .catch(() => undefined);
    };
  }
}

/** Client-generated command id (idempotency key): a retry of the same submission reuses it. */
export function newCommandId(): string {
  const r = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  return `ui-${r}`;
}

/** In-memory bridge for tests and the explicitly labelled demo mode (never used for real state). */
export class FakeBridge implements Bridge {
  constructor(public data: { projects: ProjectSummary[]; snapshots: Record<string, Snapshot>;
                             events: Record<string, DccEvent[]>; content?: Record<string, EventContent>;
                             commands?: CommandRecord[]; conversation?: Record<string, ConversationPage>;
                             execution?: Record<string, ExecutionInfo>; diffs?: Record<string, TaskDiff>;
                             visual?: Record<string, VisualCapture[]>; images?: Record<string, VisualImage>;
                             goals?: Record<string, GoalsInfo>; host?: HostInfo;
                             trees?: Record<string, TaskTree>; files?: Record<string, TaskFile> }) {}

  submitted: { projectId: string; kind: CommandKind; args: Record<string, unknown>; commandId: string }[] = [];

  async command(projectId: string, kind: CommandKind, args: Record<string, unknown>, commandId = newCommandId()) {
    this.submitted.push({ projectId, kind, args, commandId });
    return { command_id: commandId, state: "accepted" as const, duplicate: false, supervisor_running: true,
             note: "accepted into the inbox; the supervisor executes it" };
  }
  controls: { action: string; projectId?: string }[] = [];
  /** Test helper: make a control action reject, to simulate a launcher failure. */
  controlErrors: Partial<Record<ControlAction, string>> = {};
  async host(): Promise<HostInfo> {
    return this.data.host ?? { identity: null, profile: null, stale_hint: "not discovered yet" };
  }
  async control(action: ControlAction, projectId?: string) {
    this.controls.push({ action, projectId });
    const error = this.controlErrors[action];
    if (error) throw new Error(error);
    return `${action} ok`;
  }
  async execution(projectId: string): Promise<ExecutionInfo> {
    const e = this.data.execution?.[projectId];
    if (!e) throw new Error("no execution info");
    return e;
  }
  async taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null> {
    return this.data.diffs?.[`${projectId}:${taskId}`] ?? null;
  }
  async goals(projectId: string): Promise<GoalsInfo> {
    return this.data.goals?.[projectId] ?? { goals: [], schema: "v4" };
  }
  /** Keys: "<project>:<task>:<ref>:<path>" (path "" for the root). */
  async taskTree(projectId: string, taskId: string, path = "", ref: TaskRef = "branch"): Promise<TaskTree | null> {
    return this.data.trees?.[`${projectId}:${taskId}:${ref}:${path}`] ?? null;
  }
  async taskFile(projectId: string, taskId: string, path: string, ref: TaskRef = "branch"): Promise<TaskFile | null> {
    return this.data.files?.[`${projectId}:${taskId}:${ref}:${path}`] ?? null;
  }
  async visualCaptures(projectId: string): Promise<VisualCapture[]> {
    return this.data.visual?.[projectId] ?? [];
  }
  /** Images are keyed "<project>:<file>" where file is "<capture>.png" or an annotated "<capture>.fbN.png". */
  async visualImage(projectId: string, captureId: string, file?: string): Promise<VisualImage | null> {
    return this.data.images?.[`${projectId}:${file ?? `${captureId}.png`}`] ?? null;
  }
  projectCalls: { action: ProjectAction; args: Record<string, string> }[] = [];
  projectResults: Partial<Record<ProjectAction, string>> = {};
  async project(action: ProjectAction, args: Record<string, string>) {
    this.projectCalls.push({ action, args });
    return this.projectResults[action] ?? "{}";
  }
  async commandStatus(_p: string, cid: string) { return (this.data.commands ?? []).find((c) => c.command_id === cid) ?? null; }
  async commands() { return this.data.commands ?? []; }
  async conversation(projectId: string, after: number) {
    const c = this.data.conversation?.[projectId] ?? { items: [], next_after: 0, messages: [] };
    const items = c.items.filter((i) => i.seq > after);
    return { items, next_after: items.length ? items[items.length - 1].seq : after, messages: c.messages };
  }

  private listeners: { projectId: string; after: number; onEvent: (e: DccEvent) => void }[] = [];

  async projects() { return this.data.projects; }
  async snapshot(projectId: string) {
    const s = this.data.snapshots[projectId];
    if (!s) throw new Error("unknown project");
    return s;
  }
  async events(projectId: string, after: number, limit = 500, taskId?: string, runId?: string) {
    const evs = (this.data.events[projectId] ?? [])
      .filter((e) => e.seq > after && (!taskId || e.task_id === taskId) && (!runId || e.run_id === runId)).slice(0, limit);
    return { events: evs, next_after: evs.length ? evs[evs.length - 1].seq : after };
  }
  async content(projectId: string, seq: number) {
    return this.data.content?.[`${projectId}:${seq}`] ?? null;
  }
  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void, onStatus: (s: StreamStatus) => void) {
    const l = { projectId, after, onEvent };
    this.listeners.push(l);
    onStatus({ state: "live", lastSeq: after });
    return () => { this.listeners = this.listeners.filter((x) => x !== l); };
  }
  /** Test helper: deliver a new event to subscribers. */
  push(e: DccEvent) {
    (this.data.events[e.project_id] ??= []).push(e);
    for (const l of this.listeners) if (l.projectId === e.project_id && e.seq > l.after) l.onEvent(e);
  }
}
