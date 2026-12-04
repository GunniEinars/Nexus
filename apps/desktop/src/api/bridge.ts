// The only way the UI reaches DCC. The bearer token never enters the webview: the Tauri side performs the
// HTTP calls (DECISIONS D23). Views depend on the `Bridge` interface so they can be tested with `FakeBridge`.
import type { DccEvent, EventContent, EventPage, ProjectSummary, Snapshot } from "./types";

export type Unsubscribe = () => void;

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
  /** Live events with seq > after, in order, without duplicates; resumes from the last delivered seq. */
  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void,
            onStatus: (s: StreamStatus) => void): Unsubscribe;
}

const ID_RE = /^[a-z0-9][a-z0-9-]{1,39}$/;

export function assertProjectId(id: string): string {
  if (!ID_RE.test(id)) throw new Error(`invalid project id: ${id}`);
  return id;
}

/** Tauri implementation: `api_get` (GET /v1/... only) and the `api_subscribe` stream bridge. */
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

/** In-memory bridge for tests and the explicitly labelled demo mode (never used for real state). */
export class FakeBridge implements Bridge {
  constructor(public data: { projects: ProjectSummary[]; snapshots: Record<string, Snapshot>;
                             events: Record<string, DccEvent[]>; content?: Record<string, EventContent> }) {}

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
