import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { PreviewControlResult, PreviewStatus, PreviewsInfo } from "../api/types";

/** R1E (WS4, D81): per-task application previews. The URL is only ever shown as text, never opened. */

const REFRESH_MS = 5000;
/** Only a loopback origin is copyable; anything else stays visible text without a copy affordance. */
export const LOOPBACK_URL_RE = /^http:\/\/127\.0\.0\.1:\d+\/$/;
const LIVE_STATES = new Set(["starting", "ready"]);
const UNBOUND_MESSAGE =
  "Previews are not available yet: the preview launcher is not configured on the server, so nothing can start. " +
  "The server owner binds the launcher; until then this list is read-only.";

export interface PreviewsPanelProps {
  bridge: Bridge;
  projectId: string;
  taskId: string;
}

/** The record a row should show: a live one if any, otherwise the most recently started record. */
export function currentPreview(records: PreviewStatus[]): PreviewStatus | undefined {
  const live = records.filter((record) => LIVE_STATES.has(record.state));
  return (live.length ? live : records).reduce<PreviewStatus | undefined>((best, record) => {
    if (!best) return record;
    const a = Date.parse(record.started_at);
    const b = Date.parse(best.started_at);
    return Number.isNaN(a) || (!Number.isNaN(b) && a < b) ? best : record;
  }, undefined);
}

function tone(state: string): string {
  if (state === "ready") return "emerald";
  if (state === "starting") return "blue";
  if (state === "stopped") return "slate";
  if (state === "timeout") return "amber";
  return "rose"; // exited, failed, and any unknown state is never shown as healthy
}

/** Plain-language text for a control outcome; the detail is assistant/server text and rendered as text only. */
function outcomeMessage(result: PreviewControlResult): string {
  switch (result.outcome) {
    case "unconfigured":
      return "Previews are not available: the preview launcher is not configured on the server.";
    case "conflict":
      return "The preview could not be changed: the task is no longer live, its worktree is unavailable, " +
        "or the previews configuration is invalid.";
    case "not_found":
      return "No such preview is running for this task.";
    case "rate_limited":
      return "Too many preview requests; wait a moment and try again.";
    default:
      return result.detail ? `Preview request failed: ${result.detail}` : "Preview request failed.";
  }
}

export function PreviewsPanel({ bridge, projectId, taskId }: PreviewsPanelProps): JSX.Element {
  const [info, setInfo] = useState<PreviewsInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.previews(projectId, taskId);
      if (!mounted.current) return;
      setInfo(next);
      setLoadError(null);
    } catch (err) {
      if (mounted.current) setLoadError(String(err));
    }
  }, [bridge, projectId, taskId]);

  useEffect(() => {
    mounted.current = true;
    void load();
    const timer = window.setInterval(() => { void load(); }, REFRESH_MS);
    return () => {
      mounted.current = false;
      window.clearInterval(timer);
    };
  }, [load]);

  const control = async (name: string, action: "start" | "stop") => {
    setBusy(`${name}:${action}`);
    setActionError(null);
    let result: PreviewControlResult;
    try {
      result = action === "start"
        ? await bridge.previewStart(projectId, taskId, name)
        : await bridge.previewStop(projectId, taskId, name);
    } catch (err) {
      result = { outcome: "failed", detail: String(err) };
    }
    if (!mounted.current) return;
    setBusy(null);
    setActionError(result.outcome === "started" || result.outcome === "stopped" ? null : outcomeMessage(result));
    await load();
  };

  const copy = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      if (mounted.current) setCopied(url);
    } catch {
      if (mounted.current) setActionError("Could not copy the URL to the clipboard.");
    }
  };

  if (info === null) {
    return loadError
      ? <p role="alert" className="error">{loadError}</p>
      : <p className="ri-side-empty"><span className="spinner" aria-hidden /> Loading previews…</p>;
  }

  const unbound = info.launcher !== "bound";
  return (
    <div className="previews">
      {unbound && <p role="status" className="ri-truncated">{UNBOUND_MESSAGE}</p>}
      {info.error && <p role="alert" className="error">The previews configuration is invalid: {info.error}</p>}
      {loadError && <p role="alert" className="error">{loadError}</p>}
      {actionError && <p role="alert" className="error">{actionError}</p>}
      {info.configured.length === 0 ? (
        <p className="ri-side-empty">No previews are configured for this project.</p>
      ) : (
        <ul className="previews-list">
          {info.configured.map((name) => {
            const record = currentPreview(info.previews.filter((p) => p.name === name));
            const state = record?.state ?? "not started";
            const live = record !== undefined && LIVE_STATES.has(record.state);
            const url = record?.url ?? null;
            const loopback = url !== null && LOOPBACK_URL_RE.test(url);
            const starting = busy === `${name}:start`;
            const stopping = busy === `${name}:stop`;
            return (
              <li key={name} className="previews-row">
                <div className="previews-head">
                  <span className="previews-name">{name}</span>
                  <span className={`state-chip tone-${tone(state)}`}>{state}</span>
                </div>
                <div className="previews-url">
                  {url === null ? (
                    <span className="muted">no loopback URL while not live</span>
                  ) : (
                    <>
                      <code className="mono">{url}</code>{" "}
                      {loopback
                        ? (
                          <button type="button" className="btn ghost" onClick={() => void copy(url)}>
                            {copied === url ? "Copied" : "Copy URL"}
                          </button>
                        )
                        : <span className="muted">(not a loopback URL; not copied)</span>}
                    </>
                  )}
                </div>
                <div className="previews-actions">
                  <button type="button" className="btn" aria-label={`Start preview ${name}`}
                          disabled={unbound || live || busy !== null}
                          onClick={() => void control(name, "start")}>
                    {starting ? "Starting…" : "Start"}
                  </button>
                  <button type="button" className="btn ghost" aria-label={`Stop preview ${name}`}
                          disabled={unbound || !live || busy !== null}
                          onClick={() => void control(name, "stop")}>
                    {stopping ? "Stopping…" : "Stop"}
                  </button>
                </div>
                {record?.detail && <p className="previews-detail muted">{record.detail}</p>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
