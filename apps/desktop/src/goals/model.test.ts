import { describe, expect, it } from "vitest";
import type {
  CriterionSpec,
  CriterionState,
  DccEvent,
  Goal,
  GoalCriterion,
  GoalLevel,
  GoalState,
} from "../api/types";
import {
  GOAL_ID_RE,
  goalEventsToNotifications,
  goalProgress,
  goalTree,
  isValidMandate,
  LIMIT_KEYS,
  LIMIT_LABELS,
  limitFields,
  MANDATE_ERROR,
  MANDATE_RE,
  MAX_CRITERIA,
  MAX_GOAL_TEXT,
  MAX_LIMIT_INTEGER,
  MAX_SPEC_VALUE,
  MAX_WALL_HOURS,
  missionTextForGoal,
  newGoalId,
  planApprovalText,
  progressText,
  specFields,
  stateTone,
  TASK_ID_RE,
  usageFields,
  validateGoalDraft,
  validateLimits,
  type GoalDraft,
  type GoalNode,
  type GoalUsage,
  type GoalWithUsage,
} from "./model";

function crit(kind: string, spec: Record<string, unknown>): CriterionSpec {
  return { kind, spec } as unknown as CriterionSpec;
}

function base(over: Partial<GoalDraft> = {}): GoalDraft {
  return { title: "Title", outcome: "Outcome", level: "mission", criteria: [crit("task_merged", { task: "T1" })], ...over };
}

function criterion(over: Partial<GoalCriterion> = {}): GoalCriterion {
  return {
    criterion_id: "c1",
    goal_id: "G-1",
    kind: "task_merged",
    spec: { task: "T1" },
    state: "pending",
    evidence: null,
    evaluated_utc: null,
    ...over,
  };
}

function goal(id: string, over: Partial<Goal> = {}): Goal {
  return {
    goal_id: id,
    parent_id: null,
    level: "mission",
    title: "title",
    outcome: "outcome",
    state: "active",
    priority: 50,
    responsible: "principal",
    spec: {},
    limits: {},
    created_by: "owner",
    created_utc: "2026-12-01T00:00:00Z",
    updated_utc: "2026-12-01T00:00:00Z",
    completed_utc: null,
    blocked_reason: null,
    version: 1,
    criteria: [],
    depends_on: [],
    ...over,
  };
}

function ev(seq: number, kind: string, payload: Record<string, unknown>): DccEvent {
  return {
    seq,
    event_id: `e${seq}`,
    kind,
    observed_at_utc: "2026-12-02T00:00:00Z",
    recorded_at_utc: "2026-12-02T00:00:00Z",
    project_id: "p1",
    mission_id: null,
    task_id: null,
    attempt: null,
    run_id: null,
    source: "test",
    actor_role: "supervisor",
    actor_id: null,
    provider: null,
    model: null,
    session_id: null,
    provenance: "supervisor_measured",
    visibility: "project_local",
    payload,
    raw_ref: null,
    has_content: false,
  };
}

function flatten(nodes: GoalNode[]): GoalNode[] {
  const out: GoalNode[] = [];
  const walk = (list: GoalNode[]) => {
    for (const node of list) {
      out.push(node);
      walk(node.children);
    }
  };
  walk(nodes);
  return out;
}

describe("newGoalId", () => {
  const fixed = new Date(Date.UTC(2026, 11, 5, 8, 24, 52));

  it("formats the UTC stamp and four lowercase hex characters", () => {
    expect(newGoalId(fixed, () => 0)).toBe("G-20261205T082452-0000");
    expect(newGoalId(fixed, () => 0.5)).toBe("G-20261205T082452-8000");
    expect(newGoalId(fixed, () => 0.999999)).toBe("G-20261205T082452-ffff");
  });

  it("always matches GOAL_ID_RE for a range of random values and is deterministic", () => {
    for (const r of [0, 0.0001, 0.1, 0.5, 0.75, 0.999999, 0.999999999, 1, -3, Number.NaN]) {
      const id = newGoalId(fixed, () => r);
      expect(GOAL_ID_RE.test(id)).toBe(true);
      expect(id).toMatch(/^G-\d{8}T\d{6}-[0-9a-f]{4}$/);
      expect(id.length).toBeLessThanOrEqual(64);
    }
    expect(newGoalId(fixed, () => 0.42)).toBe(newGoalId(fixed, () => 0.42));
  });
});

