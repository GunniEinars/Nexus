// Pairing screen (mission R2, task R2-B). R2-C reads `location.hash`, removes it and passes the secret as
// `initialSecret`; this screen never writes the secret into history, logs or rendered text. After pairing it shows
// the confirmation code large and polls `checkConfirmed()` every 3 s until the owner confirms on the workstation.
import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { MobileError, type PairResult } from "./client";
import { BrandHeader, MobileSurface, describeError, type MobileClientLike } from "./shared";

const POLL_MS = 3000;
const NOT_PERSISTENT = "This browser cannot keep the pairing; you will pair again next time";

/** Fixed language for pairing failures (forbidden from /pair means the secret was refused, not "use the desktop"). */
export function pairErrorText(error: unknown): string {
  if (error instanceof MobileError) {
    if (error.kind === "forbidden") return "Pairing refused — the secret is invalid, used or expired.";
    if (error.kind === "disabled") return "Remote access is disabled on the workstation.";
    if (error.kind === "network") return "Cannot reach the workstation. Check the connection and try again.";
    if (error.kind === "host_mismatch") return "This server could not prove it issued the pairing secret. Nothing was stored.";
    if (error.kind === "host_changed") {
      return `${error.message} If you reinstalled NEXUS on that computer, forget the old host and use this one; otherwise do not.`;
    }
    if (error.kind === "unauthorized") {
      return error.pending ? "Waiting for confirmation." : "This device is no longer paired. Pair again.";
    }
  }
  return error instanceof Error ? error.message : String(error);
}

export function PairScreen({ client, initialSecret, persistent = true, onPaired }: {
  client: MobileClientLike;
  initialSecret?: string;
  /** `false` for the session-only credential store (storage.ts): the pairing will not survive a reload. */
  persistent?: boolean;
  onPaired: () => void;
}) {
  const [secret, setSecret] = useState(initialSecret ?? "");
  const [pairing, setPairing] = useState(false);
  const [result, setResult] = useState<PairResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const done = useRef(false);

  async function submit() {
    const value = secret.trim();
    if (!value || pairing) return;
    setPairing(true);
    setError(null);
    try {
      const paired = await client.pair(value);
      setSecret(""); // the one-time secret is no longer needed once redeemed
      setResult(paired);
    } catch (e) {
      setError(e);
    } finally {
      setPairing(false);
    }
  }

  // Poll for the owner's confirmation. Stops on unmount and never calls `onPaired` twice.
  useEffect(() => {
    if (!result || done.current) return;
    let alive = true;
    const poll = async () => {
      if (!alive || done.current) return;
      try {
        const confirmed = await client.checkConfirmed();
        if (alive && confirmed && !done.current) {
          done.current = true;
          onPaired();
        }
      } catch (e) {
        if (alive && !done.current) setError(e);
      }
    };
    const timer = setInterval(() => { void poll(); }, POLL_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [client, result, onPaired]);

  return (
    <MobileSurface className="mt-pair">
      <div className="mt-main is-notabbed">
        <BrandHeader />

        {!result ? (
          <>
            <section className="mt-card" aria-label="Pair this device">
              <h1 className="mt-title">Pair this device</h1>
              <p className="mt-note">
                Open the pairing link from your workstation or enter the one-time secret it shows. The secret can be used
                once and expires quickly.
              </p>
              <div className="mt-field" style={{ marginTop: "var(--s-4)" }}>
                <label htmlFor="mt-pair-secret">Pairing secret</label>
                <input
                  id="mt-pair-secret"
                  className="mt-input"
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  value={secret}
                  onChange={(e) => setSecret(e.currentTarget.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") void submit(); }}
                />
              </div>
              <button
                type="button"
                className="mt-btn mt-touch mt-primary is-block"
                style={{ marginTop: "var(--s-4)" }}
                onClick={() => void submit()}
                disabled={pairing || secret.trim() === ""}
              >
                {pairing ? <><Loader2 size={16} className="mt-spin" aria-hidden /> Pairing…</> : "Pair"}
              </button>
              {error != null && (
                <p role="alert" className="mt-error mt-error-forbidden" style={{ marginTop: "var(--s-4)" }}>
                  {pairErrorText(error)}
                </p>
              )}
              {error instanceof MobileError && error.kind === "host_changed" && error.accept && (
                <button type="button" className="mt-btn" style={{ marginTop: "var(--s-3)" }}
                        onClick={() => { const accept = (error as MobileError).accept; if (!accept) return;
                          void accept().then((paired) => { setError(null); setResult(paired); }, (e) => setError(e)); }}>
                  Forget the old host and use this one
                </button>
              )}
              {!persistent && <p role="status" className="mt-warning" style={{ marginTop: "var(--s-4)" }}>{NOT_PERSISTENT}</p>}
            </section>
            <p className="mt-note">
              The secret is sent once to your workstation. NEXUS never shows it again and never stores it in this browser.
            </p>
          </>
        ) : (
          <section className="mt-card" aria-label="Confirm the pairing">
            <h1 className="mt-title">Confirm this device</h1>
            <p className="mt-note">Confirm this code on your workstation:</p>
            <div className="mt-pair-code" aria-label="Confirmation code">{result.confirmationCode}</div>
            <p className="mt-note" style={{ marginTop: "var(--s-3)" }}>
              Ask the workstation owner to confirm this code in NEXUS (Connections → Mobile devices) or with{" "}
              <code>dcc remote pending</code>. The code belongs to this phone only.
            </p>
            <p className="mt-note" style={{ textAlign: "center" }}>
              <Loader2 size={15} className="mt-spin" aria-hidden /> Waiting for confirmation…
            </p>
            <ol className="mt-steps" style={{ marginTop: "var(--s-4)" }}>
              <li>The workstation shows the same six digits.</li>
              <li>Confirm the device there.</li>
              <li>This screen opens your projects as soon as the workstation agrees.</li>
            </ol>
            {!persistent && <p role="status" className="mt-warning" style={{ marginTop: "var(--s-4)" }}>{NOT_PERSISTENT}</p>}
            {error != null && (
              <div className="mt-error mt-error-forbidden" style={{ marginTop: "var(--s-4)" }}>
                <p role="alert" style={{ margin: 0 }}>{pairErrorText(error)}</p>
                {describeError(error).rePair && (
                  <div className="mt-error-actions">
                    <button type="button" className="mt-btn mt-touch mt-primary"
                            onClick={() => { done.current = false; setError(null); setResult(null); }}>
                      Pair again
                    </button>
                  </div>
                )}
              </div>
            )}
          </section>
        )}
      </div>
    </MobileSurface>
  );
}
