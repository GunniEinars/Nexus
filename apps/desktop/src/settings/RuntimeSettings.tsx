// R20A/D117 (SETUI, permanent): Settings → Operations.
//
// Renders every entry of the owner-adjustable runtime settings registry from `GET /v1/projects/{id}/settings` and
// groups it by the groups the API reports (recovery, autonomy, resources). Nothing is hard-coded: the labels, types,
// bounds and defaults all come from the API. Apply validates against the registry's bounds, sends only the keys that
// changed through `set_runtime_settings` (owner-command path) and shows the command's before → after result. The
// server validates again and applies the values on its next tick, without a restart.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { RuntimeSettingEntry, RuntimeSettingsApplyResult, RuntimeSettingsInfo, RuntimeSettingValue } from "../api/types";
import { Mono, Panel } from "../design/primitives";
import {
  draftFromEntry,
  formatValue,
  resolveDraft,
  sameValue,
  type Draft,
} from "./runtimeSettingsModel";

/** Shown when the API has no `/v1/projects/{id}/settings` route (an older API) or the project is unknown. */
export const RUNTIME_SETTINGS_UNAVAILABLE = "runtime settings not available";

const GROUP_LABEL: Record<string, string> = {
  recovery: "Recovery",
  autonomy: "Autonomy",
  resources: "Resources",
};

function groupLabel(group: string): string {
  return GROUP_LABEL[group] ?? group.charAt(0).toUpperCase() + group.slice(1);
}

