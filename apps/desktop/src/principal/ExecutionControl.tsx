// Execution control for one role (D46, D50; owner mandate REC §3). Options are the exact tokens the harness
// capability manifest declares for the configured model; "Model default" means no flag (the harness's own default).
// Distinguishes: requested (the override), applied (what the last real run put on its command line), documented
// model default, and provider confirmation (neither qualified harness reports one, so it stays "not reported").
import { useEffect, useRef, useState } from "react";
import { Brain, Check, ChevronDown } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, ExecutionInfo } from "../api/types";
import "./ExecutionControl.css";

const LABEL: Record<string, string> = { low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Max" };
export const effortLabel = (v: string | null | undefined) => (v ? LABEL[v] ?? v : "Model default");

export function ExecutionControl({ bridge, projectId, role, submit, refreshKey = 0 }: {
  bridge: Bridge; projectId: string; role: "principal" | "worker";
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void; refreshKey?: number;
}) {
  const [info, setInfo] = useState<ExecutionInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState<{ value: string | null } | null>(null);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    const load = () => bridge.execution(projectId).then((i) => { if (alive) { setInfo(i); setError(null); } })
      .catch((e) => { if (alive) setError(String(e)); });
    load();
    const t = setInterval(load, 5000);
    return () => { alive = false; clearInterval(t); };
  }, [bridge, projectId, refreshKey]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("mousedown", close); window.addEventListener("keydown", esc);
    return () => { window.removeEventListener("mousedown", close); window.removeEventListener("keydown", esc); };
  }, [open]);

  const r = info?.roles[role];
  const eff = r?.reasoning_effort;
  const current = eff?.current?.value ?? null;
  // A pending choice is shown until the stored override matches it.
  useEffect(() => { if (pending && (pending.value ?? null) === current) setPending(null); }, [current, pending]);

  if (error && !info) return <span className="xc-pill is-unavailable" title={error}><Brain size={13} aria-hidden /> Effort unavailable</span>;
  if (!r || !eff) return null;
  const supported = eff.options.length > 0;
  const lastApplied = r.last_applied?.find((x) => x.control === "reasoning_effort") ?? null;
  const shown = pending ? pending.value : current;

  async function choose(value: string | null) {
    setOpen(false);
    if (value === shown) return;  // compare with what the owner sees, including a pending choice
    setPending({ value });
    await submit("set_execution", value ? { role, control: "reasoning_effort", value } : { role, control: "reasoning_effort" });
  }

  return (
    <div className="xc" ref={ref}>
      <button type="button" className={`xc-pill ${pending ? "is-pending" : ""}`} aria-haspopup="listbox" aria-expanded={open}
              aria-label={`${role === "principal" ? "Principal" : "Worker"} reasoning effort: ${effortLabel(shown)}${pending ? " (pending)" : ""}`}
              disabled={!supported} title={supported ? "Reasoning effort" : "This harness/model declares no reasoning-effort control"}
              onClick={() => setOpen(!open)}>
        <Brain size={13} aria-hidden />
        <span className="xc-model">{r.model_configured ?? "model unknown"}</span>
        <span className="xc-sep" aria-hidden>·</span>
        <span>{effortLabel(shown)}</span>
        {pending && <span className="xc-badge">pending</span>}
        <ChevronDown size={12} aria-hidden />
      </button>
      {open && (
        <div className="popover xc-pop" role="listbox" aria-label="Reasoning effort">
          <div className="pop-label">Reasoning effort · {r.harness}{r.harness_version_tested ? ` ${r.harness_version_tested}` : ""}</div>
          <button type="button" role="option" aria-selected={current === null} className="pop-item xc-opt" onClick={() => choose(null)}>
            <span className="xc-opt-main"><span>Model default</span>
              <span className="pop-item-sub">{eff.model_default ?? "the harness's own default"}</span></span>
            {current === null && <Check size={14} aria-hidden />}
          </button>
          {eff.options.map((v) => (
            <button type="button" key={v} role="option" aria-selected={current === v} className="pop-item xc-opt" onClick={() => choose(v)}>
              <span className="xc-opt-main"><span>{effortLabel(v)} <code className="xc-token">{v}</code></span>
                {eff.warnings[v] && <span className="pop-item-sub warn">{eff.warnings[v]}</span>}</span>
              {current === v && <Check size={14} aria-hidden />}
            </button>
          ))}
          <div className="pop-sep" />
          <dl className="xc-facts">
            <dt>Takes effect</dt>
            <dd>{role === "principal" ? "From the next activation; the session is preserved" : "For tasks dispatched from now on; running work is unchanged"}</dd>
            <dt>Override</dt><dd>{eff.current ? `${eff.current.value} (${eff.current.level})` : "none: model default"}</dd>
            <dt>Last run applied</dt>
            <dd>{lastApplied ? (lastApplied.applied.state === "applied" ? lastApplied.applied.via : "no flag (model default)") : "no run recorded yet"}</dd>
            <dt>Provider confirms</dt><dd>{eff.confirmation === "none" ? "not reported by this harness" : eff.confirmation}</dd>
            {lastApplied?.out_of_band && <><dt>Note</dt><dd className="warn">{lastApplied.out_of_band.env} is set outside NEXUS</dd></>}
          </dl>
        </div>
      )}
    </div>
  );
}
