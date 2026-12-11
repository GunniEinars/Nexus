// N61 (FINISH_PLAN, morning view): one page for the owner's morning check. It composes existing components and adds
// nothing of its own: the unblock-me queue first (what waits for you), then the questions the principal parked, then
// the overnight morning report, and a short footer that opens the projects and usage sections. Every read and every
// action lives in the composed components; this page only lays them out and forwards `onOpen`/`onAnswer`.
import type { JSX } from "react";
import type { Bridge, OwnerQuestion } from "../../api/bridge";
import type { Snapshot } from "../../api/types";
import { Panel } from "../../design/primitives";
import { MorningReportPanel } from "../../morning/MorningReportPanel";
import { UnblockQueue } from "../../unblock/UnblockQueue";
import type { UnblockSection } from "../../unblock/UnblockQueue";
import "./MorningView.css";

/** The app sections this page opens: the queue's own targets plus the two footer destinations. These are
 *  `SectionId` values; the principal wires `onOpen`. */
export type MorningSection = UnblockSection | "projects" | "usage";

export interface MorningViewProps {
  bridge: Bridge;
  projectId: string;
  snapshot: Snapshot;
  /** Hands an unanswered question to the principal workspace, exactly as `OwnerQuestionsPanel` expects. */
  onAnswer: (question: OwnerQuestion) => void;
  onOpen: (section: MorningSection) => void;
}

/**
 * N61 placeholder: the questions panel ships with the decisions module (N40), whose folder is not in this
 * checkout yet. The slot keeps the page whole and takes the same `onAnswer` the real panel expects, so the
 * principal can swap this one element for `OwnerQuestionsPanel` after the parts are merged. It is deliberately
 * passive: no fake questions, no fake answer button.
 */
function QuestionsPlaceholder({ onAnswer }: {
  onAnswer: (question: OwnerQuestion) => void;
}): JSX.Element {
  // The real panel calls this for each "Answer"; the placeholder has nothing to answer yet.
  void onAnswer;
  return (
    <Panel title="Questions waiting for you">
      <p className="muted" role="status">Questions waiting for you will appear here.</p>
    </Panel>
  );
}

export function MorningView({ bridge, projectId, snapshot, onAnswer, onOpen }: MorningViewProps): JSX.Element {
  return (
    <div className="morning-view">
      <header className="morning-head">
        <h1>Your morning check</h1>
        <p className="muted">What waits for you, what happened overnight, and where to go next.</p>
      </header>

      <section className="morning-waiting" aria-label="What waits for you">
        <UnblockQueue bridge={bridge} projectId={projectId} snapshot={snapshot} onOpen={onOpen} />
        <QuestionsPlaceholder onAnswer={onAnswer} />
      </section>

      <MorningReportPanel bridge={bridge} projectId={projectId} />

      <footer className="morning-footer">
        <span className="muted">Ready for the next step?</span>
        <button type="button" className="btn primary" onClick={() => onOpen("projects")}>Review and merge</button>
        <button type="button" className="btn" onClick={() => onOpen("usage")}>See usage</button>
      </footer>
    </div>
  );
}