function errorText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export function RuntimeSettings({ bridge, projectId }: {
  bridge: Bridge;
  projectId: string;
}): JSX.Element {
  const [info, setInfo] = useState<RuntimeSettingsInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const mounted = useRef(true);

  const seedDrafts = useCallback((next: RuntimeSettingsInfo) => {
    const seeded: Record<string, Draft> = {};
    for (const entry of next.settings) seeded[entry.key] = draftFromEntry(entry);
    setDrafts(seeded);
  }, []);

  const load = useCallback(async () => {
    try {
      const next = await bridge.runtimeSettings(projectId);
      if (!mounted.current) return;
      setInfo(next);
      if (next) seedDrafts(next);
      setLoaded(true);
      setLoadError(null);
    } catch (err) {
      if (!mounted.current) return;
      setInfo(null);
      setLoaded(true);
      setLoadError(errorText(err));
    }
  }, [bridge, projectId, seedDrafts]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  const updateDraft = (key: string, draft: Draft) => {
    setDrafts((current) => ({ ...current, [key]: draft }));
  };

  const apply = async () => {
    if (!info || busy) return;
    setFailure(null);
    setNotice(null);
    const changed: Record<string, RuntimeSettingValue> = {};
    const errors: string[] = [];
    for (const entry of info.settings) {
      const draft = drafts[entry.key];
      if (!draft) continue;
      const resolved = resolveDraft(entry, draft);
      if (resolved.error) {
        errors.push(resolved.error);
        continue;
      }
      if (!sameValue(resolved.value, entry.value)) changed[entry.key] = resolved.value as RuntimeSettingValue;
    }
    if (errors.length > 0) {
      // Client-side refusal: nothing is sent. The server validates the same registry again.
      setFailure(errors.join(" "));
      return;
    }
    const keys = Object.keys(changed);
    if (keys.length === 0) {
      setNotice("No changes to apply.");
      return;
    }
    setBusy(true);
    let result: RuntimeSettingsApplyResult;
    try {
      result = await bridge.setRuntimeSettings(projectId, changed, reason.trim());
    } catch (err) {
      result = { outcome: "failed", message: errorText(err) };
    }
    if (!mounted.current) return;
    if (result.outcome === "applied") {
      const lines = keys.map((key) => {
        const before = (result.before as Record<string, unknown>)[key];
        const after = (result.after as Record<string, unknown>)[key];
        return `${key}: ${formatValue(before)} → ${formatValue(after)}`;
      });
      setNotice(`Applied. ${lines.join(" · ")}. Applies on the next tick, no restart.`);
      setReason("");
      setBusy(false);
      await load();
      return;
    }
    setFailure(result.message);
    setBusy(false);
  };

  if (!loaded) {
    return (
      <Panel title="Operations">
        <p role="status" className="muted"><span className="spinner" aria-hidden /> Loading runtime settings…</p>
      </Panel>
    );
  }

  if (loadError) {
    return (
      <Panel title="Operations">
        <p role="alert" className="error">{loadError}</p>
      </Panel>
    );
  }

  if (info === null) {
    return (
      <Panel title="Operations">
        <p role="status" className="muted">{RUNTIME_SETTINGS_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const groups = info.groups.length > 0
    ? info.groups
    : [...new Set(info.settings.map((entry) => entry.group))];

  return (
    <Panel title="Operations">
      <p className="muted">
        These values come from the runtime settings registry. Applying a change is an owner command; the supervisor
        re-reads the values on its next tick, so no restart is needed.
      </p>

      {groups.map((group) => {
        const entries = info.settings.filter((entry) => entry.group === group);
        if (entries.length === 0) return null;
        return (
          <section key={group} className="set-group" aria-label={groupLabel(group)}>
            <h3 className="set-group-title">{groupLabel(group)}</h3>
            <div className="set-group-body">
              {entries.map((entry) => (
                <div key={entry.key} className="set-row">
                  <div className="set-row-text">
                    <div className="set-row-label">{entry.label}</div>
                    <div className="set-row-desc">
                      <Mono>{entry.key}</Mono> · effective {formatValue(entry.value)} · default {formatValue(entry.default)}
                    </div>
                  </div>
                  <div className="set-row-value">
                    <div className="set-row-control">
                      <SettingControl entry={entry} draft={drafts[entry.key]} onChange={(d) => updateDraft(entry.key, d)} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        );
      })}

      <div className="set-group" aria-label="Apply runtime settings">
        <div className="set-group-body">
          <div className="set-row">
            <div className="set-row-text">
              <label className="set-row-label" htmlFor="rs-reason">Reason (optional)</label>
              <div className="set-row-desc">Stored with the owner command and the runtime_settings_changed event.</div>
            </div>
            <div className="set-row-value">
              <div className="set-row-control">
                <input id="rs-reason" type="text" value={reason} maxLength={300}
                       aria-label="Reason for the runtime settings change"
                       onChange={(event) => setReason(event.target.value)} />
              </div>
            </div>
          </div>
        </div>
      </div>

      <div style={{ display: "flex", gap: "var(--s-2)", alignItems: "center" }}>
        <button type="button" className="btn primary" onClick={() => void apply()} disabled={busy}>
          {busy ? "Applying…" : "Apply runtime settings"}
        </button>
        <button type="button" className="btn ghost" onClick={() => { seedDrafts(info); setNotice(null); setFailure(null); }}
                disabled={busy}>
          Discard changes
        </button>
      </div>

      {notice && <p role="status" className="muted">{notice}</p>}
      {failure && <p role="alert" className="error">{failure}</p>}
    </Panel>
  );
}

function SettingControl({ entry, draft, onChange }: {
  entry: RuntimeSettingEntry;
  draft: Draft | undefined;
  onChange: (draft: Draft) => void;
}): JSX.Element {
  const id = `rs-${entry.key}`;
  const value = draft ?? draftFromEntry(entry);
  const label = entry.label;

  switch (entry.type) {
    case "int":
    case "float": {
      const text = value.kind === "int" || value.kind === "float" ? value.text : "";
      return (
        <input id={id} type="number" inputMode="decimal"
               min={entry.min} max={entry.max} step={entry.type === "int" ? 1 : "any"}
               aria-label={`${label} (${entry.key})`} value={text}
               onChange={(event) => onChange({ kind: entry.type as "int" | "float", text: event.target.value })} />
      );
    }
    case "bool": {
      const on = value.kind === "bool" ? value.value : entry.value === true;
      return (
        <label className="set-inline" style={{ justifyContent: "flex-end" }}>
          <input id={id} type="checkbox" role="switch" aria-label={`${label} (${entry.key})`}
                 checked={on} onChange={(event) => onChange({ kind: "bool", value: event.target.checked })} />
          <span>{on ? "On" : "Off"}</span>
        </label>
      );
    }
    case "int_list": {
      const text = value.kind === "int_list" ? value.text : "";
      return (
        <input id={id} type="text" aria-label={`${label} (${entry.key})`} value={text}
               placeholder={entry.max_len !== undefined ? `1..${entry.max_len} whole numbers, comma-separated` : "comma-separated"}
               onChange={(event) => onChange({ kind: "int_list", text: event.target.value })} />
      );
    }
    case "host_map": {
      const rows = value.kind === "host_map" ? value.rows : [];
      const setRows = (next: { provider: string; host: string }[]) => onChange({ kind: "host_map", rows: next });
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)" }}>
          {rows.map((row, index) => (
            <div key={index} style={{ display: "flex", gap: "var(--s-2)", alignItems: "center" }}>
              <input type="text" aria-label={`Provider ${index + 1} for ${entry.key}`} value={row.provider}
                     placeholder="provider" style={{ width: 120 }}
                     onChange={(event) => setRows(rows.map((r, i) => i === index ? { ...r, provider: event.target.value } : r))} />
              <input type="text" aria-label={`Host:port ${index + 1} for ${entry.key}`} value={row.host}
                     placeholder="host:port" style={{ width: 190 }}
                     onChange={(event) => setRows(rows.map((r, i) => i === index ? { ...r, host: event.target.value } : r))} />
              <button type="button" className="btn ghost" aria-label={`Remove provider ${index + 1} for ${entry.key}`}
                      onClick={() => setRows(rows.filter((_, i) => i !== index))}>Remove</button>
            </div>
          ))}
          <button type="button" className="btn ghost"
                  onClick={() => setRows([...rows, { provider: "", host: "" }])}>
            Add provider
          </button>
        </div>
      );
    }
    default:
      return <span className="unknown">unsupported setting type</span>;
  }
}
