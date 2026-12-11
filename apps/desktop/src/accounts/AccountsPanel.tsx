// G5/CP17 (FINISH_PLAN): the owner's Claude accounts. This view renders exactly the `GET /v1/claude-accounts`
// contract: each account's name and sign-in state, its 5-hour and weekly usage against both limits (percent and the
// reset time in local time), the account the principal uses now, and the weekly reserve the principal parks at.
// Switching the principal's account is an audited owner action behind a confirmation, and it only applies to new
// principal activations: a running one is never interrupted. Everything is plain words; the raw rate-limit status
// never reaches the screen.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge, ClaudeAccount, ClaudeAccountsInfo, UsageWindow } from "../api/bridge";
import "./AccountsPanel.css";

/** Shown when the API has no `/v1/claude-accounts` route (an older NEXUS). */
export const ACCOUNTS_UNAVAILABLE = "Claude accounts need a newer NEXUS";
/** A calm state for a NEXUS that knows the route but has no account folders yet. */
export const ACCOUNTS_EMPTY = "No Claude accounts are set up yet";
/** A transient read failure; the panel offers no action and says so calmly. */
export const ACCOUNTS_READ_FAILED = "Claude accounts could not be read right now";

/** Clamp a reported utilisation (a fraction) to a whole percent for the bar and its label. */
export function usagePercent(utilization: number): number {
  if (!Number.isFinite(utilization)) return 0;
  return Math.max(0, Math.min(100, Math.round(utilization * 100)));
}

/** The weekly reserve arrives as a fraction (0.9); accept an already-percent value too. */
export function reservePercent(reserve: number): number {
  if (!Number.isFinite(reserve)) return 90;
  return Math.round(reserve > 0 && reserve <= 1 ? reserve * 100 : reserve);
}

/** A window's reset time in the owner's local time, with the marker saying so; never the raw timestamp. */
export function formatReset(iso: string | null): string {
  if (!iso) return "reset time not known";
  const at = Date.parse(iso);
  if (Number.isNaN(at)) return "reset time not known";
  const text = new Date(at).toLocaleString(undefined, {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });
  return `resets ${text} (local)`;
}

function UsageBar({ label, usage }: { label: string; usage: UsageWindow | null }): JSX.Element {
  if (!usage) {
    return (
      <p className="acct-window">
        <span className="acct-window-label">{label}</span>
        <span className="muted">not reported yet</span>
      </p>
    );
  }
  const percent = usagePercent(usage.utilization);
  return (
    <div className="acct-window">
      <span className="acct-window-label">{label}</span>
      <span className="acct-bar" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100}
            aria-valuenow={percent}>
        <span className="acct-bar-fill" style={{ width: `${percent}%` }} />
      </span>
      <span className="acct-window-value">{percent} %</span>
      <span className="acct-window-reset">{formatReset(usage.resets_utc)}</span>
    </div>
  );
}

function AccountCard({ account, onSwitch }: {
  account: ClaudeAccount;
  onSwitch: (name: string) => void;
}): JSX.Element {
  return (
    <li className="acct-card" aria-label={account.name}>
      <div className="acct-head">
        <span className="acct-name">{account.name}</span>
        {account.active && <span className="badge tone-emerald">Active</span>}
        <span className={account.signed_in ? "acct-status" : "acct-status muted"}>
          {account.signed_in ? "Signed in" : "not signed in yet"}
        </span>
      </div>
      {account.signed_in ? (
        <div className="acct-usage">
          <UsageBar label="5-hour usage" usage={account.five_hour} />
          <UsageBar label="Weekly usage" usage={account.seven_day} />
          {!account.active && (
            <div>
              <button className="btn ghost" onClick={() => onSwitch(account.name)}>Use for the principal</button>
            </div>
          )}
        </div>
      ) : (
        <p className="muted">Sign in to this account to see its usage.</p>
      )}
    </li>
  );
}

export function AccountsPanel({ bridge }: { bridge: Bridge }): JSX.Element {
  const [info, setInfo] = useState<ClaudeAccountsInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.claudeAccounts();
      if (!mounted.current) return;
      setInfo(next);
      setLoadFailed(false);
    } catch {
      if (mounted.current) setLoadFailed(true);
    } finally {
      if (mounted.current) setLoaded(true);
    }
  }, [bridge]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  async function confirmSwitch(account: ClaudeAccount) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const result = await bridge.ownerAction("switch_claude_account", { name: account.name });
      if (!mounted.current) return;
      if (result.ok) {
        setConfirming(null);
        setNotice(`${account.name} is now used for new principal activations.`);
        await load();
      } else {
        setActionError(result.message || "The principal account was not changed.");
      }
    } catch (err) {
      if (mounted.current) setActionError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  if (!loaded) {
    return (
      <section className="accounts-panel" aria-label="Claude accounts">
        <p className="muted">Checking Claude accounts…</p>
      </section>
    );
  }

  if (loadFailed) {
    return (
      <section className="accounts-panel" aria-label="Claude accounts">
        <h2>Claude accounts</h2>
        <p className="muted">{ACCOUNTS_READ_FAILED}</p>
      </section>
    );
  }

  if (!info) {
    return (
      <section className="accounts-panel" aria-label="Claude accounts">
        <h2>Claude accounts</h2>
        <p className="muted">{ACCOUNTS_UNAVAILABLE}</p>
      </section>
    );
  }

  if (info.accounts.length === 0) {
    return (
      <section className="accounts-panel" aria-label="Claude accounts">
        <h2>Claude accounts</h2>
        <p className="muted">{ACCOUNTS_EMPTY}</p>
      </section>
    );
  }

  const target = info.accounts.find((account) => account.name === confirming) ?? null;

  return (
    <section className="accounts-panel" aria-label="Claude accounts">
      <h2>Claude accounts</h2>
      <ul className="accounts-list">
        {info.accounts.map((account) => (
          <AccountCard key={account.name} account={account} onSwitch={setConfirming} />
        ))}
      </ul>
      <p className="accounts-reserve">
        Weekly reserve: the principal pauses at {reservePercent(info.reserve)} % of the weekly limit.
      </p>

      {confirming !== null && target && (
        <div className="confirm" role="alertdialog" aria-label={`Confirm switching to ${target.name}`}>
          <p>
            New principal activations use {target.name}; a running one is not interrupted.
          </p>
          <button className="btn primary" onClick={() => void confirmSwitch(target)} disabled={busy} autoFocus>
            {busy ? "Switching…" : "Confirm switch"}
          </button>
          <button className="btn ghost" onClick={() => setConfirming(null)} disabled={busy}>Cancel</button>
        </div>
      )}

      {notice && <p className="muted" role="status">{notice}</p>}
      {actionError && <p className="error" role="alert">{actionError}</p>}
    </section>
  );
}
