// Team view (R5 T2): interactive xyflow graph of the real team plus a keyboard-accessible fallback list.
// Positions come from teamGraph(); state colour/label/glyph come only from stateVisual() via StatusBadge.
import { useMemo, useState } from "react";
import type { JSX } from "react";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./TeamView.css";
import type { DccEvent, RunView, Snapshot, TaskView } from "../api/types";
import { AgentMark, Empty, Mono, StatusBadge, Unknown } from "../design/primitives";
import { stateVisual } from "../design/states";
import { latestRun, teamGraph, type TeamNode } from "./teamLayout";

export { latestRun, teamGraph } from "./teamLayout";
export type { TeamEdge, TeamNode } from "./teamLayout";

interface TeamNodeData extends Record<string, unknown> {
  team: TeamNode;
  task: TaskView | null;
  model: string | null;
  configured: boolean;
  missingDeps: string[];
  runId: string | null;
  live: boolean;
  onOpen: (runId: string) => void;
}

type TeamFlowNode = Node<TeamNodeData, "team">;

function modelForTask(task: TaskView, snapshot: Snapshot): { value: string | null; configured: boolean } {
  if (task.model && task.model.trim() !== "") return { value: task.model, configured: false };
  const configured = snapshot.configured.worker_model;
  if (configured && configured.trim() !== "") return { value: configured, configured: true };
  return { value: null, configured: false };
}

function TeamNodeView({ data }: NodeProps<TeamFlowNode>) {
  const node = data.team;

  if (node.kind === "advisor") {
    return (
      <div className="team-node-card team-advisor">
        <AgentMark role="advisor" size={24} />
        <div className="team-node-main">
          <span className="team-node-name">Advisor</span>
          <span className="team-node-status">off — not authorized (D14)</span>
        </div>
      </div>
    );
  }

  if (node.kind === "principal") {
    return (
      <div className="team-node-card team-principal">
        <AgentMark role="principal" size={24} />
        <div className="team-node-main">
          <span className="team-node-name">Principal</span>
          <span className="team-node-status">delegates task work</span>
        </div>
        <Handle type="source" position={Position.Bottom} isConnectable={false} />
      </div>
    );
  }

  const task = data.task;
  if (!task) return null;
  const visual = stateVisual(task.state);

  return (
    <>
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <button
        type="button"
        className={`team-node-card team-task tone-${visual.tone}${data.live ? " signal" : ""}`}
        aria-label={`${task.id}, ${visual.label}, ${data.runId ? `latest run ${data.runId}` : "no run recorded"}`}
        aria-disabled={data.runId ? undefined : true}
        onClick={() => {
          if (data.runId) data.onOpen(data.runId);
        }}
      >
        <span className="team-node-head">
          <span className="team-node-id mono">{task.id}</span>
          <StatusBadge state={task.state} />
        </span>
        <span className="team-node-meta">attempts {task.attempts}</span>
        <span className="team-node-meta">
          model{" "}
          {data.model === null ? (
            <Unknown what="model" />
          ) : (
            <Mono>{`${data.model}${data.configured ? " (configured)" : ""}`}</Mono>
          )}
        </span>
        {data.missingDeps.map((dep) => (
          <span key={dep} className="team-node-missing">
            depends on {dep} (missing)
          </span>
        ))}
        <span className="team-node-run">{data.runId ? "latest run recorded" : "no run recorded"}</span>
      </button>
      <Handle type="source" position={Position.Bottom} isConnectable={false} />
    </>
  );
}

const NODE_TYPES = { team: TeamNodeView };

/** Work that no longer needs attention in the team graph. */
export const FINISHED = new Set(["MERGED", "CANCELLED", "PARKED"]);

/** The snapshot the graph is drawn from: finished tasks removed unless requested, dependencies on hidden tasks
 *  dropped so no edge dangles. Pure (tested). */
export function graphSnapshot(snapshot: Snapshot, showFinished: boolean): Snapshot {
  if (showFinished) return snapshot;
  const tasks = snapshot.tasks.filter((t) => !FINISHED.has(t.state));
  const ids = new Set(tasks.map((t) => t.id));
  return { ...snapshot, tasks: tasks.map((t) => ({ ...t, depends_on: t.depends_on.filter((d) => ids.has(d)) })) };
}

