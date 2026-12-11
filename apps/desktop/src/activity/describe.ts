// Signal 2 activity language (docs/design/SIGNAL_2.md §5): human-readable engineering statements derived from real
// events, with the raw events always attached. Pure; no invented activity.
import type { DccEvent } from "../api/types";
import { humanizeKind } from "../shell/humanize";

export type Importance = "high" | "normal" | "low";
export type Tone = "blue" | "violet" | "emerald" | "amber" | "rose" | "cyan" | "slate" | "faint";

export interface Described {
  title: string;
  detail?: string;
  tone: Tone;
  importance: Importance;
  actorRole: string;
  actorId: string | null;
}

export interface ActivityEntry extends Described {
  key: string;
  at: string;
  seq: number;
  count: number;
  raw: DccEvent[];
}

const p = (e: DccEvent) => (e.payload ?? {}) as Record<string, unknown>;
const str = (v: unknown) => (typeof v === "string" ? v : v == null ? "" : String(v));

function who(e: DccEvent): string {
  if (e.actor_role === "principal") return "Principal";
  if (e.actor_role === "owner") return "Owner";
  if (e.actor_role === "worker" && e.task_id) return `Worker ${e.task_id}`;
  if (e.actor_role === "supervisor") return "Supervisor";
  return e.actor_role || "System";
}

