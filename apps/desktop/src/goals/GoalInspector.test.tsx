import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CommandKind, CriterionKind, Goal, GoalCriterion, TaskView } from "../api/types";
import type { GoalUsage } from "./model";
import { GoalInspector } from "./GoalInspector";

const PROJECT = "p1";
const PENDING_TEXT = "Accepted by NEXUS — waiting for the supervisor";
const MALICIOUS = "<img src=x onerror=alert(1)>";

const T1: TaskView = {
  id: "T1", state: "MERGED", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [], priority: 50,
  model: null, session_id: null, started: null, write_scope: null,
};

function makeGoal(id: string, overrides: Partial<Goal> & Partial<GoalUsage> = {}): Goal & GoalUsage {
  return {
    goal_id: id, parent_id: null, level: "mission", title: `Goal ${id}`, outcome: "Outcome", state: "active",
    priority: 50, responsible: "owner", spec: {}, limits: {}, created_by: "owner",
    created_utc: "2026-12-05T10:00:00Z", updated_utc: "2026-12-05T10:00:00Z", completed_utc: null,
    blocked_reason: null, version: 1, criteria: [], depends_on: [], ...overrides,
  };
}

function makeCriterion(
  id: string,
  kind: CriterionKind,
  spec: Record<string, unknown>,
  overrides: Partial<GoalCriterion> = {},
): GoalCriterion {
  return {
    criterion_id: id, goal_id: "G1", kind, spec, state: "pending", evidence: null, evaluated_utc: null, ...overrides,
  };
}

function makeBridge(goals: Goal[], schema: "v4" | "pre-v4" = "v4"): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, goals: { [PROJECT]: { goals, schema } } });
}

function makeSubmit() {
  return vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => {});
}

