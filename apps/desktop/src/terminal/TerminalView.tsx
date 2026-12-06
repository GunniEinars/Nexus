// Integrated terminal front end (R4A, D90). Owner-only view: open a Medium owner shell or a Low clone of one task,
// render bytes only in xterm, copy/paste only by explicit owner action, and never persist anything.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import type { IDisposable } from "@xterm/xterm";
import type { Snapshot } from "../api/types";
import {
  clampCols, clampRows, MAX_SESSIONS, type TerminalBridge, type TerminalEventPayload, type TerminalProfile,
} from "./bridge";
import {
  bannerFor, endedLabel, hasNewline, pasteLineCount, sessionFromInfo, sessionFromOpen, sessionLabel, type TerminalSession,
} from "./model";
import { createTerminal, type TerminalHandle } from "./xterm";
import "./terminal.css";

const DEFAULT_COLS = 80;
const DEFAULT_ROWS = 24;
const RESIZE_DEBOUNCE_MS = 100;
const PENDING_BUFFER_LIMIT = 256 * 1024;

type Pending =
  | { type: "close"; sessionId: string; label: string }
  | { type: "close-all" }
  | { type: "paste"; sessionId: string; text: string; lines: number };

export interface TerminalViewProps {
  /** App injects `TauriTerminalBridge`; tests inject `FakeTerminalBridge`. */
  bridge: TerminalBridge;
  projectId: string | null;
  snapshot: Snapshot | null;
  /** Sends the owner to the Runs & review section (captured agent output lives there, not here). */
  onOpenRuns?: () => void;
}

async function readClipboardText(): Promise<string | null> {
  try {
    return await navigator.clipboard.readText();
  } catch {
    return null;
  }
}