export function TeamView(props: {
  snapshot: Snapshot;
  liveSeqs: Set<number>;
  events: DccEvent[];
  onOpenRun: (runId: string) => void;
}): JSX.Element {
  const { snapshot, liveSeqs, events, onOpenRun } = props;
  const tasks = snapshot.tasks;

  // Visual review (native, 2026-12-04): with many finished tasks the fitted graph became unreadably small. The graph
  // therefore shows outstanding work by default; finished work stays one toggle away and is always in the list below.
  const [showFinished, setShowFinished] = useState(false);
  const finishedCount = tasks.filter((t) => FINISHED.has(t.state)).length;
  const graph = useMemo(() => teamGraph(graphSnapshot(snapshot, showFinished)), [snapshot, showFinished]);
  const taskById = useMemo(() => new Map(tasks.map((task) => [task.id, task])), [tasks]);
  const runByTask = useMemo(() => {
    const map = new Map<string, RunView | null>();
    for (const task of tasks) map.set(task.id, latestRun(snapshot, task.id));
    return map;
  }, [snapshot, tasks]);
  const liveTaskIds = useMemo(() => {
    const ids = new Set<string>();
    for (const event of events) {
      if (event.task_id && liveSeqs.has(event.seq)) ids.add(event.task_id);
    }
    return ids;
  }, [events, liveSeqs]);

  const flowNodes = useMemo<TeamFlowNode[]>(() => graph.nodes.map((node) => {
    const task = node.taskId ? taskById.get(node.taskId) ?? null : null;
    const run = task ? runByTask.get(task.id) ?? null : null;
    const model = task ? modelForTask(task, snapshot) : { value: null, configured: false };
    const missingDeps = task ? task.depends_on.filter((dep) => !taskById.has(dep)) : [];
    return {
      id: node.id,
      type: "team",
      position: { x: node.x, y: node.y },
      data: {
        team: node,
        task,
        model: model.value,
        configured: model.configured,
        missingDeps,
        runId: run?.run_id ?? null,
        live: task !== null && liveTaskIds.has(task.id),
        onOpen: onOpenRun,
      },
      style: { width: node.width, height: node.height },
      draggable: false,
      selectable: node.kind === "task",
      focusable: false,
      ariaLabel: node.kind === "task" ? `Task ${node.label}` : `${node.label} node`,
    };
  }), [graph, taskById, runByTask, liveTaskIds, snapshot, onOpenRun]);

  const flowEdges = useMemo<Edge[]>(() => graph.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    type: "smoothstep",
    animated: false,
    selectable: false,
    focusable: false,
    className: `team-edge team-edge-${edge.kind}`,
  })), [graph]);

  return (
    <div className="team-view">
      <div className="team-summary">
        <div className="team-identity">
          <AgentMark role="principal" size={26} />
          <div>
            <div className="team-identity-name">Principal</div>
            <div className="muted">delegates task work</div>
          </div>
        </div>
        <div className="team-identity team-identity-off">
          <AgentMark role="advisor" size={26} />
          <div>
            <div className="team-identity-name">Advisor</div>
            <div className="muted">off — not authorized (D14)</div>
          </div>
        </div>
        <div className="team-legend" aria-label="Edge legend">
          <span className="team-legend-item">
            <span className="team-legend-line team-legend-delegation" aria-hidden /> delegation (principal → task)
          </span>
          <span className="team-legend-item">
            <span className="team-legend-line team-legend-dependency" aria-hidden /> dependency (prerequisite → dependant)
          </span>
        </div>
      </div>

      {tasks.length === 0 && (
        <Empty
          title="No tasks yet"
          detail="The principal and the unconsulted advisor are the whole team until the project has tasks."
        />
      )}

      {finishedCount > 0 && (
        <div className="team-graph-filter">
          <label>
            <input type="checkbox" checked={showFinished} onChange={(e) => setShowFinished(e.target.checked)} />
            {" "}Show finished tasks in the graph
          </label>
          {!showFinished && <span className="muted"> · {finishedCount} integrated, cancelled or parked task{finishedCount === 1 ? "" : "s"} hidden here (listed below)</span>}
        </div>
      )}
      <div className="team-canvas" role="region" aria-label="Team graph">
        <ReactFlow
          nodes={flowNodes}
          edges={flowEdges}
          nodeTypes={NODE_TYPES}
          fitView
          fitViewOptions={{ padding: 0.2, minZoom: 0.6 }}
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable
          minZoom={0.2}
          maxZoom={1.6}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="var(--line)" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {tasks.length > 0 && (
        <section className="team-members" aria-label="Team members">
          <h2 className="team-members-title">Team members</h2>
          <p className="muted">A keyboard-accessible list with the same action as each task node.</p>
          <ul className="team-member-list">
            {tasks.map((task) => {
              const visual = stateVisual(task.state);
              const run = runByTask.get(task.id) ?? null;
              const model = modelForTask(task, snapshot);
              const missing = task.depends_on.filter((dep) => !taskById.has(dep));
              return (
                <li key={task.id} className="team-member">
                  <button
                    type="button"
                    className="team-member-button"
                    aria-label={`${task.id}, ${visual.label}, ${run ? `latest run ${run.run_id}` : "no run recorded"}`}
                    aria-disabled={run ? undefined : true}
                    onClick={() => {
                      if (run) onOpenRun(run.run_id);
                    }}
                  >
                    <span className="team-member-head">
                      <Mono>{task.id}</Mono>
                      <StatusBadge state={task.state} />
                    </span>
                    <span className="team-member-meta">attempts {task.attempts}</span>
                    <span className="team-member-meta">
                      model{" "}
                      {model.value === null ? (
                        <Unknown what="model" />
                      ) : (
                        <Mono>{`${model.value}${model.configured ? " (configured)" : ""}`}</Mono>
                      )}
                    </span>
                    {missing.map((dep) => (
                      <span key={dep} className="team-member-missing">
                        depends on {dep} (missing)
                      </span>
                    ))}
                    <span className={`team-member-run${run ? "" : " muted"}`}>
                      {run ? (
                        <>latest run <Mono>{run.run_id}</Mono></>
                      ) : (
                        "no run recorded"
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