describe("validateGoalDraft", () => {
  it("accepts a fully valid draft with all four criterion kinds", () => {
    const draft = base({
      title: "Ship the goal model",
      outcome: "Pure helpers with tests",
      criteria: [
        crit("task_merged", { task: "G4A" }),
        crit("artifact", { path: "apps/desktop/src/goals/model.ts", sha256: "a".repeat(64) }),
        crit("verify_command", { name: "unit-tests" }),
        crit("owner_review", { question: "Does it meet the contract?" }),
      ],
      priority: 0,
      depends_on: ["G-OTHER"],
    });
    expect(validateGoalDraft(draft)).toEqual([]);
  });

  it("reports title and outcome limits, counting code points like Python len", () => {
    expect(validateGoalDraft(base({ title: "" }))).toContain("title must be 1..4000 characters");
    expect(validateGoalDraft(base({ title: "   " }))).toContain("title must be 1..4000 characters");
    expect(validateGoalDraft(base({ title: "x".repeat(MAX_GOAL_TEXT + 1) }))).toContain(
      "title must be 1..4000 characters",
    );
    expect(validateGoalDraft(base({ outcome: "\n\t" }))).toContain("outcome must be 1..4000 characters");
    expect(validateGoalDraft(base({ outcome: "x".repeat(MAX_GOAL_TEXT + 1) }))).toContain(
      "outcome must be 1..4000 characters",
    );
    // 4000 emoji are 8000 UTF-16 code units but 4000 code points, so they are valid.
    const emoji = "😀".repeat(MAX_GOAL_TEXT);
    expect(validateGoalDraft(base({ title: emoji }))).toEqual([]);
    expect(validateGoalDraft(base({ title: emoji + "😀" }))).toContain("title must be 1..4000 characters");
  });

  it("reports an invalid level", () => {
    expect(validateGoalDraft(base({ level: "galaxy" as GoalLevel }))).toContain(
      "level must be project, mission, worker or task",
    );
  });

  it("requires between 1 and 50 criteria", () => {
    expect(validateGoalDraft(base({ criteria: [] }))).toEqual([
      "a goal needs at least one criterion (completion is evidence-gated, D53)",
    ]);
    const many = Array.from({ length: MAX_CRITERIA + 1 }, () => crit("task_merged", { task: "T1" }));
    expect(validateGoalDraft(base({ criteria: many }))).toContain("at most 50 criteria");
  });

  it("validates each criterion kind with the backend messages", () => {
    expect(validateGoalDraft(base({ criteria: [crit("task_merged", {})] }))).toContain(
      "criterion 1: task_merged needs spec.task",
    );
    expect(validateGoalDraft(base({ criteria: [crit("task_merged", { task: "bad id!" })] }))).toContain(
      "criterion 1: task_merged needs spec.task",
    );
    expect(TASK_ID_RE.test("T1")).toBe(true);

    expect(validateGoalDraft(base({ criteria: [crit("owner_review", { question: "  " })] }))).toContain(
      "criterion 1: owner_review needs spec.question",
    );
    expect(validateGoalDraft(base({ criteria: [crit("owner_review", {})] }))).toContain(
      "criterion 1: owner_review needs spec.question",
    );

    expect(validateGoalDraft(base({ criteria: [crit("verify_command", {})] }))).toContain(
      "criterion 1: verify_command needs spec.name (an allow-listed verification)",
    );
    // Stricter than the backend: a blank name is rejected too.
    expect(validateGoalDraft(base({ criteria: [crit("verify_command", { name: "   " })] }))).toContain(
      "criterion 1: verify_command needs spec.name (an allow-listed verification)",
    );

    expect(validateGoalDraft(base({ criteria: [crit("unknown_kind", {})] }))).toContain(
      "criterion 1: unknown kind 'unknown_kind'",
    );
  });

  it("validates artifact paths strictly, including drive letters and empty paths", () => {
    const message = "criterion 1: artifact needs a relative spec.path inside the repository";
    for (const path of ["/abs/file.md", "\\server\\share", "a/../b", "../up", "", "   ", "C:\\x", "C:/x"]) {
      expect(validateGoalDraft(base({ criteria: [crit("artifact", { path })] }))).toContain(message);
    }
    expect(validateGoalDraft(base({ criteria: [crit("artifact", { path: "docs/ok.md" })] }))).toEqual([]);
  });

  it("validates an optional artifact sha256", () => {
    const message = "criterion 1: sha256 must be 64 hex characters";
    expect(validateGoalDraft(base({ criteria: [crit("artifact", { path: "a.md", sha256: "abc" })] }))).toContain(
      message,
    );
    expect(
      validateGoalDraft(base({ criteria: [crit("artifact", { path: "a.md", sha256: "z".repeat(64) })] })),
    ).toContain(message);
    expect(
      validateGoalDraft(base({ criteria: [crit("artifact", { path: "a.md", sha256: 5 })] })),
    ).toContain(message);
    expect(
      validateGoalDraft(base({ criteria: [crit("artifact", { path: "a.md", sha256: "b".repeat(64) })] })),
    ).toEqual([]);
  });

  it("numbers criterion errors from one", () => {
    const draft = base({
      criteria: [crit("task_merged", { task: "T1" }), crit("owner_review", { question: "" })],
    });
    expect(validateGoalDraft(draft)).toContain("criterion 2: owner_review needs spec.question");
  });

  it("validates priority as an integer in 0..1000 when given", () => {
    for (const priority of [-1, 1001, 1.5, Number.NaN]) {
      expect(validateGoalDraft(base({ priority }))).toContain("priority must be 0..1000");
    }
    expect(validateGoalDraft(base({ priority: 0 }))).toEqual([]);
    expect(validateGoalDraft(base({ priority: 1000 }))).toEqual([]);
  });

  it("validates depends_on goal ids", () => {
    expect(validateGoalDraft(base({ depends_on: ["G-1", "G.2"] }))).toEqual([]);
    expect(validateGoalDraft(base({ depends_on: ["bad id"] }))).toContain("depends_on must be goal ids");
    expect(validateGoalDraft(base({ depends_on: [1 as unknown as string] }))).toContain(
      "depends_on must be goal ids",
    );
  });
});

