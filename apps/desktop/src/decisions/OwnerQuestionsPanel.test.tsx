// N40: the "Questions waiting for you" panel. The unanswered questions come first with a title, date and text that
// stays three lines until "Show more"; "Answer" hands the question to the principal workspace. Answered questions
// live in a collapsed group. A null answer means an older NEXUS (a calm notice, never an error).
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { OwnerQuestion, OwnerQuestions } from "../api/bridge";
import {
  OWNER_QUESTIONS_EMPTY, OWNER_QUESTIONS_READ_FAILED, OWNER_QUESTIONS_UNAVAILABLE,
  QUESTION_CLAMP_CHARS, OwnerQuestionsPanel, formatQuestionDate,
} from "./OwnerQuestionsPanel";

const PROJECT = "proj-alpha";
const DATE_NEW = "2026-12-10T09:00:00Z";
const DATE_OLD = "2026-12-08";
const LONG_TEXT = "The principal needs a decision before it continues with the next step. "
  .repeat(4).trim();

function question(over: Partial<OwnerQuestion> & Pick<OwnerQuestion, "id" | "title">): OwnerQuestion {
  return { date: DATE_NEW, text: "A short question.", answered: false, ...over };
}

function bridgeWith(ownerQuestionsInfo: OwnerQuestions | null): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    ownerQuestionsInfo: { [PROJECT]: ownerQuestionsInfo },
  });
}

afterEach(() => {
  cleanup();
});

describe("OwnerQuestionsPanel", () => {
  it("lists unanswered questions first with title, date and text", async () => {
    const answered = question({ id: "q-answered", title: "Already handled", answered: true, date: DATE_OLD });
    const newer = question({ id: "q-newer", title: "Newer question", date: DATE_NEW });
    const older = question({ id: "q-older", title: "Older question", date: DATE_OLD });
    render(
      <OwnerQuestionsPanel bridge={bridgeWith({ questions: [answered, newer, older] })}
                            projectId={PROJECT} onAnswer={() => {}} />,
    );

    const group = await screen.findByRole("group", { name: "Questions waiting for you" });
    const titles = within(group).getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent);
    expect(titles).toEqual(["Newer question", "Older question"]);
    expect(within(group).getByText(formatQuestionDate(DATE_NEW)!)).toBeTruthy();
    expect(within(group).getByText(formatQuestionDate(DATE_OLD)!)).toBeTruthy();
    expect(within(group).getAllByText("A short question.")).toHaveLength(2);
    // Short text needs no "Show more".
    expect(within(group).queryByRole("button", { name: "Show more" })).toBeNull();

    // The answered question is in the collapsed "Answered" group, not among the waiting ones.
    expect(screen.queryByText("Already handled")).toBeNull();
    expect(screen.getByText("Answered (1)")).toBeTruthy();
  });

  it("collapses long text to three lines and expands it on demand", async () => {
    const long = question({ id: "q-long", title: "A longer question", text: LONG_TEXT });
    render(
      <OwnerQuestionsPanel bridge={bridgeWith({ questions: [long] })}
                            projectId={PROJECT} onAnswer={() => {}} />,
    );

    const text = await screen.findByText(LONG_TEXT);
    expect(text.className).toContain("clamped");
    expect(LONG_TEXT.length).toBeGreaterThan(QUESTION_CLAMP_CHARS);
    const more = screen.getByRole("button", { name: "Show more" });
    expect(more.getAttribute("aria-expanded")).toBe("false");

    fireEvent.click(more);
    expect(screen.getByText(LONG_TEXT).className).not.toContain("clamped");
    expect(screen.getByRole("button", { name: "Show less" }).getAttribute("aria-expanded")).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(screen.getByText(LONG_TEXT).className).toContain("clamped");
  });

  it("opens and closes the answered group", async () => {
    const answered = question({ id: "q-answered", title: "Handled question", answered: true });
    const waiting = question({ id: "q-waiting", title: "Waiting question" });
    render(
      <OwnerQuestionsPanel bridge={bridgeWith({ questions: [answered, waiting] })}
                            projectId={PROJECT} onAnswer={() => {}} />,
    );

    const summary = await screen.findByText("Answered (1)");
    const details = summary.closest("details") as HTMLDetailsElement;
    expect(details.open).toBe(false);
    expect(screen.queryByText("Handled question")).toBeNull();

    fireEvent.click(summary);
    expect(details.open).toBe(true);
    expect(screen.getByText("Handled question")).toBeTruthy();
    // An answered question offers no Answer button.
    expect(screen.getAllByRole("button", { name: "Answer" })).toHaveLength(1);

    fireEvent.click(summary);
    expect(details.open).toBe(false);
    expect(screen.queryByText("Handled question")).toBeNull();
  });

  it("calls onAnswer with the question the owner answers", async () => {
    const waiting = question({ id: "q-waiting", title: "Waiting question" });
    const onAnswer = vi.fn();
    render(
      <OwnerQuestionsPanel bridge={bridgeWith({ questions: [waiting] })}
                            projectId={PROJECT} onAnswer={onAnswer} />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Answer" }));
    expect(onAnswer).toHaveBeenCalledTimes(1);
    expect(onAnswer).toHaveBeenCalledWith(waiting);
  });

  it("says no questions are waiting when the list is empty", async () => {
    render(
      <OwnerQuestionsPanel bridge={bridgeWith({ questions: [] })}
                            projectId={PROJECT} onAnswer={() => {}} />,
    );

    expect(await screen.findByText(OWNER_QUESTIONS_EMPTY)).toBeTruthy();
    expect(screen.queryByText(/^Answered/)).toBeNull();
  });

  it("shows a calm notice when an older NEXUS has no owner-decisions route", async () => {
    render(
      <OwnerQuestionsPanel bridge={bridgeWith(null)}
                            projectId={PROJECT} onAnswer={() => {}} />,
    );

    expect(await screen.findByText(OWNER_QUESTIONS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a calm notice when the read fails, without an error", async () => {
    const bridge = bridgeWith({ questions: [] });
    bridge.ownerQuestions = async () => { throw new Error("HTTP 500: boom"); };
    render(<OwnerQuestionsPanel bridge={bridge} projectId={PROJECT} onAnswer={() => {}} />);

    expect(await screen.findByText(OWNER_QUESTIONS_READ_FAILED)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
