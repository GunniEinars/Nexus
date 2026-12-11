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

  it("collapses a supervisor and API stop/start burst inside two minutes into one deploy row", () => {
    const at = (s: number) => new Date(Date.parse("2026-12-04T18:00:00Z") + s * 1000).toISOString();
    const lifecycle = (kind: string, s: number) =>
      ev(kind, { actor_role: "supervisor", task_id: null, run_id: null, source: "supervisor", observed_at_utc: at(s) });
    const g = groupActivity([
      lifecycle("legacy.supervisor_stopped", 0),
      lifecycle("legacy.api_stopped", 5),
      lifecycle("legacy.api_started", 20),
      lifecycle("legacy.supervisor_started", 40),
    ]);

    expect(g).toHaveLength(1);
    expect(g[0].title).toBe("NEXUS was updated and restarted (2 services)");
    expect(g[0].detail).toBe("the supervisor and the local API");
    expect(g[0].count).toBe(4);
    expect(g[0].raw.map((e) => e.kind)).toEqual([
      "legacy.supervisor_stopped", "legacy.api_stopped", "legacy.api_started", "legacy.supervisor_started",
    ]);
  });

  it("names a burst of one service as one service", () => {
    const at = (s: number) => new Date(Date.parse("2026-12-04T18:00:00Z") + s * 1000).toISOString();
    const g = groupActivity([
      ev("api.stopped", { actor_role: "supervisor", task_id: null, run_id: null, observed_at_utc: at(0) }),
      ev("api.started", { actor_role: "supervisor", task_id: null, run_id: null, observed_at_utc: at(30) }),
    ]);
    expect(g).toHaveLength(1);
    expect(g[0].title).toBe("NEXUS was updated and restarted (1 service)");
  });

  it("keeps isolated restarts separate and never invents a deploy from a lone start or a wide gap", () => {
    const at = (s: number) => new Date(Date.parse("2026-12-04T18:00:00Z") + s * 1000).toISOString();
    const lifecycle = (kind: string, s: number) =>
      ev(kind, { actor_role: "supervisor", task_id: null, run_id: null, observed_at_utc: at(s) });

    // More than two minutes apart: two ordinary rows, newest first.
    const wide = groupActivity([lifecycle("legacy.supervisor_stopped", 0), lifecycle("legacy.supervisor_started", 300)]);
    expect(wide.map((x) => x.title)).toEqual(["Supervisor started", "Supervisor stopped"]);
    expect(wide.map((x) => x.count)).toEqual([1, 1]);

    // A boot only starts services (no stop), so nothing collapses into a deploy.
    const boot = groupActivity([lifecycle("legacy.keeper_started", 0), lifecycle("legacy.supervisor_started", 2)]);
    expect(boot.map((x) => x.title)).toEqual(["Supervisor started", "Keeper started"]);

    // An unrelated event between the stops and starts keeps both halves ordinary rows.
    const split = groupActivity([
      lifecycle("legacy.supervisor_stopped", 0),
      ev("task.created", { task_id: "T9", observed_at_utc: at(1) }),
      lifecycle("legacy.supervisor_started", 2),
    ]);
    expect(split.map((x) => x.title)).toEqual(["Supervisor started", "Task T9 planned", "Supervisor stopped"]);
  });
});