type TestSubmit = (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;

function renderInspector(
  bridge: FakeBridge,
  submit: TestSubmit = makeSubmit(),
  projectId: string | null = PROJECT,
  autoPrincipal?: boolean | null,
) {
  return { submit, bridge, ...render(
    <GoalInspector bridge={bridge} projectId={projectId} submit={submit} tasks={[T1]} autoPrincipal={autoPrincipal} />,
  ) };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("GoalInspector — loading states", () => {
  it("shows a no-project state and does not load goals", () => {
    const bridge = makeBridge([]);
    const spy = vi.spyOn(bridge, "goals");
    renderInspector(bridge, makeSubmit(), null);
    expect(screen.getByText("Select a project to inspect goals.")).toBeTruthy();
    expect(spy).not.toHaveBeenCalled();
  });

  it("says so when the store predates goals and offers no action", async () => {
    renderInspector(makeBridge([], "pre-v4"));
    expect(await screen.findByText(
      "This project's store predates goals; goals are not available yet.",
    )).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("shows an empty state when the project has no goals", async () => {
    renderInspector(makeBridge([]));
    expect(await screen.findByText("No goals yet")).toBeTruthy();
  });

  it("shows a load error with Retry that reloads", async () => {
    const bridge = makeBridge([]);
    vi.spyOn(bridge, "goals").mockRejectedValueOnce(new Error("store unavailable"));
    renderInspector(bridge);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("store unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No goals yet")).toBeTruthy();
  });
});

describe("GoalInspector — tree and criteria", () => {
  it("renders nested goals and orphans with badges, progress, priority, blocked reason and dependencies", async () => {
    const root = makeGoal("G1", {
      title: "Root goal",
      priority: 80,
      state: "blocked",
      blocked_reason: "Waiting on the API key",
      depends_on: ["G0"],
      criteria: [
        makeCriterion("C1", "task_merged", { task: "T1" }, { state: "satisfied" }),
        makeCriterion("C2", "owner_review", { question: "Ship?" }, { state: "pending" }),
      ],
    });
    const child = makeGoal("G2", { title: "Child goal", parent_id: "G1" });
    const orphan = makeGoal("G3", { title: "Orphan goal", parent_id: "missing-parent" });
    const { container } = renderInspector(makeBridge([root, child, orphan]));

    expect(await screen.findByText("Root goal")).toBeTruthy();
    const rootEl = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    expect(rootEl.querySelector(".badge")?.className).toContain("tone-rose");
    expect(within(rootEl).getByText("blocked")).toBeTruthy();
    expect(within(rootEl).getByText("1/2 criteria")).toBeTruthy();
    expect(within(rootEl).getByText(/Priority: 80/)).toBeTruthy();
    expect(within(rootEl).getByText("Waiting on the API key")).toBeTruthy();
    expect(within(rootEl).getByText("G0")).toBeTruthy();

    expect(screen.getByText("Child goal")).toBeTruthy();
    expect(screen.getByText("Orphan goal")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Collapse Root goal" }));
    expect(screen.queryByText("Child goal")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Expand Root goal" }));
    expect(screen.getByText("Child goal")).toBeTruthy();
  });

  it("shows evidence for every criterion kind and keeps output_tail collapsed as text", async () => {
    const sha = "a".repeat(64);
    const goal = makeGoal("G1", {
      title: "Evidence goal",
      criteria: [
        makeCriterion("C1", "task_merged", { task: "T1" }, {
          state: "satisfied",
          evaluated_utc: "2026-12-05T11:00:00Z",
          evidence: { task: "T1", check: "merge_commit", state_seen: "MERGED" },
        }),
        makeCriterion("C2", "artifact", { path: "dist/app.zip", sha256: sha }, {
          evidence: { path: "dist/app.zip", base: "main", sha256: sha, check: "sha256" },
        }),
        makeCriterion("C3", "verify_command", { name: "pytest" }, {
          state: "failed",
          evidence: {
            name: "pytest", exit_code: 1, duration_s: 2.5, check: "exit_zero", output_tail: MALICIOUS,
            extra_note: "kept",
          },
        }),
        makeCriterion("C4", "owner_review", { question: "Ship it?" }),
      ],
    });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("Evidence goal");

    const c1 = container.querySelector<HTMLElement>('[data-criterion-id="C1"]')!;
    expect(within(c1).getByText("T1")).toBeTruthy();
    expect(within(c1).getByText("merge_commit")).toBeTruthy();
    expect(within(c1).getAllByText("MERGED").length).toBeGreaterThan(0);
    expect(within(c1).getByText(/Task state:/)).toBeTruthy();

    const c2 = container.querySelector<HTMLElement>('[data-criterion-id="C2"]')!;
    expect(within(c2).getAllByText("dist/app.zip").length).toBeGreaterThan(0);
    expect(within(c2).getByText("main")).toBeTruthy();
    expect(within(c2).getAllByText(sha).length).toBeGreaterThan(0);

    const c3 = container.querySelector<HTMLElement>('[data-criterion-id="C3"]')!;
    expect(within(c3).getByText("exit_zero")).toBeTruthy();
    expect(within(c3).getByText("1")).toBeTruthy();
    expect(within(c3).getByText("2.5")).toBeTruthy();
    expect(within(c3).getByText("kept")).toBeTruthy();

    const details = c3.querySelector<HTMLDetailsElement>("details.gi-output")!;
    expect(details.hasAttribute("open")).toBe(false);
    expect(within(details).getByText("Output (untrusted output)")).toBeTruthy();
    fireEvent.click(within(details).getByText("Output (untrusted output)"));
    expect(details.hasAttribute("open")).toBe(true);
    const pre = details.querySelector("pre")!;
    expect(pre.textContent).toBe(MALICIOUS);
    expect(pre.querySelector("img")).toBeNull();
    expect(container.querySelector("img")).toBeNull();

    const c4 = container.querySelector<HTMLElement>('[data-criterion-id="C4"]')!;
    expect(within(c4).getByText("No evidence yet")).toBeTruthy();
    expect(within(c4).getByText("Ship it?")).toBeTruthy();
  });
});

describe("GoalInspector — goal spec fields (R3C)", () => {
  it("shows the linked mandate as monospace and every other spec field as labelled text", async () => {
    const goal = makeGoal("G1", {
      title: "Spec goal",
      spec: { mandate: "PERSIST", phase: "third-wave", batch: 3 },
    });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("Spec goal");

    const el = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    expect(within(el).getByText("Mandate")).toBeTruthy();
    const mandate = el.querySelector<HTMLElement>('[data-spec-key="mandate"] dd')!;
    expect(mandate.textContent).toBe("PERSIST");
    expect(mandate.className).toContain("mono");

    expect(el.querySelector<HTMLElement>('[data-spec-key="phase"] dt')?.textContent).toBe("phase");
    expect(el.querySelector<HTMLElement>('[data-spec-key="phase"] dd')?.textContent).toBe("third-wave");
    expect(el.querySelector<HTMLElement>('[data-spec-key="batch"] dt')?.textContent).toBe("batch");
    expect(el.querySelector<HTMLElement>('[data-spec-key="batch"] dd')?.textContent).toBe("3");
  });

  it("shows no spec block for an empty or absent spec (D26 refused path)", async () => {
    const goal = makeGoal("G1", { title: "No spec goal", spec: {} });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("No spec goal");
    expect(container.querySelector(".gi-spec")).toBeNull();
    expect(screen.queryByText("Mandate")).toBeNull();
  });

  it("renders spec values as text: no HTML and no links built from them", async () => {
    const goal = makeGoal("G1", {
      title: "Untrusted spec goal",
      spec: { mandate: "PERSIST", note: MALICIOUS, url: "https://example.test/x" },
    });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("Untrusted spec goal");

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector(".gi-spec a")).toBeNull();
    const el = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    expect(el.querySelector<HTMLElement>('[data-spec-key="note"] dd')?.textContent).toBe(MALICIOUS);
    expect(el.querySelector<HTMLElement>('[data-spec-key="url"] dd')?.textContent).toBe("https://example.test/x");
  });
});

describe("GoalInspector — budget and limits (R4H)", () => {
  it("shows every present limit as labelled text and states that consumption is not reported", async () => {
    const goal = makeGoal("G1", {
      title: "Budget goal",
      limits: { max_continuations: 5, max_wall_hours: 2.5, deadline_utc: "2026-12-31T00:00:00Z" },
    });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("Budget goal");

    const el = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    expect(within(el).getByText("Budget and limits")).toBeTruthy();
    expect(el.querySelector<HTMLElement>('[data-limit-key="max_continuations"] dt')?.textContent).toBe(
      "Max continuations",
    );
    expect(el.querySelector<HTMLElement>('[data-limit-key="max_continuations"] dd')?.textContent).toBe("5");
    expect(el.querySelector<HTMLElement>('[data-limit-key="max_wall_hours"] dd')?.textContent).toBe("2.5");
    expect(el.querySelector<HTMLElement>('[data-limit-key="deadline_utc"] dt')?.textContent).toBe(
      "Deadline (UTC)",
    );
    expect(el.querySelector<HTMLElement>('[data-limit-key="deadline_utc"] dd')?.textContent).toBe(
      "2026-12-31T00:00:00Z",
    );
    expect(el.querySelector('[data-limit-key="max_tokens"]')).toBeNull();
    expect(within(el).getAllByText("not reported by the API")).toHaveLength(5);
  });

  it("shows consumption when the API provides it and no-limits text when none are set", async () => {
    const goal = makeGoal("G1", {
      title: "Usage goal",
      limits: {},
      continuations_used: 2,
      continuation_cooldown_s: 900,
      no_progress_limit: 3,
      no_progress_streak: 1,
      next_eligible_utc: "2026-12-06T15:00:00Z",
    });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("Usage goal");

    const el = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    expect(within(el).getByText("No limits set")).toBeTruthy();
    expect(el.querySelector<HTMLElement>('[data-usage-key="continuations_used"] dd')?.textContent).toBe("2");
    expect(el.querySelector<HTMLElement>('[data-usage-key="continuation_cooldown_s"] dd')?.textContent).toBe(
      "900",
    );
    expect(el.querySelector<HTMLElement>('[data-usage-key="no_progress_limit"] dd')?.textContent).toBe("3");
    expect(el.querySelector<HTMLElement>('[data-usage-key="no_progress_streak"] dd')?.textContent).toBe("1");
    expect(el.querySelector<HTMLElement>('[data-usage-key="next_eligible_utc"] dd')?.textContent).toBe(
      "2026-12-06T15:00:00Z",
    );
    expect(within(el).queryByText("not reported by the API")).toBeNull();
  });

  it("renders untrusted limit and consumption values as bounded text, never HTML", async () => {
    const goal = makeGoal("G1", {
      title: "Untrusted budget goal",
      limits: { max_tokens: MALICIOUS },
      next_eligible_utc: MALICIOUS,
      continuations_used: "z".repeat(500),
    });
    const { container } = renderInspector(makeBridge([goal]));
    await screen.findByText("Untrusted budget goal");

    const el = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    expect(el.querySelector<HTMLElement>('[data-limit-key="max_tokens"] dd')?.textContent).toBe(MALICIOUS);
    expect(el.querySelector<HTMLElement>('[data-usage-key="next_eligible_utc"] dd')?.textContent).toBe(MALICIOUS);
    const used = el.querySelector<HTMLElement>('[data-usage-key="continuations_used"] dd')?.textContent ?? "";
    expect(Array.from(used).length).toBe(300);
    expect(container.querySelector(".gi-budget img")).toBeNull();
  });
});

describe("GoalInspector — commands", () => {
  it("sends owner_review accept with a note and reject without one", async () => {
    const goal = makeGoal("G1", {
      criteria: [
        makeCriterion("C1", "owner_review", { question: "First?" }),
        makeCriterion("C2", "owner_review", { question: "Second?" }),
      ],
    });
    const submit = makeSubmit();
    const { container } = renderInspector(makeBridge([goal]), submit);
    await screen.findByText("Goal G1");

    const c1 = container.querySelector<HTMLElement>('[data-criterion-id="C1"]')!;
    fireEvent.change(within(c1).getByLabelText("Note for C1"), { target: { value: "Looks good" } });
    fireEvent.click(within(c1).getByRole("button", { name: "Accept" }));
    await waitFor(() => expect(submit).toHaveBeenCalledWith("goal_review", {
      goal: "G1", criterion: "C1", decision: "accept", note: "Looks good",
    }));

    const c2 = container.querySelector<HTMLElement>('[data-criterion-id="C2"]')!;
    fireEvent.click(within(c2).getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(submit).toHaveBeenCalledWith("goal_review", {
      goal: "G1", criterion: "C2", decision: "reject",
    }));
  });

  it("guards a click burst to one submit", async () => {
    const goal = makeGoal("G1", {
      criteria: [makeCriterion("C1", "owner_review", { question: "First?" })],
    });
    const submit = makeSubmit();
    const { container } = renderInspector(makeBridge([goal]), submit);
    await screen.findByText("Goal G1");
    const c1 = container.querySelector<HTMLElement>('[data-criterion-id="C1"]')!;
    const accept = within(c1).getByRole("button", { name: "Accept" });
    fireEvent.click(accept);
    fireEvent.click(accept);
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
  });

  it("pauses with a reason and resumes a paused goal", async () => {
    const active = makeGoal("G1", { title: "Active goal" });
    const paused = makeGoal("G2", { title: "Paused goal", state: "paused" });
    const submit = makeSubmit();
    const { container } = renderInspector(makeBridge([active, paused]), submit);
    await screen.findByText("Active goal");

    const activeEl = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    fireEvent.change(within(activeEl).getByLabelText("Pause reason for G1"), { target: { value: "waiting on review" } });
    fireEvent.click(within(activeEl).getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(submit).toHaveBeenCalledWith("goal_pause", {
      goal: "G1", reason: "waiting on review",
    }));

    const pausedEl = container.querySelector<HTMLElement>('[data-goal-id="G2"]')!;
    fireEvent.click(within(pausedEl).getByRole("button", { name: "Resume" }));
    await waitFor(() => expect(submit).toHaveBeenCalledWith("goal_resume", { goal: "G2" }));
  });

  it("cancels only after the confirmation dialog is confirmed", async () => {
    const goal = makeGoal("G1", { title: "Cancel me" });
    const submit = makeSubmit();
    const { container } = renderInspector(makeBridge([goal]), submit);
    await screen.findByText("Cancel me");
    const goalEl = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;

    fireEvent.click(within(goalEl).getByRole("button", { name: "Cancel goal" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(submit).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(submit).not.toHaveBeenCalled();

    fireEvent.click(within(goalEl).getByRole("button", { name: "Cancel goal" }));
    fireEvent.change(screen.getByLabelText("Cancel reason for G1"), { target: { value: "superseded" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm cancel" }));
    await waitFor(() => expect(submit).toHaveBeenCalledWith("goal_cancel", {
      goal: "G1", reason: "superseded",
    }));
  });

  it("edits with the goal version and only the changed fields", async () => {
    const goal = makeGoal("G1", {
      title: "Old title", outcome: "Old outcome", priority: 10, version: 3,
    });
    const submit = makeSubmit();
    renderInspector(makeBridge([goal]), submit);
    await screen.findByText("Old title");

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    const save = screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("Edit priority for G1"), { target: { value: "" } });
    expect((screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("Edit priority for G1"), { target: { value: "42" } });
    expect((screen.getByRole("button", { name: "Save changes" }) as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(submit).toHaveBeenCalledWith("goal_edit", {
      goal: "G1", version: 3, priority: 42,
    }));
    await waitFor(() => expect(screen.queryByLabelText("Edit title for G1")).toBeNull());
  });

  it("shows the pending line after a submit and keeps inputs plus an alert when submit rejects", async () => {
    const goal = makeGoal("G1", {
      criteria: [makeCriterion("C1", "owner_review", { question: "Ship?" })],
    });
    const submit = makeSubmit();
    const { container } = renderInspector(makeBridge([goal]), submit);
    await screen.findByText("Goal G1");

    const c1 = container.querySelector<HTMLElement>('[data-criterion-id="C1"]')!;
    fireEvent.click(within(c1).getByRole("button", { name: "Accept" }));
    expect(await screen.findByText(PENDING_TEXT)).toBeTruthy();
  });

  it("keeps the review note and shows the submit error when the command rejects", async () => {
    const goal = makeGoal("G1", {
      criteria: [makeCriterion("C1", "owner_review", { question: "Ship?" })],
    });
    const submit = vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => {
      throw new Error("rejected by NEXUS");
    });
    const { container } = renderInspector(makeBridge([goal]), submit);
    await screen.findByText("Goal G1");

    const c1 = container.querySelector<HTMLElement>('[data-criterion-id="C1"]')!;
    const note = within(c1).getByLabelText("Note for C1") as HTMLInputElement;
    fireEvent.change(note, { target: { value: "keep me" } });
    fireEvent.click(within(c1).getByRole("button", { name: "Accept" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("rejected by NEXUS");
    expect(note.value).toBe("keep me");
    expect(screen.queryByText(PENDING_TEXT)).toBeNull();
  });

  it("has no complete or mark-done control", async () => {
    const complete = makeGoal("G1", { title: "Complete goal", state: "complete", version: 2 });
    const active = makeGoal("G2", { title: "Active goal" });
    renderInspector(makeBridge([complete, active]));
    await screen.findByText("Complete goal");
    for (const button of screen.queryAllByRole("button")) {
      const name = button.getAttribute("aria-label") ?? button.textContent ?? "";
      expect(name).not.toMatch(/complete|mark done/i);
    }
  });
});

describe("GoalInspector — automatic activation off (H2)", () => {
  const NOTICE = "Goals are saved but will not be worked on automatically while continuation is off "
    + "(Settings → Runtime).";

  it("says goals will not be worked on automatically when the automatic principal is off", async () => {
    renderInspector(makeBridge([makeGoal("G1")]), makeSubmit(), PROJECT, false);
    expect(await screen.findByText("Goal G1")).toBeTruthy();
    expect(screen.getByText(NOTICE)).toBeTruthy();
  });

  it("shows no notice when activation is on or the value is unknown", async () => {
    const on = renderInspector(makeBridge([makeGoal("G1")]), makeSubmit(), PROJECT, true);
    expect(await screen.findByText("Goal G1")).toBeTruthy();
    expect(screen.queryByText(NOTICE)).toBeNull();
    on.unmount();

    renderInspector(makeBridge([makeGoal("G1")]), makeSubmit(), PROJECT, null);
    expect(await screen.findByText("Goal G1")).toBeTruthy();
    expect(screen.queryByText(NOTICE)).toBeNull();
  });
});

describe("GoalInspector — polling", () => {
  it("polls every 5 s and stops after unmount", async () => {
    vi.useFakeTimers();
    const bridge = makeBridge([makeGoal("G1")]);
    const spy = vi.spyOn(bridge, "goals");
    const view = renderInspector(bridge);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(spy).toHaveBeenCalledTimes(1);

    await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    expect(spy).toHaveBeenCalledTimes(2);

    view.unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("clears the pending line when a poll shows a supervisor write", async () => {
    vi.useFakeTimers();
    const goal = makeGoal("G1", { state: "paused" });
    const bridge = makeBridge([goal]);
    const submit = makeSubmit();
    const { container } = renderInspector(bridge, submit);

    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    const goalEl = container.querySelector<HTMLElement>('[data-goal-id="G1"]')!;
    await act(async () => {
      fireEvent.click(within(goalEl).getByRole("button", { name: "Resume" }));
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(screen.getByText(PENDING_TEXT)).toBeTruthy();

    goal.version = 2;
    goal.updated_utc = "2026-12-05T10:05:00Z";
    await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    expect(screen.queryByText(PENDING_TEXT)).toBeNull();
  });
});
