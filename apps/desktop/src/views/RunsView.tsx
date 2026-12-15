// R14B: the Runs inspector plus the checkpoints panel for the selected task.
//
// The panel lives under `src/checkpoints/`; this file is only the mount. It takes exactly the props the runs
// detail area already passes to `RunInspector`, so a host can swap `<RunInspector …/>` for `<RunsView …/>` without
// another change. (App.tsx still renders RunInspector inline and is outside this task's write scope.)
//
// AM1 (FINISH_PLAN item 9): the selected run's task also gets one compact agent meter line, loaded once per
// selection from the server's usage report (`usageReport(projectId, { tasks: [taskId] })`). No polling.
import { useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, UsageReport } from "../api/bridge";
import type { CommandKind, RunView } from "../api/types";
import { CheckpointsPanel } from "../checkpoints/CheckpointsPanel";
import { RunInspector } from "./RunInspector";
import { AgentMeter } from "./runs/AgentMeter";

export interface RunsViewProps {
  bridge: Bridge;
  projectId: string;
  run: RunView;
  submit?: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
}

export function RunsView({ bridge, projectId, run, submit }: RunsViewProps): JSX.Element {
  const taskId = run.task_id;
  const [usage, setUsage] = useState<UsageReport | null>(null);
  const [usageLoaded, setUsageLoaded] = useState(false);

  useEffect(() => {
    let alive = true;
    setUsage(null);
    setUsageLoaded(false);
    if (!taskId) {
      setUsageLoaded(true);
      return () => { alive = false; };
    }
    bridge.usageReport(projectId, { tasks: [taskId] })
      .then((next) => {
        if (!alive) return;
        setUsage(next);
        setUsageLoaded(true);
      })
      .catch(() => {
        if (!alive) return;
        setUsage(null);
        setUsageLoaded(true);
      });
    return () => { alive = false; };
  }, [bridge, projectId, taskId]);

  return (
    <div className="runs-view">
      <RunInspector bridge={bridge} projectId={projectId} run={run} submit={submit} />
      {taskId && usageLoaded && (
        <div className="runs-view-agent-meter">
          <AgentMeter group={usage?.by_task?.[taskId] ?? null} />
        </div>
      )}
      {taskId && (
        <div className="runs-view-checkpoints">
          <CheckpointsPanel bridge={bridge} projectId={projectId} taskId={taskId} />
        </div>
      )}
    </div>
  );
}
