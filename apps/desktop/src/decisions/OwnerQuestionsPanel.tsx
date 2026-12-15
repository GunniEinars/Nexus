// N40 (FINISH_PLAN): the questions the principal parked for the owner, in plain words. This view renders exactly the
// `GET /v1/projects/{id}/owner-decisions` contract (`OwnerQuestions`): the unanswered questions first, each with its
// title, date and text (three lines until the owner asks for more), and an "Answer" button that hands the question to
// the principal workspace. D190 (OQ1/WR1): unanswered questions are grouped into those only the owner can decide
// (`owner_only` true, or missing on an older API) and those the principal can settle itself (`owner_only` false).
// Answered questions stay in a collapsed group. A null answer means an older NEXUS without the route, shown as a
// calm notice rather than an error.
//
// Answering only passes the question to `onAnswer`; the principal workspace composes and sends the reply. This panel
// changes nothing by itself, so the Answer button needs no confirmation of its own.
import { useEffect, useId, useState } from "react";
import type { JSX } from "react";
import type { Bridge, OwnerQuestion } from "../api/bridge";
import { Panel } from "../design/primitives";
import "./OwnerQuestionsPanel.css";

/** Shown when the API has no owner-decisions route (an older NEXUS). */
export const OWNER_QUESTIONS_UNAVAILABLE = "Questions waiting for you need a newer NEXUS";
/** Shown when the back end reports no questions at all. */
export const OWNER_QUESTIONS_EMPTY = "No questions waiting";
/** Shown when the read fails; the owner can try again by reopening the view. */
export const OWNER_QUESTIONS_READ_FAILED = "Questions could not be read just now.";
/** D190 (OQ1/WR1): the group of unanswered questions only the owner can decide. */
export const OWNER_ONLY_GROUP = "Only you can decide";
/** D190 (OQ1/WR1): the group of unanswered questions the principal can settle itself. */
export const PRINCIPAL_GROUP = "The principal can decide these";
/** D190 (OQ1/WR1): muted note under the principal group, in plain words. */
export const PRINCIPAL_GROUP_NOTE = "NEXUS has asked the principal to settle these itself.";

/** Roughly three lines of prose; longer question text gets a "Show more" control. */
export const QUESTION_CLAMP_CHARS = 165;

/** True when the text can spill past three lines (long prose or more than three explicit lines). */
export function isLongQuestionText(text: string): boolean {
  return text.length > QUESTION_CLAMP_CHARS || text.split("\n").length > 3;
}

/** A question's date in the owner's words, or null when none was given. A bare calendar date is read as a local
 *  day so it is not shifted by the machine's time zone. */
export function formatQuestionDate(date: string | null): string | null {
  if (!date) return null;
  const bare = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  const when = bare
    ? new Date(Number(bare[1]), Number(bare[2]) - 1, Number(bare[3]))
    : new Date(date);
  if (Number.isNaN(when.getTime())) return null;
  return when.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function QuestionItem({ question, onAnswer }: {
  question: OwnerQuestion; onAnswer?: (question: OwnerQuestion) => void;
}): JSX.Element {
  const [expanded, setExpanded] = useState(false);
  const textId = useId();
  const long = isLongQuestionText(question.text);
  const clamped = long && !expanded;
  const date = formatQuestionDate(question.date);

  return (
    <article className="owner-question">
      <h3 className="owner-question-title">{question.title}</h3>
      {date && question.date && (
        <p className="owner-question-date"><time dateTime={question.date}>{date}</time></p>
      )}
      <p id={textId} className={`owner-question-text${clamped ? " clamped" : ""}`}>{question.text}</p>
      {question.route_why && (
        <p className="owner-question-route muted">{question.route_why}</p>
      )}
      {long && (
        <button type="button" className="btn ghost owner-question-toggle"
                aria-expanded={expanded} aria-controls={textId}
                onClick={() => setExpanded((value) => !value)}>
          {expanded ? "Show less" : "Show more"}
        </button>
      )}
      {onAnswer && (
        <button type="button" className="btn primary owner-question-answer"
                onClick={() => onAnswer(question)}>
          Answer
        </button>
      )}
    </article>
  );
}

export function OwnerQuestionsPanel({ bridge, projectId, onAnswer }: {
  bridge: Bridge; projectId: string; onAnswer: (question: OwnerQuestion) => void;
}): JSX.Element {
  const [questions, setQuestions] = useState<OwnerQuestion[] | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [answeredOpen, setAnsweredOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    setQuestions(null);
    setLoaded(false);
    setFailed(false);
    bridge.ownerQuestions(projectId)
      .then((next) => {
        if (!alive) return;
        setQuestions(next === null ? null : next.questions);
        setFailed(false);
      })
      .catch(() => {
        if (!alive) return;
        setQuestions(null);
        setFailed(true);
      })
      .finally(() => {
        if (alive) setLoaded(true);
      });
    return () => { alive = false; };
  }, [bridge, projectId]);

  if (!loaded) {
    return (
      <Panel title="Questions waiting for you">
        <p className="muted" role="status">Checking for questions…</p>
      </Panel>
    );
  }

  if (failed) {
    return (
      <Panel title="Questions waiting for you">
        <p className="muted" role="status">{OWNER_QUESTIONS_READ_FAILED}</p>
      </Panel>
    );
  }

  if (questions === null) {
    return (
      <Panel title="Questions waiting for you">
        <p className="muted" role="status">{OWNER_QUESTIONS_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const unanswered = questions.filter((question) => !question.answered);
  const answered = questions.filter((question) => question.answered);
  // D190 (OQ1/WR1): a missing `owner_only` comes from an older API, where the owner was the only route.
  const ownerOnly = unanswered.filter((question) => question.owner_only !== false);
  const principal = unanswered.filter((question) => question.owner_only === false);

  return (
    <Panel title="Questions waiting for you">
      <div className="owner-questions-list" role="group" aria-label="Questions waiting for you">
        {unanswered.length === 0
          ? <p className="muted" role="status">{OWNER_QUESTIONS_EMPTY}</p>
          : (
            <>
              {ownerOnly.length > 0 && (
                <section className="owner-questions-group" aria-label={OWNER_ONLY_GROUP}>
                  <h4 className="owner-questions-group-title">{OWNER_ONLY_GROUP}</h4>
                  <div className="owner-questions-list">
                    {ownerOnly.map((question) => (
                      <QuestionItem key={question.id} question={question} onAnswer={onAnswer} />
                    ))}
                  </div>
                </section>
              )}
              {principal.length > 0 && (
                <section className="owner-questions-group" aria-label={PRINCIPAL_GROUP}>
                  <h4 className="owner-questions-group-title">{PRINCIPAL_GROUP}</h4>
                  <p className="muted">{PRINCIPAL_GROUP_NOTE}</p>
                  <div className="owner-questions-list">
                    {principal.map((question) => (
                      <QuestionItem key={question.id} question={question} onAnswer={onAnswer} />
                    ))}
                  </div>
                </section>
              )}
            </>
          )}
      </div>

      {answered.length > 0 && (
        <details className="owner-questions-answered" open={answeredOpen}>
          <summary onClick={(event) => {
            event.preventDefault();
            setAnsweredOpen((value) => !value);
          }}>
            Answered ({answered.length})
          </summary>
          {answeredOpen && (
            <div className="owner-questions-list">
              {answered.map((question) => (
                <QuestionItem key={question.id} question={question} />
              ))}
            </div>
          )}
        </details>
      )}
    </Panel>
  );
}
