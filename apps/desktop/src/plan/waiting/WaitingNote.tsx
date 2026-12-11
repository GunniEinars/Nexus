// N33 (night finding 2026-12-11): one plain sentence saying why a task is waiting, or nothing when it is not
// waiting. Presentational only: the sentence comes from the pure `whyWaiting` rule over the task records already
// in the snapshot. There is no bridge read and no owner action, so there is nothing to confirm here.
import type { JSX } from "react";
import type { TaskView } from "../../api/types";
import { whyWaiting } from "./waiting";

export interface WaitingNoteProps {
  task: TaskView;
  tasks: TaskView[];
  /** The configured worker pool; null means an older NEXUS did not report it, so the slot rule stays unknown. */
  maxWorkers: number | null;
}

export function WaitingNote({ task, tasks, maxWorkers }: WaitingNoteProps): JSX.Element | null {
  const sentence = whyWaiting(task, tasks, maxWorkers);
  if (!sentence) return null;
  return <p className="muted waiting-note" role="status">{sentence}</p>;
}