describe("mandate ids (GL7 / D87, R3C)", () => {
  it("accepts uppercase ids and rejects anything else (exactly the backend pattern)", () => {
    for (const ok of ["A", "PERSIST", "R2-X", "ABC-123-XYZ", "A" + "B".repeat(31)]) {
      expect(MANDATE_RE.test(ok)).toBe(true);
      expect(isValidMandate(ok)).toBe(true);
    }
    for (const bad of [
      "", "persist", "1ABC", "-ABC", "A".repeat(33), "PERSIST X", "PERSIST ", " PERSIST", "A_B", "PERSIST\n",
    ]) {
      expect(MANDATE_RE.test(bad)).toBe(false);
      expect(isValidMandate(bad)).toBe(false);
    }
    expect(isValidMandate(42)).toBe(false);
    expect(isValidMandate(undefined)).toBe(false);
  });

  it("validates the optional draft mandate and keeps an absent one valid (D26 both paths)", () => {
    expect(validateGoalDraft(base())).toEqual([]);
    expect(validateGoalDraft(base({ mandate: "PERSIST" }))).toEqual([]);
    expect(validateGoalDraft(base({ mandate: "R2-X" }))).toEqual([]);
    for (const mandate of ["persist", "1ABC", "A".repeat(33), "PERSIST X", "PERSIST "]) {
      expect(validateGoalDraft(base({ mandate }))).toContain(MANDATE_ERROR);
    }
  });
});

