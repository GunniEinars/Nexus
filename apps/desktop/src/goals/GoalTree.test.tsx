// R1B: the goal tree rendered from the bounded server-built hierarchy (`Bridge.goalTree`).
// Titles, criterion labels and blocked reasons are untrusted display data and must stay React text.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CommandKind, CriterionKind, Goal, GoalCriterion, GoalTreeNode, GoalTreeInfo, TaskView } from "../api/types";
import { GoalInspector } from "./GoalInspector";

const PROJECT = "p1";
const MALICIOUS = "<img src=x onerror=alert(1)>";

function makeGoal(id: string, overrides: Partial<Goal> = {}): Goal {
  return {
    goal_id: id, parent_id: null, level: "mission", title: `Goal ${id}`, outcome: "Outcome", state: "active",
    priority: 50, responsible: "owner", spec: {}, limits: {}, created_by: "owner",
    created_utc: "2026-12-05T10:00:00Z", updated_utc: "2026-12-05T10:00:00Z", completed_utc: null,
    blocked_reason: null, version: 1, criteria: [], depends_on: [], ...overrides,
  };
}

function makeCriterion(id: string, state: GoalCriterion["state"]): GoalCriterion {
  return { criterion_id: id, goal_id: "G1", kind: "owner_review" as CriterionKind, spec: { question: "ok?" },
           evidence: null, evaluated_utc: null, state };
}

function makeNode(id: string, overrides: Partial<GoalTreeNode> = {}): GoalTreeNode {
  return {
    goal_id: id, title: `Goal ${id}`, level: "mission", state: "active", parent_id: null,
    criteria: { total: 0, met: 0, items: [] }, depends_on: [], blocked_reason: null, children: [], ...overrides,
  };
}

const T1: TaskView = {
  id: "T1", state: "MERGED", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [], priority: 50,
  model: null, session_id: null, started: null, write_scope: null,
};

function renderTree(goals: Goal[], tree: GoalTreeInfo) {
  const bridge = new FakeBridge({
    projects: [], snapshots: {}, events: {},
    goals: { [PROJECT]: { goals, schema: "v4" } },
    goalTrees: { [PROJECT]: tree },
  });
  return render(<GoalInspector bridge={bridge} projectId={PROJECT} submit={vi.fn(async (_k: CommandKind) => {})}
                               tasks={[T1]} />);
}

afterEach(() => cleanup());

describe("GoalTree — server-built hierarchy", () => {
  const root = makeGoal("G1", {
    title: "Root goal", level: "project", state: "blocked", blocked_reason: "Waiting on the API key",
  });
  const child = makeGoal("G2", {
    title: "Child goal", parent_id: "G1", depends_on: ["G1"],
    criteria: [makeCriterion("C1", "satisfied"), makeCriterion("C2", "pending")],
  });
  const xss = makeGoal("G3", { title: MALICIOUS, parent_id: "G1", level: "task" });
  // The server nests G2 under G1 even though G2's own parent_id points there as well; G3 is a truncated leaf.
  const tree: GoalTreeInfo = {
    schema: "v4", count: 3, truncated: true,
    tree: [makeNode("G1", {
      title: "Root goal", level: "project", state: "blocked", blocked_reason: "Waiting on the API key",
      children: [makeNode("G2", {
        title: "Child goal", parent_id: "G1", depends_on: ["G1"],
        criteria: { total: 2, met: 1, items: [] },
        children: [makeNode("G3", { title: MALICIOUS, parent_id: "G2", level: "task" })],
      })],
    })],
  };

  it("renders nested nodes with level/state badges, progress, dependencies and the blocked reason", async () => {
    const { container } = renderTree([root, child, xss], tree);
    const rootEl = (await screen.findByText("Root goal")).closest("[data-goal-id]") as HTMLElement;
    expect(rootEl.dataset.goalId).toBe("G1");

    const badges = Array.from(rootEl.querySelectorAll(".badge")).map((b) => b.textContent);
    expect(badges).toEqual(["blocked", "project"]);              // state first, then the level badge
    expect(within(rootEl).getByText("Waiting on the API key")).toBeTruthy();

    const childEl = screen.getByText("Child goal").closest("[data-goal-id]") as HTMLElement;
    expect(within(childEl).getByText("1/2 criteria")).toBeTruthy();
    expect(within(childEl).getByText("G1")).toBeTruthy();        // dependency id
    expect(rootEl.closest("li")?.querySelector(".gi-children")?.contains(childEl.closest("li"))).toBe(true);

    expect(screen.getByText(/showing at most 500 goals/)).toBeTruthy();   // server truncation is disclosed
    expect(container.querySelector("img")).toBeNull();
  });

  it("collapses and expands with an aria-expanded button and stays keyboard reachable", async () => {
    renderTree([root, child, xss], tree);
    await screen.findByText("Root goal");
    const toggle = screen.getByRole("button", { name: "Collapse Root goal" });
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(toggle.tagName).toBe("BUTTON");                       // a focusable control

    fireEvent.click(toggle);
    expect(screen.queryByText("Child goal")).toBeNull();
    expect(screen.getByRole("button", { name: "Expand Root goal" }).getAttribute("aria-expanded")).toBe("false");

    fireEvent.click(screen.getByRole("button", { name: "Expand Root goal" }));
    expect(screen.getByText("Child goal")).toBeTruthy();
  });

  it("renders an untrusted title as text, never as HTML", async () => {
    const { container } = renderTree([root, child, xss], tree);
    await screen.findByText("Root goal");
    expect(screen.getByText(MALICIOUS)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
  });
});
