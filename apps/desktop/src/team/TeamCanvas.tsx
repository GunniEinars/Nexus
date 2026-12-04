// Live team topology canvas (hand-built SVG edges + HTML nodes). Every node, edge, colour and animation comes from
// the TeamModel; animation happens only for events that arrived live (liveSeqs), keyed by seq so it plays once.
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, JSX } from "react";
import { Bot, BrainCircuit, Cpu, GitBranch, Lightbulb, Radar, Timer } from "lucide-react";
import type { DccEvent, Snapshot } from "../api/types";
import { describeEvent } from "../activity/describe";
import { Mono, StatusBadge, Unknown, relativeTime } from "../design/primitives";
import { stateVisual } from "../design/states";
import { teamTopology, workerNodeId, type PlacedNode } from "../views/teamLayout";
import { RELATION_META, elapsed, type WorkerInstance } from "./model";

export type AgentKey = "principal" | "advisor" | "supervisor" | string; // worker:<taskId>

export interface CanvasProps {
  snapshot: Snapshot;
  workers: WorkerInstance[];
  principalWorking: boolean;
  principalLast: DccEvent | null;
  liveSeqs: Set<number>;
  now: number;
  hovered: AgentKey | null;
  selected: AgentKey | null;
  onHover: (key: AgentKey | null) => void;
  onSelect: (key: AgentKey) => void;
}

function useWidth(fallback: number) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => { const w = el.getBoundingClientRect().width; if (w > 0) setWidth(Math.round(w)); };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Which agents a hovered/focused agent is related to (itself included). */
export function relatedTo(key: AgentKey, workerKeys: string[]): Set<string> {
  if (key === "principal") return new Set(["principal", ...workerKeys]);
  if (key === "supervisor") return new Set(["supervisor", ...workerKeys]);
  if (key === "advisor") return new Set(["advisor"]);
  return new Set([key, "principal"]);
}

export function supervisorLine(snapshot: Snapshot, running: number): string {
  const s = snapshot.supervisor;
  if (!s.running) return "offline";
  if (s.stop_requested) return "stopping after this tick";
  if (s.paused) return "paused — no new dispatch";
  const max = snapshot.configured?.max_workers;
  return max ? `dispatching · ${running} of ${max} slots` : `dispatching · ${running} running`;
}