export function describeEvent(e: DccEvent): Described {
  const base = { actorRole: e.actor_role, actorId: e.task_id ?? e.run_id };
  const t = e.task_id ?? "";
  const pl = p(e);
  switch (e.kind) {
    case "task.created":
      return { ...base, title: `Task ${t} planned`, tone: "slate", importance: "normal" };
    case "task.dispatched":
      return { ...base, actorRole: "worker", title: `Assignment ${t} dispatched to a worker`,
               detail: pl.attempt && Number(pl.attempt) > 1 ? `attempt ${pl.attempt}` : undefined, tone: "blue", importance: "high" };
    case "task.transition": {
      const to = str(pl.to_state), from = str(pl.from_state);
      if (to === "WORKER_DONE") return { ...base, actorRole: "worker", title: `Worker ${t} handed back its work`, tone: "cyan", importance: "high" };
      if (to === "CONTINUE" && from !== "RETRY_WAIT") return { ...base, actorRole: "principal", title: `Principal requested a correction on ${t}`, tone: "amber", importance: "high" };
      if (to === "MERGED") return { ...base, actorRole: "principal", title: `${t} integrated`, tone: "emerald", importance: "high" };
      if (to === "ACCEPTED") return { ...base, actorRole: "principal", title: `${t} accepted in review`, tone: "emerald", importance: "high" };
      if (to === "REVIEWING") return { ...base, actorRole: "principal", title: `Principal reviewing ${t}`, tone: "violet", importance: "high" };
      if (to === "CANCELLED") return { ...base, title: `${t} cancelled`, tone: "faint", importance: "high" };
      if (/FAILED|STOPPED/.test(to)) return { ...base, title: `${t} failed (${to.toLowerCase().replace("_", " ")})`, tone: "rose", importance: "high" };
      if (to === "HOLD" || to === "PARKED") return { ...base, title: `${t} ${to === "HOLD" ? "put on hold" : "parked"}`, tone: "amber", importance: "high" };
      return { ...base, title: `${t}: ${from.toLowerCase()} → ${to.toLowerCase()}`, tone: "slate", importance: "low" };
    }
    case "run.ended": {
      const code = pl.exit_code;
      return code === 0 || code == null
        ? { ...base, title: `${who(e)} run ended`, tone: "slate", importance: "low" }
        : { ...base, title: `${who(e)} run ended with exit ${code}`, tone: "amber", importance: "normal" };
    }
    case "session.started":
      return e.actor_role === "principal"
        ? { ...base, title: "Principal started working", detail: e.model ?? undefined, tone: "violet", importance: "high" }
        : { ...base, title: `${who(e)} started`, detail: e.model ?? undefined, tone: "blue", importance: "normal" };
    case "session.ended":
      return e.actor_role === "principal"
        ? { ...base, title: "Principal finished an activation", detail: pl.num_turns != null ? `${pl.num_turns} turns` : undefined, tone: "violet", importance: "normal" }
        : { ...base, title: `${who(e)} session ended`, tone: "slate", importance: "low" };
    case "message.final":
      return e.actor_role === "principal"
        ? { ...base, title: "Principal wrote a message", tone: "violet", importance: "normal" }
        : { ...base, title: `${who(e)} reported progress`, tone: "slate", importance: "low" };
    case "test.result": {
      const failed = Number(pl.failed ?? 0), passed = pl.passed;
      const counts = passed != null ? `${passed} passed${failed ? `, ${failed} failed` : ""}` : `exit ${str(pl.exit_code)}`;
      return { ...base, title: `Tests ${failed || (pl.exit_code && pl.exit_code !== 0) ? "failed" : "passed"}${t ? ` on ${t}` : ""}`,
               detail: `${counts} · ${e.provenance === "principal_verified" ? "verified by the principal" : "reported by the worker"}`,
               tone: failed ? "rose" : "emerald", importance: "high" };
    }
    case "owner.instruction":
      return { ...base, title: `Owner sent a ${str(pl.mode) === "message" ? "message" : "mission"}`, tone: "amber", importance: "high" };
    case "message.delivery": {
      const st = str(pl.state);
      return { ...base, title: st === "answered" ? "Principal answered the owner" : st === "delivered" ? "Message delivered to the principal" : `Message ${st}`,
               tone: st === "failed" ? "rose" : "amber", importance: st === "failed" ? "high" : "normal" };
    }
    case "command.state": {
      const st = str(pl.state), kind = str(pl.kind).replace(/_/g, " ");
      if (st === "executing" || st === "accepted") return { ...base, title: `Owner command ${kind} ${st}`, tone: "slate", importance: "low" };
      return { ...base, title: `Owner command ${kind} ${st}`, tone: st === "succeeded" ? "amber" : "rose", importance: st === "succeeded" ? "normal" : "high" };
    }
    case "cancel.state": {
      const st = str(pl.state);
      return { ...base, title: st === "locally_terminated" ? `${t || "Run"} terminated by DCC` : `Cancellation ${st.replace("_", " ")}${t ? ` (${t})` : ""}`,
               detail: str(pl.remote) || undefined, tone: st === "unresolved" ? "amber" : "faint", importance: "high" };
    }
    case "error.provider": case "error.supervisor":
      return { ...base, title: `${e.kind === "error.provider" ? "Provider" : "Supervisor"} error: ${str(pl.category) || "unknown"}`, tone: "rose", importance: "high" };
    case "integrity.drift":
      return { ...base, title: "State drift detected", detail: `${str(pl.count)} differences`, tone: "amber", importance: "high" };
    case "tool.started": case "tool.completed": case "tool.progress": case "usage.observed": case "step.completed":
    case "reasoning.observed": case "resource.observed": case "provider.unknown": case "provider.malformed":
      return { ...base, title: `${who(e)}: ${humanizeKind(e.kind)}`, tone: "slate", importance: str(pl.status) === "error" ? "normal" : "low" };
  }
  if (e.kind.startsWith("legacy.")) {
    const k = e.kind.slice(7);
    if (k === "supervisor_started" || k === "supervisor_stopped") return { ...base, title: k === "supervisor_started" ? "Supervisor started" : "Supervisor stopped", tone: "slate", importance: "normal" };
    if (/(failed|mismatch|stalled|error)/.test(k)) return { ...base, title: humanizeKind(k), tone: "rose", importance: "high" };
    if (k === "registry_migrated" || k === "global_cap_wait" || k === "scope_wait") return { ...base, title: humanizeKind(k), tone: "amber", importance: "normal" };
    return { ...base, title: humanizeKind(k), tone: "slate", importance: "low" }; // duplicates of contract events
  }
  return { ...base, title: humanizeKind(e.kind), tone: "slate", importance: "normal" };
}