export function TerminalView({ bridge, projectId, snapshot, onOpenRuns }: TerminalViewProps) {
  const [sessions, setSessions] = useState<TerminalSession[]>([]);
  const [profile, setProfile] = useState<TerminalProfile>("owner");
  const [taskId, setTaskId] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [listLoaded, setListLoaded] = useState(false);

  const terminals = useRef(new Map<string, TerminalHandle>());
  const pendingData = useRef(new Map<string, string[]>());
  const knownIds = useRef(new Set<string>());

  const registerTerminal = useCallback((id: string, handle: TerminalHandle | null) => {
    if (!handle) {
      terminals.current.delete(id);
      return;
    }
    terminals.current.set(id, handle);
    const queued = pendingData.current.get(id);
    if (queued) {
      pendingData.current.delete(id);
      for (const chunk of queued) handle.term.write(chunk);
    }
  }, []);

  const onEvent = useCallback((event: TerminalEventPayload) => {
    // Events for an unknown session id are ignored: never buffer or render another session's stream.
    if (!knownIds.current.has(event.session_id)) return;
    if (event.kind === "data") {
      const data = event.data ?? "";
      const handle = terminals.current.get(event.session_id);
      if (handle) {
        handle.term.write(data);
        return;
      }
      const queue = pendingData.current.get(event.session_id) ?? [];
      const buffered = queue.reduce((total, chunk) => total + chunk.length, 0);
      if (buffered < PENDING_BUFFER_LIMIT) queue.push(data);
      pendingData.current.set(event.session_id, queue);
      return;
    }
    setSessions((prev) => prev.map((session) => {
      if (session.session_id !== event.session_id) return session;
      return {
        ...session,
        state: "ended",
        exit_code: event.kind === "exit" ? event.exit_code ?? null : session.exit_code,
        detail: event.kind === "error" ? (event.detail ?? "terminal error") : session.detail,
      };
    }));
  }, []);

  // On mount, list surviving sessions and show them as reported (D90: no hidden reattachment).
  useEffect(() => {
    let alive = true;
    setListLoaded(false);
    bridge.list().then((infos) => {
      if (!alive) return;
      const restored = infos.map(sessionFromInfo);
      for (const session of restored) knownIds.current.add(session.session_id);
      setSessions((prev) => {
        const known = new Set(restored.map((session) => session.session_id));
        return [...restored, ...prev.filter((session) => !known.has(session.session_id))];
      });
      setActiveId((current) => current ?? restored[0]?.session_id ?? null);
      setListLoaded(true);
    }).catch((err) => {
      if (!alive) return;
      setLiveError(`Could not list terminal sessions: ${String(err)}`);
      setListLoaded(true);
    });
    return () => { alive = false; };
  }, [bridge]);

  // The event stream is attached once and every event is routed by session id.
  useEffect(() => {
    let alive = true;
    let unsubscribe: (() => void) | null = null;
    bridge.subscribe(onEvent).then((u) => {
      if (alive) unsubscribe = u;
      else u();
    }).catch((err) => {
      if (alive) setLiveError(`Terminal event stream unavailable: ${String(err)}`);
    });
    return () => { alive = false; unsubscribe?.(); };
  }, [bridge, onEvent]);

  useEffect(() => {
    if (sessions.length === 0) {
      if (activeId !== null) setActiveId(null);
      return;
    }
    if (!activeId || !sessions.some((session) => session.session_id === activeId)) {
      setActiveId(sessions[0].session_id);
    }
  }, [sessions, activeId]);

  const tasks = snapshot?.tasks ?? [];
  const atCap = sessions.length >= MAX_SESSIONS;
  const selectedTask = profile === "task-low" ? tasks.find((task) => task.id === taskId) ?? null : null;
  const blockedReason = !projectId
    ? "Select a project first."
    : atCap
      ? `Maximum ${MAX_SESSIONS} terminal sessions. Close one first.`
      : profile === "task-low" && !selectedTask
        ? "Choose a task for the task sandbox."
        : null;

  async function openSession() {
    if (!projectId || blockedReason) {
      if (blockedReason) setFormError(blockedReason);
      return;
    }
    setFormError(null);
    try {
      const opened = await bridge.open({
        projectId,
        taskId: profile === "task-low" ? selectedTask?.id ?? null : null,
        profile,
        cols: DEFAULT_COLS,
        rows: DEFAULT_ROWS,
      });
      const session = sessionFromOpen(opened);
      knownIds.current.add(session.session_id);
      setSessions((prev) => [...prev, session]);
      setActiveId(session.session_id);
    } catch (err) {
      setFormError(String(err));
    }
  }

  const dismiss = useCallback((id: string) => {
    knownIds.current.delete(id);
    pendingData.current.delete(id);
    terminals.current.delete(id);
    setSessions((prev) => prev.filter((session) => session.session_id !== id));
    setActiveId((current) => (current === id ? null : current));
  }, []);

  async function writeSession(id: string, text: string) {
    try {
      await bridge.write(id, text);
    } catch (err) {
      setLiveError(`Could not write to the terminal: ${String(err)}`);
    }
  }

  async function requestPaste(session: TerminalSession) {
    const text = await readClipboardText();
    if (text === null) {
      setLiveError("The clipboard is not available.");
      return;
    }
    if (text === "") return;
    if (hasNewline(text)) {
      setPending({ type: "paste", sessionId: session.session_id, text, lines: pasteLineCount(text) });
      return;
    }
    await writeSession(session.session_id, text);
  }

  async function copySelection(session: TerminalSession) {
    const selection = terminals.current.get(session.session_id)?.term.getSelection() ?? "";
    if (!selection) return;
    try {
      await navigator.clipboard.writeText(selection);
    } catch {
      setLiveError("The clipboard is not available.");
    }
  }

  function requestClose(session: TerminalSession) {
    if (session.state === "ended") {
      dismiss(session.session_id);
      return;
    }
    setPending({ type: "close", sessionId: session.session_id, label: sessionLabel(session) });
  }

  async function doClose(id: string) {
    try {
      await bridge.close(id);
      setSessions((prev) => prev.map((session) => (
        session.session_id === id ? { ...session, state: "ended" } : session
      )));
    } catch (err) {
      setLiveError(`Could not close the terminal: ${String(err)}`);
    }
  }

  function requestCloseAll() {
    if (sessions.length === 0) return;
    setPending({ type: "close-all" });
  }

  async function doCloseAll() {
    try {
      await bridge.closeAll();
      for (const session of sessions) {
        knownIds.current.delete(session.session_id);
        pendingData.current.delete(session.session_id);
        terminals.current.delete(session.session_id);
      }
      setSessions([]);
      setActiveId(null);
    } catch (err) {
      setLiveError(`Could not close the terminals: ${String(err)}`);
    }
  }

  async function confirmPending() {
    const action = pending;
    if (!action) return;
    setPending(null);
    if (action.type === "close") await doClose(action.sessionId);
    else if (action.type === "close-all") await doCloseAll();
    else await writeSession(action.sessionId, action.text);
  }

  return (
    <section className="terminal-view" aria-label="Terminal">
      <div className="term-head">
        <div className="term-open">
          <label className="term-field">
            <span>Profile</span>
            <select aria-label="Terminal profile" value={profile} onChange={(e) => setProfile(e.target.value as TerminalProfile)}>
              <option value="owner">Owner terminal</option>
              <option value="task-low">Task sandbox (Low)</option>
            </select>
          </label>
          <label className="term-field">
            <span>Task</span>
            <select aria-label="Task" value={taskId} disabled={profile !== "task-low"} onChange={(e) => setTaskId(e.target.value)}>
              <option value="">{profile === "task-low" ? "Choose a task…" : "main checkout"}</option>
              {tasks.map((task) => <option key={task.id} value={task.id}>{task.id}</option>)}
            </select>
          </label>
          <button className="btn primary" onClick={() => void openSession()} disabled={blockedReason !== null}
                  title={blockedReason ?? undefined}>Open</button>
          <button className="btn ghost" onClick={requestCloseAll} disabled={sessions.length === 0}>Close all</button>
        </div>
        {blockedReason && <p className="term-reason" role="status">{blockedReason}</p>}
        {formError && <p className="term-error" role="alert">{formError}</p>}
        {liveError && <p className="term-error" role="alert">{liveError}</p>}
        <p className="term-note">
          <span>Captured agent output is not shown here; it stays in Runs &amp; review as normalized events.</span>
          {onOpenRuns && <button className="btn ghost" onClick={onOpenRuns}>Open Runs &amp; review</button>}
        </p>
      </div>

      {sessions.length > 0 && (
        <div className="term-tabs" role="tablist" aria-label="Terminal sessions">
          {sessions.map((session) => (
            <div key={session.session_id} className={`term-tab-wrap ${activeId === session.session_id ? "is-active" : ""}`}>
              <button role="tab" aria-selected={activeId === session.session_id} className="term-tab"
                      title={sessionLabel(session)} onClick={() => setActiveId(session.session_id)}>
                <span className="term-tab-label">{sessionLabel(session)}</span>
                <span className={`term-tab-state ${session.state === "ended" ? "is-ended" : "is-running"}`}>
                  {session.state === "ended" ? endedLabel(session) : session.state}
                </span>
              </button>
              <button className="term-tab-x" aria-label={`Close ${sessionLabel(session)}`}
                      title={`Close ${sessionLabel(session)}`} onClick={() => requestClose(session)}>×</button>
            </div>
          ))}
        </div>
      )}

      <div className="term-stack">
        {sessions.map((session) => (
          <TerminalPane key={session.session_id} session={session} bridge={bridge}
                        active={activeId === session.session_id} register={registerTerminal}
                        onCopy={() => void copySelection(session)} onPaste={() => void requestPaste(session)}
                        onDismiss={() => dismiss(session.session_id)} />
        ))}
        {listLoaded && sessions.length === 0 && (
          <div className="term-empty" role="status">
            No terminal sessions. Open one for {projectId ?? "a project"}.
          </div>
        )}
      </div>

      {pending && (
        <ConfirmDialog pending={pending} sessionCount={sessions.length}
                       onConfirm={() => void confirmPending()} onCancel={() => setPending(null)} />
      )}
    </section>
  );
}

