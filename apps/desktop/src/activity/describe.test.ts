import { describe, expect, it } from "vitest";
import type { DccEvent } from "../api/types";
import { describeEvent, groupActivity } from "./describe";

let seq = 0;
const ev = (kind: string, extra: Partial<DccEvent> = {}): DccEvent => ({
  seq: ++seq, event_id: `e${seq}`, kind, observed_at_utc: "2026-12-04T18:00:00Z", recorded_at_utc: "t", project_id: "p",
  mission_id: null, task_id: "Q3", attempt: 1, run_id: "Q3-1", source: "kilo", actor_role: "worker", actor_id: null,
  provider: "kilo", model: "deepseek/deepseek-flash", session_id: null, provenance: "provider_reported",
  visibility: "project_local", payload: {}, raw_ref: null, has_content: false, ...extra,
});

describe("activity language", () => {
  it("describes engineering meaning, not raw kinds", () => {
    expect(describeEvent(ev("task.transition", { payload: { from_state: "RUNNING", to_state: "WORKER_DONE" } })).title)
      .toBe("Worker Q3 handed back its work");
    expect(describeEvent(ev("task.transition", { payload: { from_state: "WORKER_DONE", to_state: "CONTINUE" } })).title)
      .toBe("Principal requested a correction on Q3");
    expect(describeEvent(ev("task.transition", { payload: { from_state: "RETRY_WAIT", to_state: "CONTINUE" } })).importance).toBe("low");
    expect(describeEvent(ev("task.transition", { payload: { to_state: "MERGED" } })).tone).toBe("emerald");
    const t = describeEvent(ev("test.result", { payload: { command: "pytest", passed: 12, failed: 1, exit_code: 1 } }));
    expect(t.title).toBe("Tests failed on Q3");
    expect(t.detail).toContain("reported by the worker");
    expect(describeEvent(ev("legacy.worker_stalled")).importance).toBe("high");
    expect(describeEvent(ev("legacy.worker_done")).importance).toBe("low");     // duplicate of the transition
    expect(describeEvent(ev("something.new")).importance).toBe("normal");        // unknown kinds stay visible
  });

  it("collapses consecutive low-level steps per actor but never hides important events", () => {
    const evs = [ev("tool.completed"), ev("usage.observed"), ev("step.completed"),
                 ev("task.transition", { payload: { to_state: "WORKER_DONE" } }),
                 ev("tool.completed", { task_id: "T2", run_id: "T2-1" }), ev("error.provider", { payload: { category: "rate_limit" } })];
    const g = groupActivity(evs);
    expect(g.map((x) => x.title)).toEqual(["Provider error: rate_limit", "Worker T2: Tool finished",
      "Worker Q3 handed back its work", "Worker Q3 worked through 3 steps"]);
    expect(g[3].raw.length).toBe(3);
    expect(groupActivity(evs, { includeLow: false }).map((x) => x.importance)).toEqual(["high", "high"]);
  });
});
