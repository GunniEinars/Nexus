// R20B/D113 (BILLMODES): mobile provider usage policy, read-only.
//
// `set_provider_policy` is a desktop-only owner command with no gateway tier (D113): enabling paid inference from a
// phone waits for passkey step-up (MB4). The phone therefore shows `GET /r/v1/providers` exactly as the workstation
// reports it and never offers an edit control; the note says to change it on the desktop.
//
// Effective/configured modes, mechanisms and budgets are rendered with the same pure helpers as the desktop Usage
// policy panel (`connections/usagePolicyModel.ts`), which imports only `../api/types`. Provider names, model names and
// validation problems are untrusted display text rendered as React text only. Credentials are never part of the
// report and never appear here.
import { useEffect, useState } from "react";
import type { ProvidersInfo } from "../api/types";
import {
  LEGACY_TEXT, MECHANISM_LABEL, MODE_LABEL, formatBudgets, isLegacyRow,
} from "../connections/usagePolicyModel";
import {
  EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader, isHttpStatus,
  type MobileClientLike,
} from "./shared";

/** The gateway route for the provider policy report (`Backend.providers`, D113). */
export const PROVIDERS_PATH = "/r/v1/providers";
export const PROVIDERS_UNAVAILABLE = "Provider usage policies are not available from this workstation yet.";
/** The requirement: this surface is read-only on a phone. */
export const PROVIDER_POLICY_DESKTOP_ONLY = "Read-only on this phone — change on the desktop.";

function modeText(mode: string): string {
  return MODE_LABEL[mode] ?? mode;
}

function mechanismText(mechanism: string | null): string {
  if (mechanism === null) return "none";
  return MECHANISM_LABEL[mechanism] ?? mechanism;
}

export function ProviderPolicyScreen({ client, onBack, onPairAgain }: {
  client: MobileClientLike;
  onBack?: () => void;
  onPairAgain?: () => void;
}) {
  const [info, setInfo] = useState<ProvidersInfo | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    setInfo(null);
    setLoadError(null);
    client
      .get<ProvidersInfo>(PROVIDERS_PATH)
      .then((next) => { if (alive) setInfo(next); })
      .catch((error) => { if (alive) setLoadError(error); });
    return () => { alive = false; };
  }, [client, reload]);

  return (
    <MobileSurface>
      <ScreenHeader title="Usage policy" subtitle="Provider usage policies" onBack={onBack} />

      <div className="mt-main is-notabbed">
        {loadError != null ? (
          isHttpStatus(loadError, 404) ? (
            <EmptyState title={PROVIDERS_UNAVAILABLE} detail="Update the workstation gateway to enable this screen." />
          ) : (
            <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
          )
        ) : info === null ? (
          <Loading label="Loading provider usage policies…" />
        ) : (
          <>
            <p className="mt-note">{PROVIDER_POLICY_DESKTOP_ONLY}</p>

            {info.providers.length === 0 ? (
              <p className="mt-note">{info.legacy}</p>
            ) : (
              info.providers.map((row) => {
                const legacy = isLegacyRow(row);
                const effective = legacy ? LEGACY_TEXT : modeText(row.mode);
                return (
                  <section
                    key={row.provider}
                    className="mt-card mt-usage"
                    aria-label={`Usage policy for ${row.provider}`}
                    data-provider={row.provider}
                    data-legacy={legacy}
                  >
                    <div className="mt-card-head">
                      <h2 className="mt-card-title mt-mono">{row.provider}</h2>
                      <span className={`mt-status mt-tone-${legacy || row.mode === "disabled" ? "slate" : "emerald"}`}>
                        <span className="mt-dot" aria-hidden />
                        {effective}
                      </span>
                    </div>
                    <dl className="mt-usage-totals">
                      <div className="mt-usage-row" data-policy-key="configured">
                        <dt>Configured</dt>
                        <dd>{row.configured_mode ? modeText(row.configured_mode) : <span className="mt-muted">none</span>}</dd>
                      </div>
                      <div className="mt-usage-row" data-policy-key="mechanism">
                        <dt>Mechanism</dt>
                        <dd>{mechanismText(row.mechanism)}</dd>
                      </div>
                      <div className="mt-usage-row" data-policy-key="budgets">
                        <dt>Budgets</dt>
                        <dd>{formatBudgets(row.budgets)}</dd>
                      </div>
                      <div className="mt-usage-row" data-policy-key="models">
                        <dt>Models</dt>
                        <dd>{row.models.length > 0 ? row.models.join(", ") : <span className="mt-muted">none</span>}</dd>
                      </div>
                      <div className="mt-usage-row" data-policy-key="problems">
                        <dt>Problems</dt>
                        <dd>
                          {row.problems.length === 0 ? (
                            <span className="mt-muted">none</span>
                          ) : (
                            <ul className="mt-rows">
                              {row.problems.map((problem, index) => (
                                <li key={`${problem}-${index}`} className="mt-option-warning">{problem}</li>
                              ))}
                            </ul>
                          )}
                        </dd>
                      </div>
                    </dl>
                  </section>
                );
              })
            )}
          </>
        )}
      </div>
    </MobileSurface>
  );
}
