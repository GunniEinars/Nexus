// Project home (mission R2, task R2-B). Everything shown comes from the snapshot and recent events; "unknown" is
// shown rather than guessed. The emergency stop is reachable in one tap here: press and hold for one second (B9),
// with a visible progress fill and no extra dialog, then exactly one `emergency_stop` command.
import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, ChevronRight, GitMerge, Users } from "lucide-react";
import type { ConversationPage, DccEvent, Snapshot, TaskView } from "../api/types";
import { stateVisual } from "../design/states";
import { operationalStatus } from "../shell/status";
import {
  BottomNav, ErrorNotice, HoldButton, Loading, MobileSurface, ScreenHeader,
  projectPath, type MobileClientLike, type NavTarget,
} from "./shared";

// D5: the desktop Mission Control runs on the last MAX_EVENTS (10,000) retained events; the mobile home used to look
// at only the last 200, so a mission delivered earlier than that window read as "No active mission". Mirror the
// desktop retention bound and page the events route (which has no `next_after`) forward to the newest event.
const EVENT_HISTORY = 10_000;
const EVENTS_PAGE = 1_000;

const isMerge = (event: DccEvent) =>
  event.kind === "task.transition" && (event.payload as Record<string, unknown> | undefined)?.to_state === "MERGED";

const payloadOf = (event: DccEvent) => (event.payload ?? {}) as Record<string, unknown>;

/**
 * Which owner instruction is the current mission. This mirrors the mission selection in
 * `views/MissionControl.tsx` (`[...missions].reverse().find(e => mode !== "message")`), deliberately without its
 * "latest instruction" fallback: a message-mode instruction alone is chat, not a mission. Re-implemented here
 * because the mobile bundle must not import desktop views.
 */
export function currentMission(events: DccEvent[]): DccEvent | undefined {
  for (let i = events.length - 1; i >= 0; i--) {
    const event = events[i];
    if (event.kind === "owner.instruction" && payloadOf(event).mode !== "message") return event;
  }
  return undefined;
}

const TITLE_MAX = 120;

