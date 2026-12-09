// D139 (owner mandate H1DIR §4): "Pause all autonomy" is shown on every screen while it is on. While paused no
// principal is woken, nothing is dispatched and no goal continues, for every project; running work finishes. The
// owner resumes here (two steps) or pauses from the command palette. The switch itself is set by the launcher.
import { useCallback, useEffect, useState } from "react";
import type { JSX } from "react";
import type { AutonomyInfo, Bridge } from "../api/bridge";

export const AUTONOMY_POLL_MS = 5000;

export function useAutonomy(bridge: Bridge): [AutonomyInfo | null, () => Promise<void>] {
  const [info, setInfo] = useState<AutonomyInfo | null>(null);
  const refresh = useCallback(async () => {
    try { setInfo(await bridge.autonomy()); } catch { /* keep the last known state */ }
  }, [bridge]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), AUTONOMY_POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);
  return [info, refresh];
}

export function AutonomyBanner({ bridge, info, onChanged }: { bridge: Bridge; info: AutonomyInfo | null;
                                                               onChanged: () => void }): JSX.Element | null {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!info?.paused) return null;
  async function resume() {
    if (!confirming) { setConfirming(true); return; }
    setError(null);
    try {
      await bridge.control("autonomy_resume");
      setConfirming(false);
      onChanged();
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e).slice(0, 300));
    }
  }
  return (
    <div role="alert" className="banner banner-rose" aria-label="All autonomy paused">
      <strong>All autonomy paused</strong>
      <span> since {info.since ?? "unknown"}{info.reason ? ` (${info.reason})` : ""}: no principal wake-ups, no new
        dispatch and no goal continuation in any project. Running work finishes.</span>
      <button className="btn ghost" onClick={() => void resume()}>
        {confirming ? "Confirm: resume all autonomy" : "Resume autonomy"}
      </button>
      {error && <span className="warn"> {error}</span>}
    </div>
  );
}
