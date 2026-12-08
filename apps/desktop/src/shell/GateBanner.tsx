// D144 (owner mandates BACKUP2, BUNDLE): test gates never run concurrently on this host. A gate that waits for the
// host heavy lane or for a quiet CPU is shown here ("gate waiting: CPU busy, n min") until it starts or gives up
// after its maximum wait. For a CPU wait the owner can "run anyway" (two steps; audited by the launcher). A lane
// wait has no override: two NEXUS heavy jobs at once is what starved the gates.
import { useCallback, useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, GateWaiting } from "../api/bridge";

export const GATES_POLL_MS = 5000;

export function gateLabel(w: GateWaiting): string {
  const what = w.kind === "cpu" ? "CPU busy" : "heavy lane busy";
  const n = Math.max(0, Math.round(w.waited_min ?? 0));
  return `gate waiting: ${what}, ${n} min`;
}

export function GateBanner({ bridge }: { bridge: Bridge }): JSX.Element | null {
  const [waiting, setWaiting] = useState<GateWaiting[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const refresh = useCallback(async () => {
    try { setWaiting((await bridge.gates())?.waiting ?? []); } catch { /* keep the last known state */ }
  }, [bridge]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), GATES_POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);
  if (!waiting.length) return null;
  const overridable = waiting.some((w) => w.kind === "cpu" && w.can_run_anyway);
  async function runAnyway() {
    if (!confirming) { setConfirming(true); return; }
    setError(null);
    try {
      await bridge.control("gate_run_anyway");
      setConfirming(false);
      await refresh();
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e).slice(0, 300));
    }
  }
  return (
    <div role="status" className="banner banner-amber" aria-label="Test gate waiting">
      {waiting.map((w) => (
        <div key={w.who}>
          <strong>{gateLabel(w)}</strong>
          <span> ({w.who}; gives up after {w.max_wait_min ?? 30} min){w.reason ? `: ${w.reason}` : ""}</span>
        </div>
      ))}
      {overridable && (
        <button className="btn ghost" onClick={() => void runAnyway()}>
          {confirming ? "Confirm: run the gate on a busy CPU" : "Run anyway"}
        </button>
      )}
      {error && <span className="warn"> {error}</span>}
    </div>
  );
}
