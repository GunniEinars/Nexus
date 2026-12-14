// Mission Control — Signal 2 flagship (SIGNAL_2.md §6). Every figure is computed from the snapshot or retained
// events; no estimates, no invented activity. Adapts between an *active* layout (live team, flow of work) and an
// *idle* layout (achievements, next priorities, actions).
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowRight, CheckCircle2, CircleAlert, FlaskConical, GitMerge, MessagesSquare, Network, Sparkles, Users } from "lucide-react";
import type { Bridge, HonestStatus } from "../api/bridge";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { describeEvent, groupActivity, type ActivityEntry } from "../activity/describe";
import { AgentMark, Mono, StatusBadge, Timestamp, relativeTime } from "../design/primitives";
import { STATE_ORDER, stateVisual, type UiState } from "../design/states";
import { PlanHoldBanner } from "../components/PlanHoldBanner";
import { isPlanHeld, PLAN_HELD_LABEL, planHolds } from "../plans/holds";
import type { OpStatus } from "../shell/status";
import { principalWorking } from "../shell/status";
import { startMissionNotice } from "../shell/status/HonestStatusBar";
import { criticalPath } from "./PlanView";
import { classifyTestReceipts, testReceipts } from "./quality";

export function stateCounts(tasks: TaskView[]): [UiState, number][] {
  const c = new Map<UiState, number>();
  for (const t of tasks) c.set(stateVisual(t.state).ui, (c.get(stateVisual(t.state).ui) ?? 0) + 1);
  return STATE_ORDER.filter((s) => c.has(s)).map((s) => [s, c.get(s)!]);
}

const TONE_OF: Record<UiState, string> = {
  active: "blue", waiting: "slate", blocked: "amber", reviewing: "violet", submitted: "cyan", correction: "amber",
  accepted: "emerald", integrated: "emerald", failed: "rose", cancelled: "faint", unknown: "faint",
};
const LABEL_OF = (s: UiState) => stateVisual(({ active: "RUNNING", waiting: "READY", blocked: "HOLD", reviewing: "REVIEWING",
  submitted: "WORKER_DONE", correction: "CONTINUE", accepted: "ACCEPTED", integrated: "MERGED", failed: "WORKER_FAILED",
  cancelled: "CANCELLED", unknown: "?" } as Record<UiState, string>)[s]).label;

const pl = (e: DccEvent) => (e.payload ?? {}) as Record<string, unknown>;
const isMerge = (e: DccEvent) => e.kind === "task.transition" && pl(e).to_state === "MERGED";

/** Events per bucket over the last `buckets * bucketMs`, newest bucket last. Pure; used for sparklines. */
export function histogram(events: DccEvent[], now: number, buckets: number, bucketMs: number, pred: (e: DccEvent) => boolean = () => true): number[] {
  const out = new Array(buckets).fill(0);
  const start = now - buckets * bucketMs;
  for (const e of events) {
    const t = Date.parse(e.observed_at_utc);
    if (Number.isNaN(t) || t < start || t > now || !pred(e)) continue;
    out[Math.min(buckets - 1, Math.floor((t - start) / bucketMs))] += 1;
  }
  return out;
}

export function Sparkline({ values, tone = "blue", height = 34, label }: { values: number[]; tone?: string; height?: number; label?: string }) {
  const w = 120, max = Math.max(1, ...values);
  const pts = values.map((v, i) => [values.length === 1 ? w : (i / (values.length - 1)) * w, height - 3 - (v / max) * (height - 8)]);
  const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  return (
    <svg className={`spark tone-${tone}`} viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" role="img" aria-label={label}>
      <path d={`${d} L${w} ${height} L0 ${height} Z`} className="spark-fill" />
      <path d={d} className="spark-line" />
    </svg>
  );
}

export function Donut({ parts, size = 132, center, sub }: { parts: { tone: string; n: number; label: string }[]; size?: number; center: string; sub: string }) {
  const r = 52, c = 2 * Math.PI * r, total = parts.reduce((a, p) => a + p.n, 0);
  let off = 0;
  return (
    <svg width={size} height={size} viewBox="0 0 132 132" className="donut" role="img"
         aria-label={parts.map((p) => `${p.label} ${p.n}`).join(", ") || "no tasks"}>
      <circle cx="66" cy="66" r={r} className="donut-track" />
      {total > 0 && parts.map((p) => {
        const len = (p.n / total) * c;
        const el = <circle key={p.label} cx="66" cy="66" r={r} className={`donut-seg tone-${p.tone}`}
                           strokeDasharray={`${Math.max(0, len - 2)} ${c}`} strokeDashoffset={-off} />;
        off += len;
        return el;
      })}
      <text x="66" y="64" textAnchor="middle" className="donut-center">{center}</text>
      <text x="66" y="83" textAnchor="middle" className="donut-sub">{sub}</text>
    </svg>
  );
}

