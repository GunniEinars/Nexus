// R20A/D113 (BILLMODES, permanent): Connections → Usage policy.
//
// Shows every provider in `GET /v1/providers` with its effective and configured usage mode, billing mechanism,
// owner budgets, approved models and validation problems. A provider with no entry is reported as legacy: its
// existing behaviour is unchanged. The owner edit form changes mode, mechanism, budgets (paid_capped only) and the
// free-allowance acknowledgement (free_only on pay_as_you_go only); a paid mode needs an explicit confirmation that
// budgets are estimates and provider billing is authoritative. The form has no field for keys or tokens: credentials
// stay in `dcc credentials`.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type {
  ProviderMechanism,
  ProviderMode,
  ProviderPolicyApplyResult,
  ProviderPolicyEntry,
  ProviderPolicyRow,
  ProvidersInfo,
} from "../api/types";
import { Mono } from "../design/primitives";
import {
  buildEntry,
  draftFromRow,
  formatBudgets,
  freeAllowanceNeeded,
  isLegacyRow,
  isPaidMode,
  LEGACY_TEXT,
  MECHANISM_LABEL,
  MODE_LABEL,
  type PolicyDraft,
} from "./usagePolicyModel";

export const PROVIDERS_UNAVAILABLE = "provider usage policy not available";
export const CREDENTIAL_NOTE = "Credentials are managed with dcc credentials; this form never stores keys or tokens.";
const PAID_WARNING = "Switching to a paid mode authorizes paid inference. Budgets are estimates; provider billing is "
  + "authoritative.";

function errorText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

interface PendingPaid {
  provider: string;
  entry: ProviderPolicyEntry;
  reason: string;
}

