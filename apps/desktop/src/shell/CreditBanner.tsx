// D148 (owner mandate CREDIT): a provider that refused for lack of credit is shown on every screen ("DeepSeek credit
// exhausted: top up to continue"). Its tasks are parked and dispatch to it is paused; other providers continue.
// After topping up, the owner resumes with one action (two steps here; audited by the launcher).
import { useCallback, useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, ControlAction, ProviderHold } from "../api/bridge";

export const CREDIT_POLL_MS = 10000;

/** Providers with a resume action in the launcher (only paid routes take a key today). */
const RESUME: Record<string, ControlAction> = { deepseek: "provider_resume_deepseek" };

export function CreditBanner({ bridge }: { bridge: Bridge }): JSX.Element | null {
  const [holds, setHolds] = useState<ProviderHold[]>([]);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const refresh = useCallback(async () => {
    try { setHolds((await bridge.providerHolds())?.holds ?? []); } catch { /* keep the last known state */ }
  }, [bridge]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), CREDIT_POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);
  if (!holds.length) return null;
  async function resume(provider: string) {
    const action = RESUME[provider];
    if (!action) return;
    if (confirming !== provider) { setConfirming(provider); return; }
    setError(null);
    try {
      await bridge.control(action);
      setConfirming(null);
      await refresh();
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e).slice(0, 300));
    }
  }
  return (
    <div role="alert" className="banner banner-rose" aria-label="Provider credit exhausted">
      {holds.map((h) => {
        const label = h.label ?? h.provider;
        return (
          <div key={h.provider}>
            <strong>{h.message ?? `${label} credit exhausted: top up to continue`}</strong>
            <span> (since {h.since ?? "unknown"}; {h.refusals ?? 1} refused run{(h.refusals ?? 1) === 1 ? "" : "s"}
              parked; other providers continue)</span>
            {RESUME[h.provider] && (
              <button className="btn ghost" onClick={() => void resume(h.provider)}>
                {confirming === h.provider ? `Confirm: I topped up ${label}; resume` : `Resume ${label}`}
              </button>
            )}
          </div>
        );
      })}
      {error && <span className="warn"> {error}</span>}
    </div>
  );
}
