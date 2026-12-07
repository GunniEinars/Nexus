// R14F (MORN §14–§20, §22, §24; D106): Settings → Principal activity for the selected project.
//
// The panel is read-mostly: the allowance report is content-free (times, counts, trigger event kinds, flags), and
// every value is rendered as React text. Three controls change the allowance through the existing owner command
// path `set_activation_allowance`; each asks for confirmation first and submits exactly one command on confirm.
// "Accepted" is never shown as "applied": the receipt is reported as accepted, and the panel re-reads the report.
import { useCallback, useEffect, useId, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { ActivationInfo } from "../api/types";
import { Mono, Panel } from "../design/primitives";

/** Shown when the API has no `/v1/projects/{id}/activations` route (an older API) or the project is unknown. */
export const ACTIVITY_UNAVAILABLE = "principal activity not available";
/** The command validates 1..500; the panel refuses the same range before submitting. */
export const ALLOWANCE_MIN = 1;
export const ALLOWANCE_MAX = 500;

const BREAKER_OPEN = "Open: the last activations were given the same pending events, so autonomous activation "
  + "pauses until the pending set changes.";
const BREAKER_CLOSED = "Closed: activations are not repeating on an unchanged set of pending events.";
const NETWORK_WAIT = "Waiting: the principal's provider was unreachable, so activation is deferred without "
  + "using the allowance.";
const NETWORK_OK = "Not waiting: no provider outage is currently deferring principal activation.";

type PendingKind = "today" | "daily" | "paused";

interface Pending {
  kind: PendingKind;
  args: Record<string, unknown>;
  question: string;
}

function timeText(iso: string | null): string {
  if (!iso) return "unknown time";
  const t = Date.parse(iso);
  return Number.isNaN(t) ? iso : new Date(t).toLocaleString();
}

function parseAllowance(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return Number.isSafeInteger(value) && value >= ALLOWANCE_MIN && value <= ALLOWANCE_MAX ? value : null;
}

export function PrincipalActivity({ bridge, projectId }: {
  bridge: Bridge;
  projectId: string;
}): JSX.Element {
  const todayId = useId();
  const dailyId = useId();
  const [info, setInfo] = useState<ActivationInfo | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [todayInput, setTodayInput] = useState("");
  const [dailyInput, setDailyInput] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.activations(projectId);
      if (!mounted.current) return;
      setInfo(next);
      setLoaded(true);
      setLoadError(null);
    } catch (err) {
      if (!mounted.current) return;
      setInfo(null);
      setLoaded(true);
      setLoadError(String(err));
    }
  }, [bridge, projectId]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  const startToday = () => {
    setFailure(null);
    const value = parseAllowance(todayInput);
    if (value === null) {
      setFailure(`Enter a whole number from ${ALLOWANCE_MIN} to ${ALLOWANCE_MAX}.`);
      return;
    }
    setPending({
      kind: "today",
      args: { today: value, reason: "owner set today's temporary allowance in Settings" },
      question: `Set today's temporary limit to ${value} activations? It expires by itself at local midnight.`,
    });
  };

  const startDaily = () => {
    setFailure(null);
    const value = parseAllowance(dailyInput);
    if (value === null) {
      setFailure(`Enter a whole number from ${ALLOWANCE_MIN} to ${ALLOWANCE_MAX}.`);
      return;
    }
    setPending({
      kind: "daily",
      args: { daily: value, reason: "owner set the permanent daily allowance in Settings" },
      question: `Set the permanent daily default to ${value} activations?`,
    });
  };

  const startPause = () => {
    if (!info) return;
    setFailure(null);
    const nextPaused = !info.paused;
    setPending({
      kind: "paused",
      args: {
        paused: nextPaused,
        reason: nextPaused ? "owner paused the principal in Settings" : "owner resumed the principal in Settings",
      },
      question: nextPaused
        ? "Pause autonomous principal activations? Owner messages still reach the principal through the inbox."
        : "Resume autonomous principal activations?",
    });
  };

  const confirm = async () => {
    if (!pending || busy) return;
    setBusy(true);
    setFailure(null);
    setNotice(null);
    try {
      const receipt = await bridge.command(projectId, "set_activation_allowance", pending.args);
      if (!mounted.current) return;
      const applied = pending.kind === "paused" ? (pending.args.paused ? "paused" : "resumed") : "updated";
      setNotice(
        `Accepted — not yet executed (${receipt.state}). The supervisor applies the ${applied} change on its next `
        + `tick; refresh the report after that tick to see it. Command ${receipt.command_id}`
        + `${receipt.note ? ` · ${receipt.note}` : ""}.`,
      );
      setPending(null);
      await load();
    } catch (err) {
      if (!mounted.current) return;
      setFailure(String(err));
    } finally {
      if (mounted.current) setBusy(false);
    }
  };

  if (!loaded) {
    return (
      <Panel title="Principal activity">
        <p role="status" className="muted"><span className="spinner" aria-hidden /> Loading principal activity…</p>
      </Panel>
    );
  }

  if (loadError) {
    return (
      <Panel title="Principal activity">
        <p role="alert" className="error">{loadError}</p>
      </Panel>
    );
  }

  if (info === null) {
    return (
      <Panel title="Principal activity">
        <p role="status" className="muted">{ACTIVITY_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const allow = info.allowance;
  const pauseLabel = info.paused ? "Resume principal" : "Pause principal";

  return (
    <Panel title="Principal activity">
      <dl className="kv" aria-label="Principal activation allowance">
        <dt>Allowance</dt>
        <dd>
          <span className="set-metric">{allow.limit}</span> activations for {allow.date}
          {allow.temporary
            ? <span className="muted"> · temporary for today (permanent default {allow.default})</span>
            : <span className="muted"> · permanent daily default</span>}
        </dd>
        <dt>Temporary</dt>
        <dd>
          {allow.temporary
            ? <>Yes for today{allow.reason ? <> · {allow.reason}</> : null}</>
            : <>No{allow.reason ? <> · last reason: {allow.reason}</> : null}</>}
        </dd>
        <dt>Consumed</dt>
        <dd>{info.consumed} used · <b>{info.remaining}</b> remaining</dd>
        <dt>Reset</dt>
        <dd>{info.reset} · {info.timezone} ({info.utc_offset})</dd>
        <dt>Principal</dt>
        <dd>
          <span className={`state-chip tone-${info.paused ? "amber" : "emerald"}`}>{info.paused ? "paused" : "active"}</span>
        </dd>
        <dt>Breaker</dt>
        <dd>{info.breaker_open ? BREAKER_OPEN : BREAKER_CLOSED}</dd>
        <dt>Network wait</dt>
        <dd>{info.network_wait ? NETWORK_WAIT : NETWORK_OK}</dd>
      </dl>

      <table aria-label="Activation history">
        <thead>
          <tr><th scope="col">Time</th><th scope="col">Events</th><th scope="col">Reasons</th></tr>
        </thead>
        <tbody>
          {info.history.map((entry, index) => (
            <tr key={`${entry.time ?? "unknown"}-${index}`}>
              <td>{entry.time ? <time dateTime={entry.time}>{timeText(entry.time)}</time> : <span className="muted">unknown</span>}</td>
              <td>{entry.events}</td>
              <td>{entry.reasons.length > 0 ? entry.reasons.join(", ") : <span className="muted">no trigger kinds reported</span>}</td>
            </tr>
          ))}
          {info.history.length === 0 && (
            <tr><td colSpan={3} className="muted">No principal activation recorded yet.</td></tr>
          )}
        </tbody>
      </table>

      <div className="set-group" aria-label="Principal activity controls">
        <h3 className="set-group-title">Controls</h3>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--s-4)", padding: "var(--s-4) var(--s-5)" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)", minWidth: 220 }}>
            <label htmlFor={todayId} className="set-row-label">Allow N more today</label>
            <div style={{ display: "flex", gap: "var(--s-2)" }}>
              <input id={todayId} type="number" min={ALLOWANCE_MIN} max={ALLOWANCE_MAX} step={1}
                     aria-label="Extra activations for today" value={todayInput}
                     onChange={(event) => setTodayInput(event.target.value)} />
              <button type="button" className="btn" onClick={startToday} disabled={busy}>Allow N more today</button>
            </div>
            <span className="muted">Sets today&apos;s temporary limit to N; it expires at local midnight.</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)", minWidth: 220 }}>
            <label htmlFor={dailyId} className="set-row-label">Permanent daily default</label>
            <div style={{ display: "flex", gap: "var(--s-2)" }}>
              <input id={dailyId} type="number" min={ALLOWANCE_MIN} max={ALLOWANCE_MAX} step={1}
                     aria-label="Permanent daily default" value={dailyInput}
                     onChange={(event) => setDailyInput(event.target.value)} />
              <button type="button" className="btn" onClick={startDaily} disabled={busy}>Set daily default</button>
            </div>
            <span className="muted">Applies every day until changed here or in the project configuration.</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)", minWidth: 200 }}>
            <span className="set-row-label">Autonomous activation</span>
            <button type="button" className={`btn ${info.paused ? "primary" : "danger"}`}
                    onClick={startPause} disabled={busy}>
              {pauseLabel}
            </button>
            <span className="muted">Pausing stops autonomous activations; owner messages still arrive.</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)", minWidth: 160 }}>
            <span className="set-row-label">Report</span>
            <button type="button" className="btn ghost" onClick={() => void load()} disabled={busy}>
              Refresh report
            </button>
            <span className="muted">Re-reads the allowance from the API.</span>
          </div>
        </div>
      </div>

      {pending && (
        <div role="alertdialog" aria-label="Confirm principal activity change"
             style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)", padding: "var(--s-3) 0" }}>
          <p className="set-warn">{pending.question}</p>
          <div style={{ display: "flex", gap: "var(--s-2)" }}>
            <button type="button" className="btn primary" onClick={() => void confirm()} disabled={busy}>
              {busy ? "Submitting…" : "Confirm"}
            </button>
            <button type="button" className="btn ghost" onClick={() => setPending(null)} disabled={busy}>Cancel</button>
          </div>
        </div>
      )}

      {notice && <p role="status" className="muted">{notice}</p>}
      {failure && <p role="alert" className="error">{failure}</p>}

      <p className="muted">
        <Mono>set_activation_allowance</Mono> is an owner-only command: it is validated, persisted and re-read every
        tick, so no restart is needed.
      </p>
    </Panel>
  );
}
