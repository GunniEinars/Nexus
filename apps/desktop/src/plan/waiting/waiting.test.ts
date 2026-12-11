// N33: why a task is waiting. Every rule, the conservative glob comparison, the rule order and the "Next in line"
// ordering are exercised directly on the pure function; no bridge is involved.
import { describe, expect, it } from "vitest";
import type { TaskView } from "../../api/types";
import { scopesOverlap, sharedScopePrefix, whyWaiting } from "./waiting";

function task(id: string, state: string, over: Partial<TaskView> = {}): TaskView {
  return {
    id, state, attempts: 0, branch: null, base: "main", worktree: null, depends_on: [],
    priority: 50, model: null, session_id: null, started: null, write_scope: null, ...over,
  };
}

describe("scopesOverlap", () => {
  it("matches a subtree pattern against a file inside it", () => {
    expect(scopesOverlap("src/a/**", "src/a/b.py")).toBe(true);
    expect(scopesOverlap("tests/**", "tests/test_x.py")).toBe(true);
  });

  it("does not match two unrelated subtrees", () => {
    expect(scopesOverlap("src/a/**", "src/b/**")).toBe(false);
    expect(scopesOverlap("src/a/**", "src/ab/**")).toBe(false);
  });

  it("compares literal paths exactly", () => {
    expect(scopesOverlap("src/a/b.py", "src/a/b.py")).toBe(true);
    expect(scopesOverlap("src/a/b.py", "src/a/c.py")).toBe(false);
  });

  it("treats a within-segment wildcard conservatively through its literal prefix", () => {
    expect(scopesOverlap("src/a/*.py", "src/a/b.py")).toBe(true);
    expect(scopesOverlap("src/a/*.py", "src/a/b.txt")).toBe(true);
    expect(scopesOverlap("src/*/x.py", "src/a/y.py")).toBe(true);
  });

  it("treats ** as any depth and ignores a leading ./", () => {
    expect(scopesOverlap("**", "anything/at/all.txt")).toBe(true);
    expect(scopesOverlap("./src/a/**", "src/a/b.py")).toBe(true);
  });

  it("never matches an empty pattern", () => {
    expect(scopesOverlap("", "src/a/**")).toBe(false);
  });
});

describe("sharedScopePrefix", () => {
  it("names the shared directory or the repository root", () => {
    expect(sharedScopePrefix("src/a/**", "src/a/b.py")).toBe("src/a");
    expect(sharedScopePrefix("tests/**", "tests/test_x.py")).toBe("tests");
    expect(sharedScopePrefix("src/a/*.py", "src/a/b.py")).toBe("src/a");
    expect(sharedScopePrefix("**", "src/a.py")).toBe(".");
  });
});

describe("whyWaiting: dependency rule", () => {
  it("waits for a dependency that is not merged yet", () => {
    const waiter = task("N33", "READY", { depends_on: ["N10"] });
    const dep = task("N10", "ACCEPTED");
    expect(whyWaiting(waiter, [waiter, dep], 4)).toBe("Waits for N10 to be merged");
  });

  it("treats a missing dependency as not merged", () => {
    const waiter = task("N33", "READY", { depends_on: ["N10"] });
    expect(whyWaiting(waiter, [waiter], 4)).toBe("Waits for N10 to be merged");
  });

  it("is not waiting when every dependency is merged and a worker is free", () => {
    const waiter = task("N33", "READY", { depends_on: ["N10"] });
    const dep = task("N10", "MERGED");
    expect(whyWaiting(waiter, [waiter, dep], 4)).toBeNull();
  });
});