function TerminalPane({ session, bridge, active, register, onCopy, onPaste, onDismiss }: {
  session: TerminalSession;
  bridge: TerminalBridge;
  active: boolean;
  register: (id: string, handle: TerminalHandle | null) => void;
  onCopy: () => void;
  onPaste: () => void;
  onDismiss: () => void;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const banner = bannerFor(session);

  useEffect(() => {
    let cancelled = false;
    let handle: TerminalHandle | null = null;
    let offData: IDisposable | null = null;
    let offResize: IDisposable | null = null;
    let observer: ResizeObserver | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const host = hostRef.current;
    if (!host) return;

    (async () => {
      const created = await createTerminal(host);
      if (cancelled) {
        created.dispose();
        return;
      }
      handle = created;
      register(session.session_id, created);
      offData = created.term.onData((data) => {
        void bridge.write(session.session_id, data).catch(() => undefined);
      });
      offResize = created.term.onResize(({ cols, rows }) => {
        void bridge.resize(session.session_id, clampCols(cols), clampRows(rows)).catch(() => undefined);
      });
      const fitNow = () => {
        try { created.fit.fit(); } catch { /* the container is not measurable yet */ }
      };
      fitNow();
      if (typeof ResizeObserver !== "undefined") {
        observer = new ResizeObserver(() => {
          if (timer) clearTimeout(timer);
          timer = setTimeout(fitNow, RESIZE_DEBOUNCE_MS);
        });
        observer.observe(host);
      }
      setReady(true);
    })().catch((err) => {
      if (!cancelled) setError(String(err));
    });

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      observer?.disconnect();
      offData?.dispose();
      offResize?.dispose();
      handle?.dispose();
      register(session.session_id, null);
    };
  }, [session.session_id, bridge, register]);

  return (
    <div className={`term-pane ${active ? "is-active" : "is-hidden"}`}
         onKeyDown={(e) => {
           if (!e.ctrlKey || !e.shiftKey) return;
           const key = e.key.toLowerCase();
           if (key === "c") { e.preventDefault(); onCopy(); }
           else if (key === "v") { e.preventDefault(); onPaste(); }
         }}>
      <div className={`term-banner ${banner.tone === "caution" ? "is-owner" : "is-low"}`} role="status">
        <strong>{banner.text}</strong>
        {session.cwd && <span className="term-banner-detail mono">{session.cwd}</span>}
        {session.shell && <span className="term-banner-detail mono">{session.shell}</span>}
      </div>
      <div className="term-bar">
        <button className="btn ghost" onClick={onCopy}>Copy selection</button>
        <button className="btn ghost" onClick={onPaste}>Paste</button>
        {session.state === "closing" && <span className="term-status">closing…</span>}
        {session.state === "ended" && (
          <>
            <span className="term-status">{endedLabel(session)}</span>
            <button className="btn ghost" onClick={onDismiss}>Dismiss</button>
          </>
        )}
      </div>
      {session.detail && <p className="term-error" role="alert">{session.detail}</p>}
      {error && <p className="term-error" role="alert">{error}</p>}
      <div className="term-host" ref={hostRef} />
      {!ready && !error && <p className="term-reason" role="status">Starting terminal…</p>}
      {session.state === "ended" && <div className="term-ended" role="status">{endedLabel(session)}</div>}
    </div>
  );
}

function ConfirmDialog({ pending, sessionCount, onConfirm, onCancel }: {
  pending: Pending;
  sessionCount: number;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  let message: ReactNode;
  if (pending.type === "close") {
    message = <>Close <strong>{pending.label}</strong>? Its shell and children end.</>;
  } else if (pending.type === "close-all") {
    message = <>Close all {sessionCount} terminal session{sessionCount === 1 ? "" : "s"}? Their shells and children end.</>;
  } else {
    message = <>Paste <strong>{pending.lines} line{pending.lines === 1 ? "" : "s"}</strong> into the terminal?</>;
  }
  return (
    <div className="term-confirm" role="dialog" aria-modal="true" aria-label="Confirm terminal action">
      <div className="term-confirm-card">
        <p>{message}</p>
        <div className="term-confirm-actions">
          <button className="btn ghost" onClick={onCancel}>Cancel</button>
          <button className="btn primary" onClick={onConfirm}>Confirm</button>
        </div>
      </div>
    </div>
  );
}
