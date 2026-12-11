// G7/N08 (FINISH_PLAN): the DeepSeek balance in Connections. This view renders exactly the
// `GET /v1/providers/deepseek/balance` contract: whether the read succeeded, the balance per currency, when it was
// checked and the error in plain words. DeepSeek is prepaid, so a balance under 2.00 is called out as low. Refresh
// re-reads the same read-only route; the panel has no other action and never shows the key.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, DeepSeekBalance as DeepSeekBalanceInfo } from "../../api/bridge";

/** A balance below this amount (in any currency) is shown as a warning. */
export const LOW_BALANCE_THRESHOLD = 2;
/** Shown when the API has no `/v1/providers/deepseek/balance` route (an older NEXUS). */
export const DEEPSEEK_BALANCE_UNAVAILABLE = "DeepSeek balance needs a newer NEXUS";
/** A calm state for a NEXUS that knows the route but has no balance to show yet. */
export const DEEPSEEK_BALANCE_EMPTY = "No DeepSeek balance is shown right now";
/** A calm state when the back end says the balance cannot be read at the moment. */
export const DEEPSEEK_BALANCE_NOT_AVAILABLE = "The DeepSeek balance is not available right now";
/** A transient read failure; the panel offers Refresh to try again. */
export const DEEPSEEK_BALANCE_READ_FAILED = "The DeepSeek balance could not be read right now";

/** A balance amount arrives as a decimal string; a value that cannot be read is never called low. */
export function isLowBalance(total: string): boolean {
  const amount = Number(String(total).replace(/,/g, ""));
  return Number.isFinite(amount) && amount < LOW_BALANCE_THRESHOLD;
}

/** The time in the owner's local time, with an explicit "checked" marker; never the raw timestamp. */
export function formatChecked(iso: string | null): string {
  if (!iso) return "checked not yet";
  const at = Date.parse(iso);
  if (Number.isNaN(at)) return "checked not yet";
  return `checked ${new Date(at).toLocaleString()}`;
}

/** The back end's error is already a sentence; keep it one bounded line so nothing technical sprawls. */
function errorText(error: string): string {
  return error.trim().replace(/\s+/g, " ").slice(0, 300);
}

export function DeepSeekBalance({ bridge }: { bridge: Bridge }): JSX.Element {
  const [info, setInfo] = useState<DeepSeekBalanceInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [readFailed, setReadFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const next = await bridge.deepseekBalance();
      if (!mounted.current) return;
      setInfo(next);
      setReadFailed(false);
    } catch {
      if (!mounted.current) return;
      setReadFailed(true);
    } finally {
      if (mounted.current) {
        setLoaded(true);
        setBusy(false);
      }
    }
  }, [bridge]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  if (!loaded) {
    return (
      <section className="card cv-state-card" aria-label="DeepSeek balance">
        <p className="muted">Checking the DeepSeek balance…</p>
      </section>
    );
  }

  if (readFailed) {
    return (
      <section className="card cv-state-card" aria-label="DeepSeek balance">
        <h2 className="card-title">DeepSeek balance</h2>
        <p className="muted">{DEEPSEEK_BALANCE_READ_FAILED}</p>
        <div>
          <button type="button" className="btn ghost" onClick={() => void load()} disabled={busy}>Refresh</button>
        </div>
      </section>
    );
  }

  if (!info) {
    return (
      <section className="card cv-state-card" aria-label="DeepSeek balance">
        <h2 className="card-title">DeepSeek balance</h2>
        <p className="muted">{DEEPSEEK_BALANCE_UNAVAILABLE}</p>
      </section>
    );
  }

  const low = info.balances.filter((balance) => isLowBalance(balance.total));

  return (
    <section className="card cv-card" aria-label="DeepSeek balance">
      <div className="card-head">
        <div>
          <h2 className="card-title">DeepSeek balance</h2>
          <div className="card-sub">Prepaid credit for DeepSeek workers; the key stays on this computer.</div>
        </div>
        <button type="button" className="btn ghost" onClick={() => void load()} disabled={busy}>
          {busy ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      <p className="cv-note">{formatChecked(info.checked_utc)}</p>

      {info.balances.length > 0 ? (
        <div className="cv-table-wrap">
          <table className="cv-table" aria-label="DeepSeek balances">
            <thead>
              <tr>
                <th scope="col">Currency</th>
                <th scope="col">Balance</th>
              </tr>
            </thead>
            <tbody>
              {info.balances.map((balance) => (
                <tr key={balance.currency} data-low={isLowBalance(balance.total)}>
                  <th scope="row" className="cv-row-name">{balance.currency}</th>
                  <td>{balance.total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : !info.error && (
        <p className="cv-note">
          {info.available === false ? DEEPSEEK_BALANCE_NOT_AVAILABLE : DEEPSEEK_BALANCE_EMPTY}
        </p>
      )}

      {low.length > 0 && (
        <p className="cv-note warn" role="status">
          Low balance: {low.map((balance) => `${balance.currency} ${balance.total}`).join(", ")}. Top up DeepSeek soon
          so work can continue.
        </p>
      )}

      {info.error && (
        <p className="cv-note error" role="alert">Could not read the balance: {errorText(info.error)}</p>
      )}
    </section>
  );
}