/** Cap untrusted display text; the ellipsis keeps the total at most `max` (same bound as desktop). */
function capText(text: string, max: number): string {
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1).trimEnd()}…`;
}

/**
 * Short mission title derived only from the mission text. This is the same rule as the exported `missionTitle` in
 * `views/MissionControl.tsx` (delegated provenance preface after the last `):`, else the first Markdown heading,
 * else the first sentence), re-implemented locally because the mobile bundle must not import desktop views.
 */
export function missionTitle(text: string): { title: string; provenance: string | null } {
  const lines = (text ?? "").split(/\r?\n/);
  const first = lines.find((line) => line.trim().length > 0)?.trim() ?? "";
  if (!first) return { title: "", provenance: null };

  const cut = first.lastIndexOf("):");
  if (cut >= 0) {
    const provenance = first.slice(0, cut + 1).trim();
    return {
      title: capText(first.slice(cut + 2).trim(), TITLE_MAX),
      provenance: provenance || null,
    };
  }

  for (const line of lines) {
    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
    if (heading) return { title: capText(heading[2].replace(/\s+#+\s*$/, "").trim(), TITLE_MAX), provenance: null };
  }

  const sentence = first.match(/^[\s\S]*?[.!?](?=\s|$)/)?.[0] ?? first;
  return { title: capText(sentence.trim(), TITLE_MAX), provenance: null };
}

/** The last `eventHistory` events, walking the gateway's forward-only page route to the newest event. */
async function loadRecentEvents(
  client: MobileClientLike,
  projectId: string,
  headSeq: number,
): Promise<DccEvent[]> {
  const events: DccEvent[] = [];
  let after = Math.max(0, headSeq - EVENT_HISTORY);
  for (let page = 0; page < EVENT_HISTORY / EVENTS_PAGE; page++) {
    const chunk = await client.get<{ events: DccEvent[] }>(
      projectPath(projectId, `/events?after=${after}&limit=${EVENTS_PAGE}`),
    );
    const batch = Array.isArray(chunk.events) ? chunk.events : [];
    events.push(...batch);
    if (batch.length < EVENTS_PAGE) break;
    const next = batch[batch.length - 1].seq;
    if (next <= after || next >= headSeq) break;
    after = next;
  }
  return events;
}

interface Attention {
  key: string;
  state: string;
  text: string;
  tone: string;
}

export function ProjectHome({ client, projectId, projectName, onNavigate, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  projectName?: string | null;
  onNavigate?: (target: NavTarget) => void;
  onPairAgain?: () => void;
}) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [events, setEvents] = useState<DccEvent[]>([]);
  // null = the rule found no mission; { title: null } = a mission exists but its text is not available.
  const [mission, setMission] = useState<{ title: string | null } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  const [stopping, setStopping] = useState(false);
  const [stopError, setStopError] = useState<unknown>(null);
  const [stopNotice, setStopNotice] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setSnapshot(null);
    setEvents([]);
    setMission(null);
    setError(null);

    (async () => {
      try {
        const snap = await client.get<Snapshot>(projectPath(projectId, "/snapshot"));
        if (!alive) return;
        setSnapshot(snap);

        let recent: DccEvent[] = [];
        try {
          recent = await loadRecentEvents(client, projectId, snap.head_seq ?? 0);
        } catch {
          recent = []; // the home screen still works from the snapshot alone
        }
        if (!alive) return;
        setEvents(recent);

        const found = currentMission(recent);
        if (!found) {
          if (alive) setMission(null);
          return;
        }

        // The mission text lives with the conversation; read the item at that exact sequence. The event payload is a
        // fallback only for an older gateway that does not inline content.
        let text: string | null = null;
        try {
          const page = await client.get<ConversationPage>(
            projectPath(projectId, `/conversation?after=${Math.max(0, found.seq - 1)}&limit=5`),
          );
          const item = page.items?.find((i) => i.seq === found.seq);
          if (typeof item?.content === "string" && item.content.trim() !== "") text = item.content;
        } catch {
          /* a missing body is not an error; the hero still reports that a mission exists */
        }
        if (!text) {
          const payloadText = payloadOf(found).text;
          if (typeof payloadText === "string" && payloadText.trim() !== "") text = payloadText;
        }
        const parsed = text ? missionTitle(text) : null;
        if (alive) setMission({ title: parsed?.title || null });
      } catch (e) {
        if (alive) setError(e);
      }
    })();

    return () => { alive = false; };
  }, [client, projectId, reload]);

  const status = useMemo(() => (snapshot ? operationalStatus(true, snapshot) : null), [snapshot]);
  const running = useMemo(() => (snapshot ? snapshot.tasks.filter((t) => t.state === "RUNNING") : []), [snapshot]);
  const merges = useMemo(() => events.filter(isMerge).slice(-6).reverse(), [events]);
  // Same completion rule as Mission Control's hero: no task outstanding means the delivered mission is complete.
  const missionComplete = useMemo(() => {
    if (!snapshot || snapshot.tasks.length === 0) return false;
    return snapshot.tasks.every((t) => ["integrated", "cancelled"].includes(stateVisual(t.state).ui));
  }, [snapshot]);
  const attention = useMemo<Attention[]>(() => {
    if (!snapshot) return [];
    const items: Attention[] = [];
    for (const task of snapshot.tasks) {
      const ui = stateVisual(task.state).ui;
      if (ui === "failed") items.push({ key: task.id, state: task.state, text: `${task.id} failed — needs principal review`, tone: "rose" });
      else if (ui === "blocked") items.push({ key: task.id, state: task.state, text: `${task.id} is ${task.state.toLowerCase()}`, tone: "amber" });
    }
    if (snapshot.auth_hold) {
      items.push({ key: "auth", state: "HOLD", text: `Principal activations halted: ${snapshot.auth_hold}`, tone: "rose" });
    }
    return items;
  }, [snapshot]);

  function modelFor(task: TaskView): string {
    const run = [...(snapshot?.runs ?? [])].reverse().find((r) => r.task_id === task.id && r.role !== "principal");
    return run?.model ?? task.model ?? snapshot?.configured.worker_model ?? "unknown";
  }

  async function emergencyStop() {
    if (stopping) return;
    setStopping(true);
    setStopError(null);
    setStopNotice(null);
    try {
      const receipt = await client.command(projectId, "emergency_stop", {});
      setStopNotice(receipt.state === "accepted"
        ? "Emergency stop accepted — not yet executed"
        : `Emergency stop: ${receipt.state}`);
    } catch (e) {
      setStopError(e);
    } finally {
      setStopping(false);
    }
  }

  return (
    <MobileSurface>
      <ScreenHeader
        title={projectName ?? projectId}
        subtitle={status ? status.detail : "Loading project state…"}
        right={status ? (
          <span className={`mt-status mt-tone-${status.tone}`}>
            <span className="mt-dot" aria-hidden />
            {status.label}
          </span>
        ) : undefined}
      />

      <div className="mt-main">
        <section className="mt-card mt-safety" aria-label="Emergency stop">
          <div className="mt-card-head">
            <div>
              <h2 className="mt-card-title">Emergency stop</h2>
              <span className="mt-card-sub">Press and hold for one second. Releasing early cancels.</span>
            </div>
          </div>
          <HoldButton label="Emergency stop" holdingLabel="Keep holding to stop…" onConfirm={() => void emergencyStop()} disabled={stopping} />
          {stopNotice && <p role="status" className="mt-notice" style={{ marginTop: "var(--s-3)" }}>{stopNotice}</p>}
          {stopError != null && <div style={{ marginTop: "var(--s-3)" }}><ErrorNotice error={stopError} onPairAgain={onPairAgain} /></div>}
        </section>

        {error != null ? (
          <ErrorNotice error={error} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : snapshot === null ? (
          <Loading label="Loading mission state…" />
        ) : (
          <>
            <section className="mt-hero" aria-label="Mission">
              <span className="mt-eyebrow">
                {snapshot.auth_hold ? "Auth hold" : !mission ? "Mission" : missionComplete ? "Mission complete" : "Current mission"}
              </span>
              <h2 className="mt-mission">
                {mission ? (mission.title ?? "Owner mission in progress") : "No active mission"}
              </h2>
              <div className="mt-hero-floor">
                {status && (
                  <span className={`mt-status mt-tone-${status.tone}`}>
                    <span className="mt-dot" aria-hidden />
                    {status.label}
                  </span>
                )}
                <span className="mt-muted mt-small">
                  {running.length} worker{running.length === 1 ? "" : "s"} now
                </span>
              </div>
            </section>

            <a className="mt-card mt-goal-card mt-touch" href={`/app/p/${encodeURIComponent(projectId)}/goals`}>
              <span className="mt-row-main">
                <span className="mt-card-title">Goals</span>{" "}
                <span className="mt-row-sub">Inspect, pause, resume and review goals</span>
              </span>
              <ChevronRight size={18} aria-hidden />
            </a>

            <a className="mt-card mt-goal-card mt-touch" href={`/app/p/${encodeURIComponent(projectId)}/usage`}>
              <span className="mt-row-main">
                <span className="mt-card-title">Usage</span>{" "}
                <span className="mt-row-sub">Today's tokens and reported cost</span>
              </span>
              <ChevronRight size={18} aria-hidden />
            </a>

            <a className="mt-card mt-goal-card mt-touch" href={`/app/p/${encodeURIComponent(projectId)}/operations`}>
              <span className="mt-row-main">
                <span className="mt-card-title">Operations</span>{" "}
                <span className="mt-row-sub">Runtime settings (read-only on this phone)</span>
              </span>
              <ChevronRight size={18} aria-hidden />
            </a>

            <a className="mt-card mt-goal-card mt-touch" href={`/app/p/${encodeURIComponent(projectId)}/policies`}>
              <span className="mt-row-main">
                <span className="mt-card-title">Provider usage</span>{" "}
                <span className="mt-row-sub">Usage policies (change on the desktop)</span>
              </span>
              <ChevronRight size={18} aria-hidden />
            </a>

            <section className="mt-card" aria-label="Workers now">
              <div className="mt-card-head">
                <h2 className="mt-card-title"><Users size={16} aria-hidden /> Workers now</h2>
                <span className="mt-card-sub">{running.length}</span>
              </div>
              {running.length === 0 ? (
                <p className="mt-muted mt-small">No worker is running right now.</p>
              ) : (
                <ul className="mt-rows">
                  {running.map((task) => (
                    <li key={task.id} className="mt-row">
                      <span className="mt-dot mt-tone-blue" aria-hidden />
                      <span className="mt-row-main">
                        <span className="mt-row-title">Worker {task.id}</span>{" "}
                        <span className="mt-row-sub mt-mono mt-muted">{task.branch ?? "branch unknown"}</span>
                      </span>
                      <span className="mt-row-tail mt-mono">{modelFor(task)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="mt-card" aria-label="Needs attention">
              <div className="mt-card-head">
                <h2 className="mt-card-title"><AlertTriangle size={16} aria-hidden /> Needs attention</h2>
                <span className="mt-card-sub">{attention.length}</span>
              </div>
              {attention.length === 0 ? (
                <p className="mt-muted mt-small">Nothing needs you. No failures, holds or drift in this snapshot.</p>
              ) : (
                <ul className="mt-rows">
                  {attention.map((item) => (
                    <li key={item.key} className="mt-row">
                      <span className={`mt-state mt-tone-${item.tone}`}>{item.state}</span>
                      <span className="mt-row-main">{item.text}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="mt-card" aria-label="Recent integrations">
              <div className="mt-card-head">
                <h2 className="mt-card-title"><GitMerge size={16} aria-hidden /> Recent integrations</h2>
                <span className="mt-card-sub">{merges.length}</span>
              </div>
              {merges.length === 0 ? (
                <p className="mt-muted mt-small">No integration has been recorded in the recent events.</p>
              ) : (
                <ul className="mt-rows">
                  {merges.map((event) => (
                    <li key={event.seq} className="mt-row">
                      <span className="mt-state mt-tone-emerald">merged</span>
                      <span className="mt-row-main mt-mono">{event.task_id ?? "unknown task"}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </div>

      <BottomNav active="home" onNavigate={onNavigate ?? (() => undefined)} />
    </MobileSurface>
  );
}