function elapsed(iso: string | null | undefined, now: number): string | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

function useNow(ms: number) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(t); }, [ms]);
  return now;
}

const TITLE_MAX = 120;
const PROVENANCE_MAX = 200;

/** Cap untrusted display text so a long mission cannot stretch the hero; the ellipsis keeps the total at most `max`. */
function capText(text: string, max: number): string {
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1).trimEnd()}…`;
}

/**
 * D2: capitalise the first character only when it is a lowercase letter. An uppercase, digit or punctuation start
 * is preserved exactly, and nothing else in the title changes (including the length cap applied before this).
 */
function capitaliseTitle(title: string): string {
  const match = /^(\p{Ll})([\s\S]*)$/u.exec(title);
  return match ? match[1].toUpperCase() + match[2] : title;
}

/** Final display form of a derived title: capped, then first-letter capitalised when lowercase. */
function finishTitle(raw: string): string {
  return capitaliseTitle(capText(raw, TITLE_MAX));
}

const DAY_MS = 24 * 60 * 60_000;
const ATTENTION_REASON_MAX = 160;
/** localStorage key for attention items the owner hid here. Namespaced per project below. */
const DISMISS_KEY = "dcc.missionControl.dismissedAttention";

/** Read the owner's dismissed attention keys. Storage can be unavailable or hold corrupt data; then nothing is hidden. */
function loadDismissed(): Set<string> {
  try {
    const raw = localStorage.getItem(DISMISS_KEY);
    if (!raw) return new Set();
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Set();
    return new Set(parsed.filter((value): value is string => typeof value === "string"));
  } catch {
    return new Set();
  }
}

/** Remember a dismissed key. A refused or unavailable store is ignored: dismissing still hides it for this session. */
function saveDismissed(keys: Set<string>): void {
  try {
    localStorage.setItem(DISMISS_KEY, JSON.stringify([...keys]));
  } catch {
    // A view-only preference must never break the view.
  }
}

/** True only when the timestamp is valid and the item is more than 24 hours old. Unknown ages are never dismissible. */
function olderThanDay(iso: string | null | undefined, now: number): boolean {
  if (!iso) return false;
  const t = Date.parse(iso);
  return Number.isFinite(t) && now - t > DAY_MS;
}

interface AttentionItem {
  key: string;
  state: string;
  text: string;
  tone: string;
  /** When the item arose, when known; null means its age is unknown and it cannot be dismissed. */
  at: string | null;
}

/**
 * Short title for the Mission Control hero, derived only from the mission text (untrusted display data).
 * Delegated missions begin with a provenance preface ending in `):`; the title is what follows the last such
 * marker and the preface becomes the provenance. Otherwise the first Markdown ATX heading in the text wins, and as
 * a fallback the first sentence of the first non-empty line. Returns an empty title when there is nothing to show,
 * so the caller can use its default. Pure, exported for tests.
 */
export function missionTitle(text: string): { title: string; provenance: string | null } {
  const lines = (text ?? "").split(/\r?\n/);
  const first = lines.find((line) => line.trim().length > 0)?.trim() ?? "";
  if (!first) return { title: "", provenance: null };

  const cut = first.lastIndexOf("):");
  if (cut >= 0) {
    const provenance = first.slice(0, cut + 1).trim();
    return {
      title: finishTitle(first.slice(cut + 2).trim()),
      provenance: provenance ? capText(provenance, PROVENANCE_MAX) : null,
    };
  }

  for (const line of lines) {
    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
    if (heading) return { title: finishTitle(heading[2].replace(/\s+#+\s*$/, "").trim()), provenance: null };
  }

  const sentence = first.match(/^[\s\S]*?[.!?](?=\s|$)/)?.[0] ?? first;
  return { title: finishTitle(sentence.trim()), provenance: null };
}

/** Headline of the latest owner mission, split into a short title and the delegated-provenance preface (if any). */
function useMissionHeadline(bridge: Bridge, projectId: string, mission: DccEvent | undefined) {
  const [headline, setHeadline] = useState<{ title: string; provenance: string | null } | null>(null);
  useEffect(() => {
    setHeadline(null);
    if (!mission) return;
    let alive = true;
    const take = (text: string | null | undefined) => {
      if (!alive || !text) return;
      const parsed = missionTitle(text);
      setHeadline(parsed.title ? parsed : null);
    };
    // The owner's text lives with the conversation (owner message file); event content is the fallback.
    bridge.conversation(projectId, mission.seq - 1)
      .then((p) => {
        const item = p.items.find((i) => i.seq === mission.seq);
        if (item?.content) take(item.content);
        else if (mission.has_content) return bridge.content(projectId, mission.seq).then((c) => take(c?.text));
      })
      .catch(() => undefined);
    return () => { alive = false; };
  }, [bridge, projectId, mission?.seq]); // eslint-disable-line react-hooks/exhaustive-deps
  return headline;
}

export function MissionControl({ snapshot, events, liveSeqs, onOpen, bridge, projectId, status, onOpenOps, honest }: {
  snapshot: Snapshot; events: DccEvent[]; liveSeqs: Set<number>;
  onOpen: (view: "principal" | "plan" | "runs" | "activity" | "team" | "quality") => void;
  bridge?: Bridge; projectId?: string; status?: OpStatus; onOpenOps?: () => void;
  honest?: HonestStatus | null;
}) {
  const now = useNow(5000);
  const [dismissed, setDismissed] = useState<Set<string>>(() => loadDismissed());
  const [startConfirming, setStartConfirming] = useState(false);
  const startNotice = honest ? startMissionNotice(honest) : null;
  useEffect(() => { setStartConfirming(false); }, [honest?.state, honest?.start_mission.state, honest?.start_mission.text]);
  const tasks = snapshot.tasks;
  const counts = useMemo(() => stateCounts(tasks), [tasks]);
  const path = useMemo(() => criticalPath(tasks), [tasks]);
  const planHoldState = useMemo(() => planHolds(events, tasks), [events, tasks]);
  const running = tasks.filter((t) => t.state === "RUNNING");
  const pWorking = principalWorking(snapshot);
  const active = status ? status.active : running.length > 0 || pWorking;
  const lastPrincipal = useMemo(() => [...events].reverse().find((e) => e.actor_role === "principal"), [events]);
  const missions = useMemo(() => events.filter((e) => e.kind === "owner.instruction"), [events]);
  const mission = useMemo(() => [...missions].reverse().find((e) => pl(e).mode !== "message") ?? missions[missions.length - 1], [missions]);
  const headline = useMissionHeadline(bridge ?? NULL_BRIDGE, projectId ?? snapshot.project_id, bridge ? mission : undefined);
  const merges = useMemo(() => events.filter(isMerge), [events]);
  const mergedTotal = tasks.filter((t) => t.state === "MERGED").length;
  // The shared classification (D3): unknown receipts are their own count, never passing, and failed receipts are
  // attention items (D4).
  const receiptCounts = useMemo(() => classifyTestReceipts(events), [events]);
  const activations = useMemo(() => events.filter((e) => e.kind === "session.started" && e.actor_role === "principal").length, [events]);
  const sparkMerges = useMemo(() => histogram(events, now, 12, 2 * 3600_000, isMerge), [events, now]);
  const sparkActivity = useMemo(() => histogram(events, now, 24, 5 * 60_000), [events, now]);
  // The newest failed receipt fixes the age of the receipt attention item. Unknown or invalid times stay unknown.
  const failedReceiptAt = useMemo(
    () => testReceipts(events).rows.find((r) => r.result === "failed")?.at ?? null,
    [events],
  );
  // When each task entered a failed/blocked state, from the retained events (newest seq wins). Used only for age.
  const taskProblemAt = useMemo(() => {
    const m = new Map<string, { at: string; seq: number }>();
    for (const e of events) {
      if (!e.task_id) continue;
      const to = e.kind === "task.transition" ? pl(e).to_state : undefined;
      const problem = e.kind === "provider_out_of_credit"
        || (typeof to === "string" && ["blocked", "failed"].includes(stateVisual(to).ui));
      if (!problem) continue;
      const prev = m.get(e.task_id);
      if (!prev || e.seq >= prev.seq) m.set(e.task_id, { at: e.observed_at_utc, seq: e.seq });
    }
    return m;
  }, [events]);
  // The plain-English reason a provider hold recorded (credit.py's message), when one is in the window.
  const holdReasonByTask = useMemo(() => {
    const m = new Map<string, { message: string; at: string; seq: number }>();
    for (const e of events) {
      if (e.kind !== "provider_out_of_credit" || !e.task_id) continue;
      const rawMessage = pl(e).message;
      const message = typeof rawMessage === "string" ? rawMessage.trim() : "";
      if (!message) continue;
      const prev = m.get(e.task_id);
      if (!prev || e.seq >= prev.seq) m.set(e.task_id, { message, at: e.observed_at_utc, seq: e.seq });
    }
    return m;
  }, [events]);
  const attention = useMemo<AttentionItem[]>(() => {
    const items: AttentionItem[] = [];
    if (receiptCounts.failed > 0) {
      items.push({
        key: "test-receipts", state: "WORKER_FAILED",
        text: `${receiptCounts.failed} failed test receipt${receiptCounts.failed === 1 ? "" : "s"}`,
        tone: "rose", at: failedReceiptAt,
      });
    }
    for (const t of tasks) {
      const ui = stateVisual(t.state).ui;
      if (ui === "failed") {
        items.push({
          key: t.id, state: t.state, text: `${t.id} failed — needs principal review`,
          tone: "rose", at: taskProblemAt.get(t.id)?.at ?? t.started ?? null,
        });
      } else if (ui === "blocked") {
        const planHeld = isPlanHeld(planHoldState, t.id);
        const reason = holdReasonByTask.get(t.id)?.message ?? null;
        const opened = planHeld
          ? planHoldState.open.find((hold) => hold.messageId === planHoldState.heldFor[t.id])?.openedUtc
          : undefined;
        const verb = t.state === "PARKED" ? "is paused" : "is on hold";
        items.push({
          key: t.id, state: t.state,
          text: planHeld
            ? `${t.id} is ${PLAN_HELD_LABEL}`
            : `${t.id} ${verb}${reason ? ` — ${capText(reason, ATTENTION_REASON_MAX)}` : ""}`,
          tone: "amber",
          at: opened || holdReasonByTask.get(t.id)?.at || taskProblemAt.get(t.id)?.at || t.started || null,
        });
      }
    }
    if (snapshot.auth_hold) {
      items.push({ key: "auth", state: "HOLD", text: `The principal cannot start right now: ${snapshot.auth_hold}`, tone: "rose", at: null });
    }
    if (snapshot.drift && snapshot.drift.length) {
      items.push({
        key: "drift", state: "HOLD", tone: "amber", at: null,
        text: `The task list and the event log disagree (${snapshot.drift.length} difference${snapshot.drift.length === 1 ? "" : "s"})`,
      });
    }
    return items;
  }, [receiptCounts.failed, failedReceiptAt, tasks, planHoldState, holdReasonByTask, taskProblemAt, snapshot.auth_hold, snapshot.drift]);
  // The dismissal key includes the item's age, so hiding one stale item never hides a later problem on the same task.
  const dismissedPrefix = `${snapshot.project_id}::`;
  const dismissalKey = (item: AttentionItem) => `${dismissedPrefix}${item.key}::${item.at ?? ""}`;
  const visibleAttention = attention.filter((item) => !dismissed.has(dismissalKey(item)));
  const hiddenAttention = attention.length - visibleAttention.length;
  const dismiss = (item: AttentionItem) => {
    setDismissed((prev) => {
      const next = new Set(prev);
      next.add(dismissalKey(item));
      saveDismissed(next);
      return next;
    });
  };
  const feed = useMemo(() => groupActivity(events.slice(-600), { includeLow: true, limit: 40 }).filter((x) => x.importance !== "low").slice(0, 12), [events]);
  const latestByTask = useMemo(() => {
    const m = new Map<string, DccEvent>();
    for (const e of events) if (e.task_id && e.actor_role === "worker") m.set(e.task_id, e);
    return m;
  }, [events]);
  const runByTask = useMemo(() => {
    const m = new Map<string, (typeof snapshot.runs)[number]>();
    for (const r of snapshot.runs) if (r.task_id && r.role !== "principal") m.set(r.task_id, r);
    return m;
  }, [snapshot.runs]);
  const autoPrincipal = snapshot.configured?.auto_architect;
  const maxWorkers = snapshot.configured?.max_workers;
  const donutParts = counts.map(([s, n]) => ({ tone: TONE_OF[s], n, label: LABEL_OF(s) }));
  const progress = tasks.length ? Math.round((mergedTotal / tasks.length) * 100) : null;
  const outstanding = tasks.filter((t) => !["integrated", "cancelled"].includes(stateVisual(t.state).ui)).length;
  const complete = tasks.length > 0 && outstanding === 0;
  // With no delivered mission, say what did happen: integrated work is not the same as "no mission delivered yet".
  const noMissionTitle = mergedTotal > 0
    ? `${mergedTotal} change${mergedTotal === 1 ? "" : "s"} integrated; no mission from you yet`
    : "No mission delivered yet";
  const recentWorkers = useMemo(() => snapshot.runs.filter((r) => r.role !== "principal" && r.ended_utc).slice(-6).reverse(), [snapshot.runs]);

  return (
    <div className={`mc2 ${active ? "is-active" : "is-idle"}`}>
      <PlanHoldBanner state={planHoldState} onOpenPrincipal={() => onOpen("principal")} />
      {/* Hero */}
      <section className="mc-hero2" aria-label="Mission">
        <div className="hero-main">
          <div className="eyebrow-row">
            <span className={`eyebrow ${complete ? "eyebrow-done" : ""}`}>{!mission ? "Mission" : complete ? "Mission complete" : pl(mission).mode === "message" ? "Latest instruction" : "Current mission"}</span>
            {mission && <span className="muted small">delivered <Timestamp iso={mission.observed_at_utc} /></span>}
          </div>
          <h2 className="hero-title">{headline?.title ?? (!mission ? noMissionTitle : complete ? "Owner mission delivered and integrated" : "Owner mission in progress")}</h2>
          {headline?.provenance && <p className="muted small">{headline.provenance}</p>}
          <p className="hero-sub">{mission
            ? <>{tasks.length} task{tasks.length === 1 ? "" : "s"} planned · {mergedTotal} integrated{outstanding ? ` · ${outstanding} outstanding` : " · nothing outstanding"}</>
            : "Send a mission from the Principal workspace — the principal plans it and the team builds it."}</p>
          {tasks.length > 0 && (
            <div className="hero-progress" role="img" aria-label={`Tasks by state: ${donutParts.map((p) => `${p.label} ${p.n}`).join(", ")}`}>
              {counts.map(([s, n]) => <span key={s} className={`seg tone-${TONE_OF[s]}`} style={{ flexGrow: n }} title={`${LABEL_OF(s)}: ${n}`} />)}
            </div>
          )}
          <div className="hero-actions">
            <div className="hero-start-wrap" style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
              <button
                className="btn primary"
                onClick={() => {
                  if (startNotice?.confirm) { setStartConfirming(true); return; }
                  onOpen("principal");
                }}
              >
                <MessagesSquare size={14} aria-hidden /> {startNotice ? startNotice.label : mission ? "Talk to the principal" : "Start a mission"}
              </button>
              {honest?.start_mission.state === "queue" && (
                <span className="hero-start-note muted small">{honest.start_mission.text}</span>
              )}
            </div>
            <button className="btn" onClick={() => onOpen("plan")}><Network size={14} aria-hidden /> Open plan</button>
            <button className="btn ghost" onClick={() => onOpen("team")}><Users size={14} aria-hidden /> Team</button>
          </div>
          {startConfirming && startNotice?.confirm && (
            <div className="confirm" role="alertdialog" aria-label="Confirm starting a mission">
              <p>{startNotice.confirm}</p>
              <button
                className="btn primary"
                autoFocus
                onClick={() => { setStartConfirming(false); onOpen("principal"); }}
              >
                Confirm start
              </button>
              <button className="btn ghost" onClick={() => setStartConfirming(false)}>Cancel</button>
            </div>
          )}
        </div>
        <div className="hero-orb-wrap">
          <button className={`hero-orb tone-${status?.tone ?? (active ? "blue" : "emerald")} ${active ? "pulsing" : ""}`} onClick={onOpenOps}
                  aria-label={`Operational status: ${status?.label ?? (active ? "active" : "idle")}`}>
            <span className="orb-ring r1" aria-hidden /><span className="orb-ring r2" aria-hidden />
            <span className="orb-core">
              <span className="orb-num">{running.length}</span>
              <span className="orb-cap">{running.length === 1 ? "worker" : "workers"}</span>
            </span>
          </button>
          <div className="orb-label">{status?.label ?? (active ? "Active" : "Idle")}</div>
          <div className="orb-detail muted">{status?.detail ?? ""}</div>
        </div>
      </section>

      {/* KPI row */}
      <section className="kpis" aria-label="Key metrics">
        <Kpi icon={<Users size={15} aria-hidden />} tone="blue" label="Active workers" value={String(running.length)}
             suffix={maxWorkers != null ? `/ ${maxWorkers}` : undefined}
             sub={pWorking ? "principal also working" : running.length ? "principal idle until handback" : "no worker running"}>
          {maxWorkers != null && maxWorkers > 0 && (
            <div className="slots" aria-hidden>{Array.from({ length: maxWorkers }, (_, i) => <span key={i} className={i < running.length ? "on" : ""} />)}</div>
          )}
        </Kpi>
        <Kpi icon={<GitMerge size={15} aria-hidden />} tone="emerald" label="Integrated" value={String(mergedTotal)}
             suffix={tasks.length ? `/ ${tasks.length}` : undefined}
             sub={merges.length ? <>last <Timestamp iso={merges[merges.length - 1].observed_at_utc} /></> : "no integration recorded"}>
          <Sparkline values={sparkMerges} tone="emerald" label="Integrations per 2 hours, last 24 hours" />
        </Kpi>
        <Kpi icon={<CircleAlert size={15} aria-hidden />} tone={attention.length ? "rose" : "slate"} label="Attention items" value={String(attention.length)}
             sub={visibleAttention.length
               ? visibleAttention[0].text
               : hiddenAttention
                 ? `${hiddenAttention} older item${hiddenAttention === 1 ? "" : "s"} hidden here`
                 : "no failures, holds or drift"} />
        <Kpi icon={<FlaskConical size={15} aria-hidden />} tone={receiptCounts.failed ? "amber" : "cyan"} label="Test receipts" value={String(receiptCounts.total)}
             sub={receiptCounts.total
               ? `${receiptCounts.passed} passed · ${receiptCounts.failed} failed · ${receiptCounts.unknown} unknown`
               : "no test receipts yet"} />
        <Kpi icon={<Sparkles size={15} aria-hidden />} tone="violet" label="Principal activations" value={String(activations)}
             sub={lastPrincipal ? <>last active <Timestamp iso={lastPrincipal.observed_at_utc} /></> : "no principal activity"}>
          <Sparkline values={sparkActivity} tone="violet" label="All events per 5 minutes, last 2 hours" />
        </Kpi>
      </section>

      <div className="mc-body">
        <div className="mc-left">
          {/* Live team */}
          <section className="card team-card" aria-label="Team">
            <header className="card-head">
              <div><h3 className="card-title">{active ? "Live team" : "Team"}</h3>
                <div className="card-sub">{active ? "Agents working right now, from live events" : honest ? honest.headline : "Everyone is idle — ready for the next mission"}</div></div>
              <button className="btn ghost" onClick={() => onOpen("team")}>Open team <ArrowRight size={13} aria-hidden /></button>
            </header>
            <div className={`agents ${running.length ? "" : "agents-compact"}`}>
              <div className={`agent-card role-principal ${pWorking ? "is-working" : ""}`}>
                <div className="agent-top">
                  <AgentMark role="principal" size={36} />
                  <div className="agent-id"><div className="agent-name">Principal engineer</div>
                    <div className="agent-model">{lastPrincipal?.model ? <Mono>{lastPrincipal.model}</Mono> : <span className="muted">model observed on next activation</span>}</div></div>
                  <span className={`state-chip ${pWorking ? "tone-violet live" : snapshot.supervisor.running ? "tone-slate" : "tone-amber"}`}>
                    {pWorking ? "Working" : snapshot.supervisor.running ? "Idle" : "Offline"}</span>
                </div>
                <div className="agent-doing">{pWorking ? "Planning, reviewing or integrating"
                  : !snapshot.supervisor.running ? "supervisor not running"
                    : autoPrincipal === false
                      ? "The principal only works when you ask it to here — automatic activation is off for this project (Settings → Runtime)"
                      : autoPrincipal === true ? "idle — woken by handbacks and owner messages" : "idle"}</div>
                <div className="agent-foot muted">{lastPrincipal ? <>last activity <Timestamp iso={lastPrincipal.observed_at_utc} /></> : "no activity"}</div>
              </div>
              {running.map((t) => {
                const last = latestByTask.get(t.id);
                const run = runByTask.get(t.id);
                const d = last ? describeEvent(last) : null;
                const el = elapsed(run?.started_utc ?? t.started, now);
                return (
                  <div className="agent-card role-worker is-working" key={t.id}>
                    <div className="agent-top">
                      <AgentMark role="worker" id={t.id} size={36} />
                      <div className="agent-id"><div className="agent-name">Worker {t.id}</div>
                        <div className="agent-model"><Mono>{run?.model ?? t.model ?? snapshot.configured?.worker_model ?? "model unknown"}</Mono></div></div>
                      <span className="state-chip tone-blue live">Building</span>
                    </div>
                    <div className="agent-task"><span className="muted">on</span> <Mono>{t.branch ?? t.id}</Mono>{t.attempts > 1 ? <span className="muted"> · attempt {t.attempts}</span> : null}</div>
                    <div className="agent-doing" title={last?.kind}>{d ? d.title : "starting…"}</div>
                    <div className="agent-foot"><span className="muted">{el ? `${el} elapsed` : "start time unknown"}</span>
                      {last && <span className="muted"><Timestamp iso={last.observed_at_utc} /></span>}</div>
                    <div className="agent-bar" aria-hidden><span /></div>
                  </div>
                );
              })}
              {!running.length && (
                <div className="roster">
                  <div className="roster-head"><span>Recent workers</span><span className="muted">{snapshot.runs.filter((r) => r.role !== "principal").length} runs recorded</span></div>
                  {recentWorkers.length ? recentWorkers.map((r) => {
                    const ok = r.exit_code === 0 || r.exit_code == null;
                    return (
                      <div className="roster-row" key={r.run_id}>
                        <AgentMark role="worker" id={r.task_id} size={24} />
                        <span className="roster-main"><span className="roster-name">Worker {r.task_id ?? "?"}</span>
                          <Mono>{r.model ?? "model unknown"}</Mono></span>
                        <span className={`state-chip tone-${ok ? "emerald" : "rose"}`}>{ok ? "handed back" : `exit ${r.exit_code}`}</span>
                        <Timestamp iso={r.ended_utc} />
                      </div>
                    );
                  }) : <div className="muted small">No worker has run yet.{snapshot.supervisor.running ? honest ? " Dispatch starts when the plan has tasks to run." : " Dispatch starts when the plan has ready tasks." : ""}</div>}
                </div>
              )}
            </div>
          </section>

          {/* Activity / achievements */}
          <section className="card feed-card" aria-label="Live activity">
            <header className="card-head">
              <div><h3 className="card-title">{active ? "What's happening" : "Recent achievements"}</h3>
                <div className="card-sub">{active ? "Meaningful events in plain language; low-level steps grouped" : "Integrations, reviews and test evidence"}</div></div>
              <button className="btn ghost" onClick={() => onOpen("activity")}>All activity <ArrowRight size={13} aria-hidden /></button>
            </header>
            {active || !merges.length
              ? <Feed entries={feed} liveSeqs={liveSeqs} />
              : <Achievements merges={merges.slice(-8).reverse()} tasks={tasks} />}
          </section>
        </div>

        <aside className="mc-right">
          <section className="card attn-card" aria-label="Needs attention">
            <header className="card-head"><h3 className="card-title">Needs attention</h3>
              {attention.length > 0 && <span className="count-chip tone-rose">{attention.length}</span>}</header>
            {attention.length ? (
              <ul className="attn2">
                {visibleAttention.map((a) => (
                  <li key={a.key} className={`tone-${a.tone}`}>
                    <StatusBadge state={a.state} compact /> <span>{a.text}</span>
                    {olderThanDay(a.at, now) && (
                      <button type="button" className="btn ghost" aria-label={`Dismiss ${a.text}`} onClick={() => dismiss(a)}>
                        Dismiss
                      </button>
                    )}
                  </li>
                ))}
                {hiddenAttention > 0 && (
                  <li className="tone-slate"><span className="muted small">
                    {hiddenAttention} older item{hiddenAttention === 1 ? "" : "s"} hidden here. Nothing changed in NEXUS.
                  </span></li>
                )}
              </ul>
            ) : (
              <div className="all-clear"><CheckCircle2 size={18} aria-hidden /><div><div className="all-clear-title">Nothing needs you</div>
                <div className="muted small">No failures, holds or drift.</div></div></div>
            )}
          </section>

          <section className="card" aria-label="Work by state">
            <header className="card-head"><h3 className="card-title">Work by state</h3>
              <button className="btn ghost" onClick={() => onOpen("plan")}>Plan <ArrowRight size={13} aria-hidden /></button></header>
            <div className="donut-row">
              <Donut parts={donutParts} center={progress !== null ? `${progress}%` : "—"} sub="integrated" />
              <ul className="legend">{donutParts.map((p) => (
                <li key={p.label}><span className={`legend-dot tone-${p.tone}`} aria-hidden />{p.label}<b>{p.n}</b></li>))}
                {!donutParts.length && <li className="muted">no tasks</li>}</ul>
            </div>
          </section>

          <section className="card" aria-label="Critical path">
            <header className="card-head"><div><h3 className="card-title">Next priorities</h3><div className="card-sub">Critical path of outstanding work</div></div></header>
            {path.length ? (
              <ol className="stepper">
                {path.slice(0, 7).map((id) => { const t = tasks.find((x) => x.id === id); const v = stateVisual(t?.state); return (
                  <li key={id} className={`tone-${v.tone}`}><span className="step-dot" aria-hidden />
                    <span className="step-main"><Mono>{id}</Mono> <span className="muted">{t?.branch}</span></span>
                    <StatusBadge state={t?.state} /></li>); })}
                {path.length > 7 && <li className="muted step-more">+{path.length - 7} more</li>}
              </ol>
            ) : <div className="all-clear"><CheckCircle2 size={18} aria-hidden /><div><div className="all-clear-title">Nothing outstanding</div>
                  <div className="muted small">Every task is integrated or there are no tasks.</div></div></div>}
          </section>

          {active && merges.length > 0 && (
            <section className="card" aria-label="Integrated">
              <header className="card-head"><h3 className="card-title">Recently integrated</h3></header>
              <ul className="merged2">{merges.slice(-5).reverse().map((e) => (
                <li key={e.seq}><GitMerge size={14} aria-hidden className="ok" /> <Mono>{e.task_id}</Mono> <Timestamp iso={e.observed_at_utc} /></li>))}</ul>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

const NULL_BRIDGE = { content: async () => null, conversation: async () => ({ items: [], next_after: 0, messages: [] }) } as unknown as Bridge;

function Kpi({ icon, tone, label, value, suffix, sub, children }: {
  icon: ReactNode; tone: string; label: string; value: string; suffix?: string; sub: ReactNode; children?: ReactNode;
}) {
  return (
    <div className={`kpi tone-${tone}`}>
      <div className="kpi-head"><span className="kpi-icon">{icon}</span><span className="kpi-label">{label}</span></div>
      <div className="kpi-value">{value}{suffix && <span className="kpi-suffix">{suffix}</span>}</div>
      <div className="kpi-sub">{sub}</div>
      {children && <div className="kpi-viz">{children}</div>}
    </div>
  );
}

function Feed({ entries, liveSeqs }: { entries: ActivityEntry[]; liveSeqs: Set<number> }) {
  const [open, setOpen] = useState<string | null>(null);
  if (!entries.length) return <div className="feed-empty muted">No meaningful events yet.</div>;
  return (
    <ol className="feed">
      {entries.map((x) => (
        <li key={x.key} className={`feed-item tone-${x.tone} ${x.raw.some((e) => liveSeqs.has(e.seq)) ? "signal" : ""}`}>
          <span className="feed-rail" aria-hidden><span className="feed-node" /></span>
          <AgentMark role={x.actorRole} id={x.raw[0]?.task_id} size={22} />
          <div className="feed-main">
            <button className="feed-title" onClick={() => setOpen(open === x.key ? null : x.key)} aria-expanded={open === x.key}>{x.title}</button>
            {x.detail && <div className="feed-detail">{x.detail}</div>}
            {open === x.key && (
              <div className="feed-raw">{x.raw.map((e) => <div key={e.seq}><Mono>#{e.seq} {e.kind}</Mono> <span className="muted">{e.provenance.replace("_", " ")}</span></div>)}</div>
            )}
          </div>
          <span className="feed-time" title={x.at}>{relativeTime(x.at) ?? ""}</span>
        </li>
      ))}
    </ol>
  );
}

function Achievements({ merges, tasks }: { merges: DccEvent[]; tasks: TaskView[] }) {
  return (
    <ol className="achievements">
      {merges.map((e) => {
        const t = tasks.find((x) => x.id === e.task_id);
        return (
          <li key={e.seq}>
            <span className="ach-icon" aria-hidden><GitMerge size={14} /></span>
            <div className="ach-main"><div className="ach-title">{e.task_id} integrated</div>
              <div className="muted small">{t?.branch ? <Mono>{t.branch}</Mono> : null}{t && t.attempts > 1 ? ` · ${t.attempts} attempts` : ""}</div></div>
            <Timestamp iso={e.observed_at_utc} />
          </li>
        );
      })}
    </ol>
  );
}