describe("goal limits (R4H)", () => {
  const now = new Date("2026-12-06T00:00:00Z");

  it("mirrors the backend LIMIT_KEYS exactly", () => {
    expect([...LIMIT_KEYS].sort()).toEqual([
      "deadline_utc",
      "max_activations",
      "max_continuations",
      "max_correction_cycles",
      "max_tokens",
      "max_wall_hours",
      "max_worker_runs",
    ]);
    expect(Object.keys(LIMIT_LABELS).sort()).toEqual([...LIMIT_KEYS].sort());
  });

  it("accepts a valid value for every limit (D26 legitimate path)", () => {
    expect(validateLimits({
      max_continuations: 1,
      max_activations: MAX_LIMIT_INTEGER,
      max_worker_runs: 5,
      max_tokens: 1000,
      max_wall_hours: 0.5,
      deadline_utc: "2026-12-07T00:00:00Z",
      max_correction_cycles: 2,
    }, now)).toEqual([]);
    expect(validateLimits({ deadline_utc: "2026-12-07T00:00:00.123Z" }, now)).toEqual([]);
  });

  it("accepts an absent or empty limits object", () => {
    expect(validateLimits(undefined, now)).toEqual([]);
    expect(validateLimits({}, now)).toEqual([]);
  });

  it("refuses non-positive, non-integer and too-large integer limits", () => {
    for (const key of ["max_continuations", "max_activations", "max_worker_runs", "max_tokens",
      "max_correction_cycles"] as const) {
      const message = `${key} must be a positive integer at most 1,000,000`;
      for (const value of [0, -1, 1.5, MAX_LIMIT_INTEGER + 1, Number.NaN, Number.POSITIVE_INFINITY, "5"]) {
        expect(validateLimits({ [key]: value }, now)).toContain(message);
      }
    }
  });

  it("validates max_wall_hours as a positive number at most 8760", () => {
    const message = `max_wall_hours must be a positive number at most ${MAX_WALL_HOURS}`;
    for (const value of [0, -0.5, MAX_WALL_HOURS + 0.1, Number.NaN, Number.POSITIVE_INFINITY, "2"]) {
      expect(validateLimits({ max_wall_hours: value }, now)).toContain(message);
    }
    expect(validateLimits({ max_wall_hours: MAX_WALL_HOURS }, now)).toEqual([]);
  });

  it("refuses a bad, local, impossible or past deadline", () => {
    const message = "deadline_utc must be an ISO-8601 UTC timestamp in the future";
    for (const value of [
      "not a date",
      "2026-12-07",
      "2026-12-07T00:00:00",
      "2026-12-07T00:00:00+00:00",
      "2026-02-30T00:00:00Z",
      "2026-12-06T00:00:00Z", // exactly now is not in the future
      "2026-12-05T23:59:59Z",
      42,
    ]) {
      expect(validateLimits({ deadline_utc: value }, now)).toContain(message);
    }
  });

  it("refuses unknown keys and a non-object limits value", () => {
    expect(validateLimits({ max_tokens: 5, unlimited: true }, now)).toContain("unknown limit 'unlimited'");
    expect(validateLimits("lots", now)).toEqual(["limits must be an object"]);
    expect(validateLimits([], now)).toEqual(["limits must be an object"]);
  });

  it("adds limit errors to validateGoalDraft without disturbing the other fields", () => {
    expect(validateGoalDraft(base({ limits: { max_tokens: 10 } }))).toEqual([]);
    expect(validateGoalDraft(base({ limits: { max_tokens: 0 } }))).toContain(
      "max_tokens must be a positive integer at most 1,000,000",
    );
    expect(validateGoalDraft(base({ limits: { deadline_utc: "2020-01-01T00:00:00Z" } }))).toContain(
      "deadline_utc must be an ISO-8601 UTC timestamp in the future",
    );
  });
});

