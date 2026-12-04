// Shared live state of one project: snapshot (authoritative registry view), event history + live stream, and the
// set of event sequence numbers that arrived LIVE (only those may animate; replayed history never does).
import { useEffect, useRef, useState } from "react";
import type { Bridge, StreamStatus } from "../api/bridge";
import type { DccEvent, Snapshot } from "../api/types";

export const MAX_EVENTS = 10000;

export interface ProjectState {
  snap: Snapshot | null;
  events: DccEvent[];
  status: StreamStatus;
  error: string | null;
  liveSeqs: Set<number>;
  refresh: () => void;
}

export function useProject(bridge: Bridge, projectId: string | null): ProjectState {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [events, setEvents] = useState<DccEvent[]>([]);
  const [status, setStatus] = useState<StreamStatus>({ state: "connecting", lastSeq: 0 });
  const [error, setError] = useState<string | null>(null);
  const [liveSeqs, setLiveSeqs] = useState<Set<number>>(new Set());
  const seen = useRef(new Set<number>());
  const refreshRef = useRef<() => void>(() => undefined);

  useEffect(() => {
    setSnap(null); setEvents([]); setError(null); setLiveSeqs(new Set()); seen.current = new Set();
    if (!projectId) return;
    let alive = true;
    let unsub: (() => void) | null = null;
    const refresh = () => {
      bridge.snapshot(projectId).then((s) => { if (alive) { setSnap(s); setError(null); } })
        .catch((e) => { if (alive) setError(String(e)); });
    };
    refreshRef.current = refresh;
    (async () => {
      try {
        const s = await bridge.snapshot(projectId);
        if (!alive) return;
        setSnap(s);
        const head = s.head_seq ?? 0;
        const page = await bridge.events(projectId, Math.max(0, head - 2000), 2000);
        if (!alive) return;
        page.events.forEach((e) => seen.current.add(e.seq));
        setEvents(page.events);
        unsub = bridge.subscribe(projectId, page.next_after, (e) => {
          if (seen.current.has(e.seq)) return;
          seen.current.add(e.seq);
          setEvents((prev) => {
            const next = prev.length >= MAX_EVENTS ? prev.slice(prev.length - MAX_EVENTS + 1) : prev.slice();
            next.push(e);
            return next;
          });
          setLiveSeqs((prev) => new Set(prev).add(e.seq));
          if (/^(task\.|run\.|legacy\.|command\.|message\.delivery|cancel\.)/.test(e.kind)) refresh();
        }, setStatus);
      } catch (e) {
        if (alive) setError(String(e));
      }
    })();
    const t = setInterval(refresh, 10000); // liveness, lease and configuration are not events
    return () => { alive = false; clearInterval(t); unsub?.(); };
  }, [bridge, projectId]);

  return { snap, events, status, error, liveSeqs, refresh: () => refreshRef.current() };
}