describe("whyWaiting: write-scope rule", () => {
  it("waits for each active state that can still change the shared files", () => {
    for (const state of ["RUNNING", "WORKER_DONE", "REVIEWING", "ACCEPTED", "NEEDS_FIX"]) {
      const waiter = task("N33", "READY", { write_scope: ["src/a/**"] });
      const other = task("N40", state, { write_scope: ["src/a/b.py"] });
      expect(whyWaiting(waiter, [waiter, other], 4)).toBe("Waits for N40: both change src/a");
    }
  });

  it("names the shared folder for a tests subtree", () => {
    const waiter = task("N33", "READY", { write_scope: ["tests/**"] });
    const other = task("N40", "RUNNING", { write_scope: ["tests/test_x.py"] });
    expect(whyWaiting(waiter, [waiter, other], 4)).toBe("Waits for N40: both change tests");
  });

  it("ignores work that is already merged or cancelled, and non-overlapping scopes", () => {
    const waiter = task("N33", "READY", { write_scope: ["src/a/**"] });
    const merged = task("N40", "MERGED", { write_scope: ["src/a/b.py"] });
    const cancelled = task("N41", "CANCELLED", { write_scope: ["src/a/c.py"] });
    const elsewhere = task("N42", "RUNNING", { write_scope: ["src/b/**"] });
    expect(whyWaiting(waiter, [waiter, merged, cancelled, elsewhere], 4)).toBeNull();
  });

  it("ignores another waiting task's scope", () => {
    const waiter = task("N33", "READY", { write_scope: ["src/a/**"] });
    const other = task("N40", "READY", { write_scope: ["src/a/b.py"] });
    expect(whyWaiting(waiter, [waiter, other], 4)).toBeNull();
  });

  it("reports the first overlapping active task in snapshot order", () => {
    const waiter = task("N33", "READY", { write_scope: ["src/a/**"] });
    const first = task("N40", "REVIEWING", { write_scope: ["src/a/x.py"] });
    const second = task("N41", "RUNNING", { write_scope: ["src/a/y.py"] });
    expect(whyWaiting(waiter, [waiter, first, second], 4)).toBe("Waits for N40: both change src/a");
  });
});

describe("whyWaiting: worker-slot rule", () => {
  it("waits when every worker is busy", () => {
    const waiter = task("N33", "READY");
    const first = task("N40", "RUNNING");
    const second = task("N41", "RUNNING");
    expect(whyWaiting(waiter, [waiter, first, second], 2)).toBe("Waits for a free worker (2 of 2 busy)");
  });

  it("does not wait when a worker is free", () => {
    const waiter = task("N33", "READY");
    const first = task("N40", "RUNNING");
    expect(whyWaiting(waiter, [waiter, first], 2)).toBeNull();
  });

  it("stays unknown when the worker count is not reported", () => {
    const waiter = task("N33", "READY");
    const first = task("N40", "RUNNING");
    expect(whyWaiting(waiter, [waiter, first], null)).toBeNull();
  });
});

describe("whyWaiting: rule order", () => {
  it("reports an unmerged dependency before a scope overlap or a full pool", () => {
    const waiter = task("N33", "READY", { depends_on: ["N10"], write_scope: ["src/a/**"] });
    const dep = task("N10", "ACCEPTED", { write_scope: ["src/a/b.py"] });
    const running = task("N40", "RUNNING");
    expect(whyWaiting(waiter, [waiter, dep, running], 1)).toBe("Waits for N10 to be merged");
  });

  it("reports a scope overlap before a full pool", () => {
    const waiter = task("N33", "READY", { write_scope: ["src/a/**"] });
    const other = task("N40", "RUNNING", { write_scope: ["src/a/b.py"] });
    expect(whyWaiting(waiter, [waiter, other], 1)).toBe("Waits for N40: both change src/a");
  });
});

describe("whyWaiting: ordering", () => {
  const running = task("N1", "RUNNING");
  const next = task("N3", "READY", { priority: 10 });
  const middle = task("N4", "READY", { priority: 20 });
  const later = task("N5", "READY", { priority: 30 });
  const all = [running, later, next, middle];

  it("says Next in line for the lowest priority number when several tasks wait for a slot", () => {
    expect(whyWaiting(next, all, 1)).toBe("Next in line");
    expect(whyWaiting(middle, all, 1)).toBe("Waits for a free worker (1 of 1 busy)");
    expect(whyWaiting(later, all, 1)).toBe("Waits for a free worker (1 of 1 busy)");
  });

  it("says how many workers are busy when only one task waits", () => {
    expect(whyWaiting(next, [running, next], 1)).toBe("Waits for a free worker (1 of 1 busy)");
  });

  it("does not put a task with an unmerged dependency at the front of the line", () => {
    const blocked = task("N2", "READY", { priority: 1, depends_on: ["N10"] });
    const dep = task("N10", "ACCEPTED");
    expect(whyWaiting(blocked, [running, blocked, dep, next, middle], 1)).toBe("Waits for N10 to be merged");
    expect(whyWaiting(next, [running, blocked, dep, next, middle], 1)).toBe("Next in line");
  });
});

describe("whyWaiting: tasks that are not waiting", () => {
  it("answers null for running and finished tasks", () => {
    const running = task("N1", "RUNNING", { depends_on: ["N9"] });
    expect(whyWaiting(running, [running], 1)).toBeNull();
    const merged = task("N2", "MERGED");
    expect(whyWaiting(merged, [merged], 0)).toBeNull();
  });

  it("answers null for a null task", () => {
    expect(whyWaiting(null as unknown as TaskView, [], 1)).toBeNull();
  });
});
