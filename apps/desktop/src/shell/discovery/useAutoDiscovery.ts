// N27 (audit 3.15): rediscover this computer about once a day without the owner having to think about it. On app
// start the hook reads the host profile's discovery time (the same `bridge.host()` read the Connections view uses)
// and, when it is missing or more than a day old, runs the existing rediscover control (`host_discover`, the call
// Connections' Rediscover button makes) once. A `localStorage` timestamp stops a second run within 24 h, so a
// remount or a restart in the same day is quiet. Everything happens in an effect, so rendering is never blocked;
// a failed read or run is invisible apart from a `console.warn`. The notice is a small, self-contained component so
// the shell can mount it with only the bridge, like the other banners.
import { createElement, useEffect, useRef, useState } from "react";
import type { Bridge } from "../../api/bridge";

/** How old a discovery may be before the app refreshes it on its own. */
export const AUTO_DISCOVERY_INTERVAL_MS = 24 * 60 * 60 * 1000;
/** How long the calm "checked just now" notice stays visible after a run. */
export const DISCOVERY_NOTICE_MS = 10_000;
/** Where the last run time is remembered across app starts. */
export const AUTO_DISCOVERY_LAST_RUN_KEY = "nexus.autoDiscovery.lastRun";
/** The one line shown after an automatic discovery. */
export const DISCOVERY_NOTICE_TEXT = "Checked this computer's tools just now";

export interface AutoDiscoveryState {
  /** True for `DISCOVERY_NOTICE_MS` after an automatic rediscovery finished. */
  notice: boolean;
}

/** The remembered last run time, or null when absent, unreadable or not a number. Never throws. */
function readLastRun(): number | null {
  try {
    const raw = localStorage.getItem(AUTO_DISCOVERY_LAST_RUN_KEY);
    if (raw === null) return null;
    const value = Number(raw);
    return Number.isFinite(value) ? value : null;
  } catch {
    return null;
  }
}

/** Best effort: a blocked or full storage must not stop discovery. Never throws. */
function writeLastRun(at: number): void {
  try {
    localStorage.setItem(AUTO_DISCOVERY_LAST_RUN_KEY, String(at));
  } catch {
    // Nothing to do; this app start still checks at most once.
  }
}

/** A missing, unparseable or older-than-a-day timestamp needs a fresh discovery. */
export function discoveryIsStale(discoveredUtc: string | null | undefined, now: number): boolean {
  if (!discoveredUtc) return true;
  const then = Date.parse(discoveredUtc);
  if (!Number.isFinite(then)) return true;
  return now - then > AUTO_DISCOVERY_INTERVAL_MS;
}

export function useAutoDiscovery(bridge: Bridge, now: () => number = Date.now): AutoDiscoveryState {
  const [notice, setNotice] = useState(false);
  // Keep the clock injectable without re-running the effect when a caller passes a new function on every render.
  const nowRef = useRef(now);
  nowRef.current = now;

  useEffect(() => {
    let alive = true;
    let hide: ReturnType<typeof setTimeout> | null = null;

    function ranRecently(): boolean {
      const last = readLastRun();
      // A last run in the future (clock skew) also counts as recent: never hammer discovery.
      return last !== null && nowRef.current() - last < AUTO_DISCOVERY_INTERVAL_MS;
    }

    async function check() {
      if (ranRecently()) return;

      let discoveredUtc: string | null;
      try {
        discoveredUtc = (await bridge.host()).profile?.discovered_utc ?? null;
      } catch (err) {
        console.warn("automatic discovery: this computer's profile could not be read", err);
        return;
      }
      if (!alive) return;
      if (!discoveryIsStale(discoveredUtc, nowRef.current())) return;
      // Another mount may have finished while this one read the profile.
      if (ranRecently()) return;

      // Remember the attempt before running: an attempt, successful or not, is what "once per 24 h" means.
      writeLastRun(nowRef.current());
      try {
        await bridge.control("host_discover");
      } catch (err) {
        console.warn("automatic discovery could not refresh this computer", err);
        return;
      }
      if (!alive) return;
      setNotice(true);
      hide = setTimeout(() => { if (alive) setNotice(false); }, DISCOVERY_NOTICE_MS);
    }

    void check();
    return () => {
      alive = false;
      if (hide !== null) clearTimeout(hide);
    };
  }, [bridge]);

  return { notice };
}

export interface DiscoveryNoticeProps {
  bridge: Bridge;
  now?: () => number;
}

/**
 * The calm one-line confirmation shown for 10 s after an automatic rediscovery. It owns its hook so the shell can
 * mount it with just the bridge. The component lives in this `.ts` module (the assignment's path) and therefore uses
 * `createElement` instead of JSX.
 */
export function DiscoveryNotice({ bridge, now = Date.now }: DiscoveryNoticeProps) {
  const { notice } = useAutoDiscovery(bridge, now);
  if (!notice) return null;
  return createElement(
    "div",
    { role: "status", "aria-live": "polite", "aria-label": "Computer tools checked", className: "banner tone-slate" },
    DISCOVERY_NOTICE_TEXT,
  );
}