export function UsagePolicy({ bridge, projectId }: {
  bridge: Bridge;
  projectId: string;
}): JSX.Element {
  const [info, setInfo] = useState<ProvidersInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<PolicyDraft | null>(null);
  const [pending, setPending] = useState<PendingPaid | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.providers();
      if (!mounted.current) return;
      setInfo(next);
      setLoaded(true);
      setLoadError(null);
    } catch (err) {
      if (!mounted.current) return;
      setInfo(null);
      setLoaded(true);
      setLoadError(errorText(err));
    }
  }, [bridge]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  const startEdit = (row: ProviderPolicyRow) => {
    if (!info) return;
    setEditing(row.provider);
    setDraft(draftFromRow(row, info.mechanisms));
    setFailure(null);
    setNotice(null);
    setPending(null);
  };

  const stopEdit = () => {
    setEditing(null);
    setDraft(null);
    setPending(null);
    setFailure(null);
  };

  const submit = async (provider: string, entry: ProviderPolicyEntry, reason: string) => {
    setBusy(true);
    setFailure(null);
    setNotice(null);
    let result: ProviderPolicyApplyResult;
    try {
      result = await bridge.setProviderPolicy(projectId, provider, entry, reason.trim());
    } catch (err) {
      result = { outcome: "failed", message: errorText(err) };
    }
    if (!mounted.current) return;
    if (result.outcome === "applied") {
      setNotice(`Applied. ${provider}: ${result.before} → ${result.after}. ${result.note}.`);
      setEditing(null);
      setDraft(null);
      setPending(null);
      setBusy(false);
      await load();
      return;
    }
    setFailure(result.message);
    setPending(null);
    setBusy(false);
  };

  const save = () => {
    if (!draft || !editing) return;
    const built = buildEntry(draft);
    if (built.error || !built.entry) {
      setFailure(built.error ?? "invalid usage policy");
      return;
    }
    setFailure(null);
    if (isPaidMode(built.entry.mode)) {
      // Explicit confirmation: budgets are estimates and provider billing remains authoritative.
      setPending({ provider: editing, entry: built.entry, reason: draft.reason });
      return;
    }
    void submit(editing, built.entry, draft.reason);
  };

  if (!loaded) {
    return (
      <section className="card cv-card" aria-label="Usage policy">
        <p role="status" className="muted"><span className="spinner" aria-hidden /> Loading provider usage policy…</p>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="card cv-card" aria-label="Usage policy">
        <p role="alert" className="error">{loadError}</p>
      </section>
    );
  }

  if (info === null) {
    return (
      <section className="card cv-card" aria-label="Usage policy">
        <p role="status" className="muted">{PROVIDERS_UNAVAILABLE}</p>
      </section>
    );
  }

  return (
    <section className="card cv-card" aria-label="Usage policy">
      <div className="card-head">
        <div>
          <h2 className="card-title">Usage policy</h2>
          <div className="card-sub">
            The NEXUS authorization for each provider. Selecting a paid mode never upgrades the provider account:
            the billing mechanism records how the account actually charges.
          </div>
        </div>
        <button type="button" className="btn ghost" onClick={() => void load()} disabled={busy}>Refresh</button>
      </div>

      {info.providers.length === 0 ? (
        <p className="cv-note">{info.legacy}</p>
      ) : (
        <div className="cv-table-wrap">
          <table className="cv-table" aria-label="Provider usage policies">
            <thead>
              <tr>
                <th scope="col">Provider</th>
                <th scope="col">Effective</th>
                <th scope="col">Configured</th>
                <th scope="col">Mechanism</th>
                <th scope="col">Budgets</th>
                <th scope="col">Models</th>
                <th scope="col">Problems</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {info.providers.map((row) => {
                const legacy = isLegacyRow(row);
                return (
                  <tr key={row.provider} data-provider={row.provider} data-legacy={legacy}>
                    <th scope="row" className="cv-row-name">
                      <Mono>{row.provider}</Mono>
                    </th>
                    <td>
                      {legacy
                        ? <span className="state-chip tone-slate">{LEGACY_TEXT}</span>
                        : <span className={`state-chip tone-${row.mode === "disabled" ? "slate" : "emerald"}`}>
                            {MODE_LABEL[row.mode] ?? row.mode}
                          </span>}
                    </td>
                    <td>{row.configured_mode ? (MODE_LABEL[row.configured_mode] ?? row.configured_mode) : <span className="muted">none</span>}</td>
                    <td>{row.mechanism ? (MECHANISM_LABEL[row.mechanism] ?? row.mechanism) : <span className="muted">none</span>}</td>
                    <td>{formatBudgets(row.budgets)}</td>
                    <td>{row.models.length > 0 ? row.models.join(", ") : <span className="muted">none</span>}</td>
                    <td>
                      {row.problems.length === 0
                        ? <span className="muted">none</span>
                        : (
                          <ul className="cv-detail-enforced" aria-label={`Problems for ${row.provider}`}>
                            {row.problems.map((problem, index) => (
                              <li key={`${problem}-${index}`} className="cv-service-error">{problem}</li>
                            ))}
                          </ul>
                        )}
                    </td>
                    <td>
                      <button type="button" className="btn ghost"
                              aria-label={`Edit policy for ${row.provider}`}
                              onClick={() => startEdit(row)} disabled={busy || editing === row.provider}>
                        Edit
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {editing && draft && (
        <div className="cv-detail-block" aria-label={`Edit usage policy for ${editing}`}>
          <h3 className="cv-subhead">Edit {editing}</h3>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "var(--s-3)" }}>
            <label className="set-row-label">
              Usage mode
              <select aria-label={`Usage mode for ${editing}`} value={draft.mode}
                      onChange={(event) => setDraft({ ...draft, mode: event.target.value as ProviderMode })}>
                {info.modes.filter((m) => m !== "legacy").map((m) => (
                  <option key={m} value={m}>{MODE_LABEL[m] ?? m}</option>
                ))}
              </select>
            </label>
            <label className="set-row-label">
              Billing mechanism
              <select aria-label={`Billing mechanism for ${editing}`} value={draft.mechanism}
                      onChange={(event) => setDraft({ ...draft, mechanism: event.target.value as ProviderMechanism })}>
                {info.mechanisms.map((m) => (
                  <option key={m} value={m}>{MECHANISM_LABEL[m] ?? m}</option>
                ))}
              </select>
            </label>
          </div>

          {draft.mode === "paid_capped" && (
            <fieldset className="set-fieldset" aria-label={`Budgets for ${editing}`}>
              <legend className="set-row-label">Budgets (estimates; provider billing is authoritative)</legend>
              <div style={{ display: "flex", gap: "var(--s-3)", flexWrap: "wrap" }}>
                {(["per_task", "daily", "monthly"] as const).map((key) => (
                  <label key={key} className="set-row-label" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span>{key === "per_task" ? "Per task" : key.charAt(0).toUpperCase() + key.slice(1)}</span>
                    <input type="number" inputMode="decimal" min={0} step="any"
                           aria-label={`${key === "per_task" ? "Per-task" : key.charAt(0).toUpperCase() + key.slice(1)} budget for ${editing}`}
                           value={draft.budgets[key]}
                           onChange={(event) => setDraft({ ...draft, budgets: { ...draft.budgets, [key]: event.target.value } })} />
                  </label>
                ))}
              </div>
            </fieldset>
          )}

          {freeAllowanceNeeded(draft.mode, draft.mechanism) && (
            <label className="set-inline" style={{ margin: "var(--s-2) 0" }}>
              <input type="checkbox" aria-label={`Free allowance confirmed for ${editing}`} checked={draft.freeConfirmed}
                     onChange={(event) => setDraft({ ...draft, freeConfirmed: event.target.checked })} />
              <span>I confirmed that this pay-as-you-go account has a free allowance (free_allowance_confirmed).</span>
            </label>
          )}

          <label className="set-row-label" style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: "var(--s-2)" }}>
            Reason (optional)
            <input type="text" maxLength={300} aria-label={`Reason for the policy change for ${editing}`}
                   value={draft.reason} onChange={(event) => setDraft({ ...draft, reason: event.target.value })} />
          </label>

          <div style={{ display: "flex", gap: "var(--s-2)", marginTop: "var(--s-3)" }}>
            <button type="button" className="btn primary" onClick={save} disabled={busy}>
              {busy ? "Saving…" : `Save policy for ${editing}`}
            </button>
            <button type="button" className="btn ghost" onClick={stopEdit} disabled={busy}>Cancel</button>
          </div>
          <p className="cv-note">{CREDENTIAL_NOTE}</p>
        </div>
      )}

      {pending && (
        <div role="alertdialog" aria-label="Confirm paid usage mode"
             style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)", marginTop: "var(--s-3)" }}>
          <p className="set-warn">
            {PAID_WARNING} Switch <Mono>{pending.provider}</Mono> to {MODE_LABEL[pending.entry.mode] ?? pending.entry.mode}?
          </p>
          <div style={{ display: "flex", gap: "var(--s-2)" }}>
            <button type="button" className="btn primary" disabled={busy}
                    onClick={() => void submit(pending.provider, pending.entry, pending.reason)}>
              {busy ? "Saving…" : "Confirm paid mode"}
            </button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => setPending(null)}>Cancel</button>
          </div>
        </div>
      )}

      {notice && <p role="status" className="muted">{notice}</p>}
      {failure && <p role="alert" className="error">{failure}</p>}
    </section>
  );
}