export function TeamCanvas(props: CanvasProps): JSX.Element {
  const { snapshot, workers, principalWorking, principalLast, liveSeqs, now, hovered, selected, onHover, onSelect } = props;
  const [ref, width] = useWidth(720);
  const topo = useMemo(() => teamTopology(width, workers.map((w) => w.taskId)), [width, workers]);
  const byTask = useMemo(() => new Map(workers.map((w) => [w.taskId, w])), [workers]);
  const workerKeys = useMemo(() => workers.map((w) => workerNodeId(w.taskId)), [workers]);
  const related = hovered ? relatedTo(hovered, workerKeys) : null;
  const runningCount = snapshot.tasks.filter((t) => t.state === "RUNNING").length;
  const supervisorOn = snapshot.supervisor.running && !snapshot.supervisor.paused;

  const dimClass = (key: string) => (related && !related.has(key) ? " is-dim" : related ? " is-related" : "");
  const common = (key: AgentKey) => ({
    onMouseEnter: () => onHover(key), onMouseLeave: () => onHover(null),
    onFocus: () => onHover(key), onBlur: () => onHover(null),
    onClick: () => onSelect(key), "aria-pressed": selected === key,
  });

  const renderSide = (node: PlacedNode) => {
    if (node.kind === "principal") {
      const live = principalLast && liveSeqs.has(principalLast.seq) ? principalLast.seq : null;
      return (
        <button key={node.id} type="button" {...common("principal")}
                className={`tc-agent tc-principal tone-violet${principalWorking ? " is-working" : ""}${selected === "principal" ? " is-selected" : ""}${dimClass("principal")}`}
                style={{ left: node.x, top: node.y - node.r } as CSSProperties}
                aria-label={`Principal, ${principalWorking ? "working" : "idle"}`}>
          <span className="tc-avatar tc-hex" style={{ width: node.r * 2, height: node.r * 2 }}>
            <svg className="tc-hex-shape" viewBox="0 0 100 100" aria-hidden><polygon points="25,4 75,4 99,50 75,96 25,96 1,50" /></svg>
            <BrainCircuit size={26} aria-hidden />
            {live !== null && <span key={live} className="tc-ping" aria-hidden />}
          </span>
          <span className="tc-name">Principal</span>
          <span className="tc-sub">{principalWorking ? <><span className="tc-live-dot" aria-hidden /> working now</> : "idle until a handback"}</span>
        </button>
      );
    }
    if (node.kind === "advisor") {
      return (
        <button key={node.id} type="button" {...common("advisor")}
                className={`tc-agent tc-side tc-advisor tone-slate${selected === "advisor" ? " is-selected" : ""}${dimClass("advisor")}`}
                style={{ left: node.x, top: node.y - node.r } as CSSProperties} aria-label="Advisor, off — not authorized (D14)">
          <span className="tc-avatar tc-diamond" style={{ width: node.r * 2, height: node.r * 2 }}>
            <Lightbulb size={18} aria-hidden />
          </span>
          <span className="tc-name">Advisor</span>
          <span className="tc-sub">off — not authorized (D14)</span>
        </button>
      );
    }
    return (
      <button key={node.id} type="button" {...common("supervisor")}
              className={`tc-agent tc-side tc-supervisor ${supervisorOn ? "tone-cyan" : "tone-amber"}${selected === "supervisor" ? " is-selected" : ""}${dimClass("supervisor")}`}
              style={{ left: node.x, top: node.y - node.r } as CSSProperties}
              aria-label={`Supervisor, ${supervisorLine(snapshot, runningCount)}`}>
        <span className="tc-avatar tc-square" style={{ width: node.r * 2, height: node.r * 2 }}>
          <Radar size={18} aria-hidden />
        </span>
        <span className="tc-name">Supervisor</span>
        <span className="tc-sub">{supervisorLine(snapshot, runningCount)}</span>
      </button>
    );
  };

  const renderWorker = (node: PlacedNode) => {
    const w = node.taskId ? byTask.get(node.taskId) : undefined;
    if (!w || !node.card) return null;
    const key = workerNodeId(w.taskId);
    const visual = stateVisual(w.task.state);
    const last = w.lastEvent;
    const live = last && liveSeqs.has(last.seq) ? last.seq : null;
    const rel = w.lastRelation ? RELATION_META[w.lastRelation.kind] : null;
    const el = w.running ? elapsed(w.startedIso, now) : null;
    const ended = !w.running ? relativeTime(w.endedIso ?? w.lastEvent?.observed_at_utc, now) : null;
    return (
      <button key={node.id} type="button" {...common(key)}
              className={`tc-agent tc-worker tone-${visual.tone}${w.running ? " is-working" : " is-finished"}${selected === key ? " is-selected" : ""}${dimClass(key)}`}
              style={{ left: node.card.x, top: node.y - node.r, width: node.card.width } as CSSProperties}
              aria-label={`Worker ${w.taskId}, ${visual.label}${w.running ? ", running" : ""}`}>
        <span className="tc-avatar tc-circle" style={{ width: node.r * 2, height: node.r * 2 }}>
          <Bot size={22} aria-hidden />
          {w.running && <span className="tc-orbit" aria-hidden />}
          {live !== null && <span key={live} className="tc-ping" aria-hidden />}
        </span>
        <span className="tc-card" style={{ height: node.card.height }}>
          <span className="tc-card-head">
            <span className="tc-card-id mono">{w.taskId}</span>
            <StatusBadge state={w.task.state} />
          </span>
          <span className="tc-card-line" title={w.task.branch ?? undefined}>
            <GitBranch size={12} aria-hidden />{w.task.branch ? <Mono>{w.task.branch}</Mono> : <Unknown what="branch" />}
          </span>
          <span className="tc-card-line">
            <Cpu size={12} aria-hidden />
            {w.model.value === null ? <Unknown what="model" /> : <Mono>{w.model.value}</Mono>}
            {w.model.source === "configured" && <span className="tc-tag">configured</span>}
          </span>
          <span className="tc-card-doing" title={last ? `#${last.seq} ${last.kind}` : undefined}>
            {last ? describeEvent(last).title : "no activity in the retained events"}
          </span>
          <span className="tc-card-foot">
            <span className="tc-time">
              {w.running
                ? <><Timer size={12} aria-hidden />{el ? `${el} elapsed` : "start unknown"}</>
                : ended ? `ended ${ended}` : "end time unknown"}
            </span>
            {rel && <span className={`tc-rel tone-${rel.tone}`}>{rel.label}</span>}
          </span>
        </span>
      </button>
    );
  };

  return (
    <div ref={ref} className={`tc${hovered ? " has-focus" : ""}`} style={{ height: topo.height }}>
      <svg className="tc-edges" width={topo.width} height={topo.height} aria-hidden>
        {topo.edges.map((edge) => {
          const w = byTask.get(edge.target.slice("worker:".length));
          const rel = w?.lastRelation ? RELATION_META[w.lastRelation.kind] : null;
          const on = related ? related.has(edge.target) && related.has(edge.source) : false;
          const cls = `tc-edge tone-${rel?.tone ?? "slate"}${w?.running ? " is-working" : " is-finished"}${on ? " is-on" : related ? " is-dim" : ""}${selected === edge.target ? " is-on" : ""}`;
          return <path key={edge.id} d={edge.path} className={cls} />;
        })}
      </svg>
      {topo.edges.map((edge) => {
        const w = byTask.get(edge.target.slice("worker:".length));
        const relEv = w?.lastRelation;
        if (!relEv || !liveSeqs.has(relEv.event.seq)) return null;
        const meta = RELATION_META[relEv.kind];
        return (
          <span key={`${edge.id}:${relEv.event.seq}`} aria-hidden
                className={`tc-pulse dir-${meta.direction} tone-${meta.tone}`}
                style={{ offsetPath: `path("${edge.path}")` } as CSSProperties} />
        );
      })}
      {topo.nodes.map((node) => (node.kind === "worker" ? renderWorker(node) : renderSide(node)))}
    </div>
  );
}
