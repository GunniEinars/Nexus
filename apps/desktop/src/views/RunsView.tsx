// R14B: the Runs inspector plus the checkpoints panel for the selected task.
//
// The panel lives under `src/checkpoints/`; this file is only the mount. It takes exactly the props the runs
// detail area already passes to `RunInspector`, so a host can swap `<RunInspector …/>` for `<RunsView …/>` without
// another change. (App.tsx still renders RunInspector inline and is outside this task's write scope.)
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, RunView } from "../api/types";
import { CheckpointsPanel } from "../checkpoints/CheckpointsPanel";
import { RunInspector } from "./RunInspector";

export interface RunsViewProps {
  bridge: Bridge;
  projectId: string;
  run: RunView;
  submit?: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
}

export function RunsView({ bridge, projectId, run, submit }: RunsViewProps): JSX.Element {
  return (
    <div className="runs-view">
      <RunInspector bridge={bridge} projectId={projectId} run={run} submit={submit} />
      {run.task_id && (
        <div className="runs-view-checkpoints">
          <CheckpointsPanel bridge={bridge} projectId={projectId} taskId={run.task_id} />
        </div>
      )}
    </div>
  );
}