describe("limitFields and usageFields (R4H)", () => {
  it("shows each present limit as labelled text in canonical order", () => {
    const g = goal("G-1", {
      limits: { max_tokens: "lots", max_continuations: 5, deadline_utc: "2026-12-07T00:00:00Z" },
    });
    expect(limitFields(g)).toEqual([
      { key: "max_continuations", label: "Max continuations", value: "5" },
      { key: "max_tokens", label: "Max tokens", value: "lots" },
      { key: "deadline_utc", label: "Deadline (UTC)", value: "2026-12-07T00:00:00Z" },
    ]);
  });

  it("includes an unknown stored key after the known keys and returns [] for an absent/empty/malformed limits", () => {
    const g = goal("G-1", { limits: { max_tokens: 1, custom: "kept" } });
    expect(limitFields(g).map((field) => field.key)).toEqual(["max_tokens", "custom"]);
    expect(limitFields(goal("G-1", { limits: {} }))).toEqual([]);
    expect(limitFields(goal("G-1", { limits: null as unknown as Record<string, unknown> }))).toEqual([]);
    expect(limitFields(goal("G-1", { limits: [] as unknown as Record<string, unknown> }))).toEqual([]);
  });

  it("renders untrusted limit values as bounded plain text", () => {
    const evil = "<img src=x onerror=alert(1)>";
    expect(limitFields(goal("G-1", { limits: { max_tokens: evil } }))[0].value).toBe(evil);
    const long = "x".repeat(500);
    const [field] = limitFields(goal("G-1", { limits: { max_tokens: long } }));
    expect(Array.from(field.value).length).toBe(MAX_SPEC_VALUE);
  });

  it("reads every consumption field when the API provides them", () => {
    const g: GoalWithUsage = {
      ...goal("G-1"),
      continuations_used: 2,
      continuation_cooldown_s: 900,
      no_progress_limit: 3,
      no_progress_streak: 1,
      next_eligible_utc: "2026-12-06T15:00:00Z",
    };
    expect(usageFields(g)).toEqual([
      { key: "continuations_used", label: "Continuations used", value: "2" },
      { key: "continuation_cooldown_s", label: "Continuation cooldown (s)", value: "900" },
      { key: "no_progress_limit", label: "No-progress limit", value: "3" },
      { key: "no_progress_streak", label: "No-progress streak", value: "1" },
      { key: "next_eligible_utc", label: "Next eligible (UTC)", value: "2026-12-06T15:00:00Z" },
    ]);
  });

  it("reports null for every absent consumption field, including zero and false as present", () => {
    expect(usageFields(goal("G-1")).every((field) => field.value === null)).toBe(true);
    expect(usageFields(null).every((field) => field.value === null)).toBe(true);
    const usage = { continuations_used: 0, no_progress_limit: false } as GoalUsage;
    expect(usageFields(usage).find((field) => field.key === "continuations_used")?.value).toBe("0");
    expect(usageFields(usage).find((field) => field.key === "no_progress_limit")?.value).toBe("false");
  });

  it("bounds untrusted consumption text and keeps it plain", () => {
    const evil = "<img src=x onerror=alert(1)>";
    const g: GoalWithUsage = { ...goal("G-1"), next_eligible_utc: evil, continuations_used: "y".repeat(500) };
    const fields = usageFields(g);
    expect(fields.find((field) => field.key === "next_eligible_utc")?.value).toBe(evil);
    expect(Array.from(fields.find((field) => field.key === "continuations_used")!.value ?? "").length).toBe(
      MAX_SPEC_VALUE,
    );
  });
});

describe("specFields (GL7 / D87, R3C)", () => {
  it("puts the linked mandate first as Mandate, then every other key sorted by key", () => {
    const g = goal("G-1", { spec: { phase: "third-wave", mandate: "PERSIST", batch: 3 } });
    expect(specFields(g)).toEqual([
      { key: "mandate", label: "Mandate", value: "PERSIST" },
      { key: "batch", label: "batch", value: "3" },
      { key: "phase", label: "phase", value: "third-wave" },
    ]);
  });

  it("returns nothing for an absent, empty or malformed spec", () => {
    expect(specFields(goal("G-1", { spec: {} }))).toEqual([]);
    expect(specFields({} as Goal)).toEqual([]);
    expect(specFields(undefined)).toEqual([]);
    expect(specFields(null)).toEqual([]);
    expect(specFields({ spec: [] as unknown as Record<string, unknown> })).toEqual([]);
  });

  it("shows non-string values as bounded JSON text and leaves string values as plain text", () => {
    const blob = { items: Array.from({ length: 200 }, (_, i) => `item-${i}`) };
    const [field] = specFields(goal("G-1", { spec: { blob } }));
    expect(field.value.startsWith("{")).toBe(true);
    expect(Array.from(field.value).length).toBeLessThanOrEqual(MAX_SPEC_VALUE);
    expect(field.value.length).toBeGreaterThan(0);

    const note = "y".repeat(500);
    expect(specFields(goal("G-1", { spec: { note } }))).toEqual([
      { key: "note", label: "note", value: note },
    ]);
  });

  it("keeps untrusted spec text as an unchanged plain string", () => {
    const evil = "<img src=x onerror=alert(1)>";
    expect(specFields(goal("G-1", { spec: { note: evil } }))[0].value).toBe(evil);
  });
});

describe("goalProgress and progressText", () => {
  it("counts satisfied, stale and failed criteria and the total", () => {
    const g = goal("G-1", {
      criteria: [
        criterion({ state: "satisfied" }),
        criterion({ state: "satisfied" }),
        criterion({ state: "stale" }),
        criterion({ state: "failed" }),
        criterion({ state: "pending" }),
      ],
    });
    expect(goalProgress(g)).toEqual({ satisfied: 2, total: 5, stale: 1, failed: 1 });
    expect(progressText(g)).toBe("2 of 5 criteria satisfied");
  });

  it("uses the singular noun for one criterion and the plural for zero", () => {
    expect(progressText(goal("G-1", { criteria: [criterion({ state: "satisfied" })] }))).toBe(
      "1 of 1 criterion satisfied",
    );
    expect(progressText(goal("G-1"))).toBe("0 of 0 criteria satisfied");
  });
});