/** A deploy restarts the supervisor and the local API inside a short window (audit #12). Its stop/start events are
 *  one owner-facing fact, not four rows of noise. */
const RESTART_WINDOW_MS = 2 * 60 * 1000;

interface RestartMark { service: "supervisor" | "api"; start: boolean }

/** Classify a lifecycle kind as a supervisor/API start or stop; anything else is not part of a restart burst. */
function restartMark(kind: string): RestartMark | null {
  const m = /^(?:legacy\.)?(supervisor|keeper|api)[._](started|stopped|start|stop)$/.exec(kind.toLowerCase());
  if (!m) return null;
  const service = m[1] === "api" ? "api" : "supervisor";
  return { service, start: m[2] === "started" || m[2] === "start" };
}

function isRestartBurst(run: DccEvent[]): boolean {
  if (run.length < 2) return false;
  const marks = run.map((e) => restartMark(e.kind));
  if (marks.some((m) => m === null)) return false;
  return marks.some((m) => !m!.start) && marks.some((m) => m!.start);
}

function describeRestartBurst(run: DccEvent[]): Described {
  const services = [...new Set(run.map((e) => restartMark(e.kind)!.service))];
  const names = services.map((s) => (s === "api" ? "the local API" : "the supervisor"));
  const detail = names.length === 2 ? names.join(" and ") : names.join(", ");
  return {
    title: `NEXUS was updated and restarted (${services.length} ${services.length === 1 ? "service" : "services"})`,
    detail,
    tone: "slate",
    importance: "normal",
    actorRole: "supervisor",
    actorId: null,
  };
}

/** Newest-first activity entries. Consecutive low-importance events of the same actor collapse into one entry;
 *  high/normal events are always individual, except a supervisor/API stop+start burst within two minutes (a deploy),
 *  which becomes one expandable entry. `includeLow=false` drops collapsed noise groups entirely. */
export function groupActivity(events: DccEvent[], opts: { includeLow?: boolean; limit?: number } = {}): ActivityEntry[] {
  const { includeLow = true, limit = 200 } = opts;
  const out: ActivityEntry[] = [];

  const pushOne = (e: DccEvent) => {
    const d = describeEvent(e);
    const actorKey = `${d.actorRole}:${e.run_id ?? e.task_id ?? ""}`;
    const last = out[out.length - 1];
    if (d.importance === "low" && last && last.importance === "low" && last.key.startsWith(actorKey + "#")) {
      last.count += 1; last.raw.push(e); last.at = e.observed_at_utc; last.seq = e.seq;
      last.title = `${who(e)} worked through ${last.count} steps`;
      return;
    }
    out.push({ ...d, key: `${actorKey}#${e.seq}`, at: e.observed_at_utc, seq: e.seq, count: 1, raw: [e] });
  };

  let run: DccEvent[] = [];
  const flush = () => {
    if (!run.length) return;
    if (isRestartBurst(run)) {
      const first = run[0], last = run[run.length - 1];
      out.push({
        ...describeRestartBurst(run),
        key: `restart#${first.seq}-${last.seq}`,
        at: last.observed_at_utc, seq: last.seq, count: run.length, raw: run,
      });
    } else {
      for (const e of run) pushOne(e);
    }
    run = [];
  };

  for (const e of events) {
    if (restartMark(e.kind)) {
      if (run.length) {
        const gap = Date.parse(e.observed_at_utc) - Date.parse(run[run.length - 1].observed_at_utc);
        const span = Date.parse(e.observed_at_utc) - Date.parse(run[0].observed_at_utc);
        // A gap or an overall span beyond the window is a different deploy (or an isolated restart).
        if (!Number.isFinite(gap) || !Number.isFinite(span) || gap > RESTART_WINDOW_MS || span > RESTART_WINDOW_MS) flush();
      }
      run.push(e);
      continue;
    }
    flush();
    pushOne(e);
  }
  flush();

  const filtered = includeLow ? out : out.filter((x) => x.importance !== "low");
  return filtered.slice(-limit).reverse();
}
