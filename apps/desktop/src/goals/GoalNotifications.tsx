// Goal notifications (mission G4, task G4C; DECISIONS D53, D60).
//
// Live `goal.state` events with state `complete` or `blocked` become toasts. Events that already exist when the
// component mounts are history and never toast. Every later event is deduped by seq so a re-render with the same
// events cannot toast twice. Blocked reasons and goal ids are untrusted display data and are rendered as React text
// only. The toast look is reused from `CommandToasts` (same `.cmdlog` / `.cmd` classes and `.toasts` container).

import { useEffect, useRef, useState } from "react";
import type { DccEvent } from "../api/types";
import { goalEventsToNotifications, type GoalNotification } from "./model";

const AUTO_DISMISS_MS = 10_000;
const MAX_VISIBLE = 3;

export function GoalNotifications({ events, onOpen }: { events: DccEvent[]; onOpen: () => void }) {
  const [toasts, setToasts] = useState<GoalNotification[]>([]);
  const baseline = useRef<number | null>(null);
  const seen = useRef<Set<number>>(new Set());
  const timers = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());

  useEffect(() => {
    const list = Array.isArray(events) ? events : [];

    // The first pass records the history boundary; nothing already present at mount is a notification.
    if (baseline.current === null) {
      let highest = 0;
      for (const event of list) {
        if (typeof event?.seq === "number") {
          seen.current.add(event.seq);
          if (event.seq > highest) highest = event.seq;
        }
      }
      baseline.current = highest;
      return;
    }

    const fresh = list.filter(
      (event) => typeof event?.seq === "number" && event.seq > baseline.current! && !seen.current.has(event.seq),
    );
    if (fresh.length === 0) return;
    for (const event of fresh) seen.current.add(event.seq);

    const notifications = goalEventsToNotifications(fresh);
    if (notifications.length === 0) return;

    setToasts((prev) => [...prev, ...notifications]);
    for (const notification of notifications) {
      const timer = setTimeout(() => {
        timers.current.delete(notification.seq);
        setToasts((prev) => prev.filter((toast) => toast.seq !== notification.seq));
      }, AUTO_DISMISS_MS);
      timers.current.set(notification.seq, timer);
    }
  }, [events]);

  useEffect(() => () => {
    for (const timer of timers.current.values()) clearTimeout(timer);
    timers.current.clear();
  }, []);

  function dismiss(seq: number) {
    const timer = timers.current.get(seq);
    if (timer) {
      clearTimeout(timer);
      timers.current.delete(seq);
    }
    setToasts((prev) => prev.filter((toast) => toast.seq !== seq));
  }

  if (toasts.length === 0) return null;
  const visible = toasts.slice(-MAX_VISIBLE);

  return (
    <ul className="cmdlog" aria-label="Goal notifications">
      {visible.map((notification) => {
        const tone = notification.kind === "complete"
          ? { background: "var(--emerald-soft)", color: "var(--emerald)" }
          : { background: "var(--amber-soft)", color: "var(--amber)" };
        return (
          <li key={notification.seq} className={`cmd cmd-${notification.kind === "complete" ? "succeeded" : "failed"}`}>
            <button type="button" className="gn-body" aria-label={notification.text} onClick={() => onOpen()}
                    style={{ background: "transparent", border: "none", color: "inherit", font: "inherit",
                             display: "flex", alignItems: "center", gap: "6px", flex: 1, minWidth: 0,
                             padding: 0, cursor: "pointer", textAlign: "left" }}>
              <span className="cmd-kind">goal</span>
              <span className="cmd-state" style={tone}>{notification.kind}</span>
              <span className="cmd-detail">{notification.text}</span>
            </button>
            <button type="button" aria-label={`Dismiss ${notification.text}`} onClick={() => dismiss(notification.seq)}
                    style={{ background: "transparent", border: "none", color: "var(--fg-muted)", font: "inherit",
                             padding: "0 2px", cursor: "pointer" }}>×</button>
          </li>
        );
      })}
    </ul>
  );
}