describe("goalTree", () => {
  it("nests by parent_id and sorts every level", () => {
    const root = goal("P", { priority: 10 });
    const low = goal("C-LOW", { parent_id: "P", priority: 1 });
    const high = goal("C-HIGH", { parent_id: "P", priority: 99 });
    const grandchild = goal("G", { parent_id: "C-HIGH", priority: 50 });
    const tree = goalTree([grandchild, low, high, root]);
    expect(tree.map((n) => n.goal.goal_id)).toEqual(["P"]);
    expect(tree[0].children.map((n) => n.goal.goal_id)).toEqual(["C-HIGH", "C-LOW"]);
    expect(tree[0].children[0].children.map((n) => n.goal.goal_id)).toEqual(["G"]);
  });

  it("keeps an orphan at the root", () => {
    const orphan = goal("O", { parent_id: "MISSING" });
    const tree = goalTree([orphan]);
    expect(tree).toHaveLength(1);
    expect(tree[0].goal.goal_id).toBe("O");
  });

  it("orders roots by priority descending, then created_utc, then id", () => {
    const a = goal("B", { priority: 10, created_utc: "2026-01-01T00:00:00Z" });
    const b = goal("A", { priority: 10, created_utc: "2026-01-01T00:00:00Z" });
    const c = goal("C", { priority: 10, created_utc: "2026-02-01T00:00:00Z" });
    const d = goal("D", { priority: 99, created_utc: "2026-03-01T00:00:00Z" });
    expect(goalTree([a, b, c, d]).map((n) => n.goal.goal_id)).toEqual(["D", "A", "B", "C"]);
  });

  it("survives a parent cycle without looping or dropping goals", () => {
    const a = goal("A", { parent_id: "B" });
    const b = goal("B", { parent_id: "A" });
    const tree = goalTree([a, b]);
    const all = flatten(tree);
    expect(all).toHaveLength(2);
    expect(all.map((n) => n.goal.goal_id).sort()).toEqual(["A", "B"]);
  });

  it("treats a goal that is its own parent as a root", () => {
    const self = goal("S", { parent_id: "S" });
    const tree = goalTree([self]);
    expect(tree.map((n) => n.goal.goal_id)).toEqual(["S"]);
  });
});

describe("stateTone", () => {
  it("maps every goal and criterion state, and unknown to faint", () => {
    const goalCases: [GoalState, string][] = [
      ["active", "blue"],
      ["paused", "amber"],
      ["blocked", "rose"],
      ["complete", "emerald"],
      ["cancelled", "faint"],
    ];
    for (const [state, tone] of goalCases) expect(stateTone(state)).toBe(tone);
    const criterionCases: [CriterionState, string][] = [
      ["pending", "blue"],
      ["satisfied", "emerald"],
      ["failed", "rose"],
      ["stale", "amber"],
    ];
    for (const [state, tone] of criterionCases) expect(stateTone(state)).toBe(tone);
    expect(stateTone("something_new" as GoalState)).toBe("faint");
  });
});

describe("goalEventsToNotifications", () => {
  it("emits complete and blocked notifications ordered by seq", () => {
    const events = [
      ev(3, "goal.state", { goal_id: "G-B", state: "blocked", reason: "worker failed" }),
      ev(1, "goal.state", { goal_id: "G-A", state: "complete" }),
    ];
    expect(goalEventsToNotifications(events)).toEqual([
      { goalId: "G-A", kind: "complete", text: "Goal G-A complete", seq: 1 },
      { goalId: "G-B", kind: "blocked", text: "Goal G-B blocked: worker failed", seq: 3 },
    ]);
  });

  it("ignores other states, other event kinds and malformed payloads", () => {
    const events = [
      ev(1, "goal.state", { goal_id: "G-A", state: "active" }),
      ev(2, "goal.state", { goal_id: "G-A", state: "paused" }),
      ev(3, "goal.state", { goal_id: "G-A", state: "cancelled" }),
      ev(4, "task.transition", { goal_id: "G-A", state: "complete" }),
      ev(5, "goal.state", { state: "complete" }),
      ev(6, "goal.state", { goal_id: 7, state: "complete" }),
      ev(7, "goal.state", null as unknown as Record<string, unknown>),
    ];
    expect(goalEventsToNotifications(events)).toEqual([]);
  });

  it("truncates the reason to 200 code points and tolerates a missing or non-string reason", () => {
    const long = "x".repeat(300);
    const [truncated] = goalEventsToNotifications([
      ev(1, "goal.state", { goal_id: "G-1", state: "blocked", reason: long }),
    ]);
    expect(truncated.text).toBe(`Goal G-1 blocked: ${"x".repeat(200)}`);
    expect(goalEventsToNotifications([ev(1, "goal.state", { goal_id: "G-1", state: "blocked" })])[0].text).toBe(
      "Goal G-1 blocked",
    );
    expect(
      goalEventsToNotifications([ev(1, "goal.state", { goal_id: "G-1", state: "blocked", reason: 42 })])[0].text,
    ).toBe("Goal G-1 blocked");
  });
});

describe("missionTextForGoal", () => {
  const evil = "<img src=x onerror=alert(1)>";
  const allKinds: CriterionSpec[] = [
    crit("task_merged", { task: "T1" }),
    crit("artifact", { path: "docs/a.md", sha256: "c".repeat(64) }),
    crit("verify_command", { name: "unit-tests" }),
    crit("owner_review", { question: "Is this enough?" }),
  ];

  it("names the goal, restates the outcome and criteria, and defers completion to the evidence gate", () => {
    const text = missionTextForGoal({
      goal_id: "G-20261205T082452-0000",
      title: "Ship G4A",
      outcome: "The goal helpers exist.",
      criteria: allKinds,
    });
    expect(text).toContain("G-20261205T082452-0000");
    expect(text).toContain('("Ship G4A")');
    expect(text).toContain("The goal helpers exist.");
    expect(text).toContain("1. task T1 merged");
    expect(text).toContain(`2. artifact docs/a.md (sha256 ${"c".repeat(64)})`);
    expect(text).toContain("3. verification unit-tests passes");
    expect(text).toContain("4. owner review: Is this enough?");
    expect(text).toContain("NEXUS's evidence gate");
    expect(text).toContain("not by the principal");
    expect(text.trim().length).toBeGreaterThan(0);
  });

  it("stays within 20000 code points, truncating the outcome rather than the gate statement", () => {
    const text = missionTextForGoal({
      goal_id: "G-1",
      title: "T",
      outcome: "o".repeat(30000),
      criteria: allKinds,
    });
    expect(Array.from(text).length).toBeLessThanOrEqual(20000);
    expect(text).toContain("G-1");
    expect(text).toContain("NEXUS's evidence gate");
    expect(text).toContain("task T1 merged");
  });

  it("stays within 20000 code points even with very large criteria text", () => {
    const criteria = Array.from({ length: 50 }, (_, i) =>
      crit("owner_review", { question: `question ${i} `.repeat(500) }),
    );
    const text = missionTextForGoal({ goal_id: "G-1", title: "T", outcome: "Outcome", criteria });
    expect(Array.from(text).length).toBeLessThanOrEqual(20000);
    expect(text).toContain("G-1");
    expect(text).toContain("NEXUS's evidence gate");
    expect(text).toContain("owner review:");
  });

  it("keeps malicious text as an unchanged plain string", () => {
    const text = missionTextForGoal({
      goal_id: "G-1",
      title: evil,
      outcome: evil,
      criteria: [crit("owner_review", { question: evil })],
    });
    expect(text).toContain(evil);
    expect(text).toContain(`owner review: ${evil}`);
  });
});

describe("planApprovalText", () => {
  it("is the exact approval instruction", () => {
    expect(planApprovalText("M-123")).toBe("Approved: execute the plan you proposed in M-123 as a mission.");
  });
});

describe("untrusted text handling", () => {
  const evil = "<img src=x onerror=alert(1)>";

  it("accepts malicious title/outcome/question as plain validated text", () => {
    expect(
      validateGoalDraft(base({ title: evil, outcome: evil, criteria: [crit("owner_review", { question: evil })] })),
    ).toEqual([]);
  });

  it("keeps a malicious blocked reason unchanged in a notification", () => {
    const [note] = goalEventsToNotifications([
      ev(1, "goal.state", { goal_id: "G-1", state: "blocked", reason: evil }),
    ]);
    expect(note.text).toBe(`Goal G-1 blocked: ${evil}`);
  });
});
