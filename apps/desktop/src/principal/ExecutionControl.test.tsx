import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ExecutionInfo, ExecutionRole } from "../api/types";
import { ExecutionControl } from "./ExecutionControl";

afterEach(cleanup);
const role = (over: Partial<ExecutionRole["reasoning_effort"]> = {}, extra: Partial<ExecutionRole> = {}): ExecutionRole => ({
  harness: "claude-code", harness_version_tested: "2.1.336", model_configured: "opus",
  reasoning_effort: { options: ["low", "medium", "high", "xhigh", "max"], model_default: "flag omitted: Opus 5.5 documents medium",
                      warnings: {}, current: null, scope: "session", change_in_session: "next_activation", confirmation: "none", ...over },
  last_applied: [{ control: "reasoning_effort", requested: null, requested_from: null,
                   applied: { value: null, via: null, state: "not_set" }, confirmed: { value: null, state: "unknown" } }], ...extra });
const info = (p: ExecutionRole, w: ExecutionRole = role({ options: [] }, { harness: null })): ExecutionInfo =>
  ({ project_id: "p1", roles: { principal: p, worker: w }, note: "" });

function setup(i: ExecutionInfo) {
  const b = new FakeBridge({ projects: [], snapshots: {}, events: {}, execution: { p1: i } });
  const sent: unknown[] = [];
  render(<ExecutionControl bridge={b} projectId="p1" role="principal" submit={(k, a) => { sent.push([k, a]); }} />);
  return { b, sent };
}

describe("execution control (D50, REC §3)", () => {
  it("shows Model default distinctly, lists exactly the manifest's options, and says confirmation is not reported", async () => {
    setup(info(role()));
    const pill = await screen.findByRole("button", { name: /Principal reasoning effort: Model default/ });
    fireEvent.click(pill);
    const opts = screen.getAllByRole("option").map((o) => o.textContent);
    expect(opts[0]).toContain("Model default");
    expect(opts[0]).toContain("documents medium");
    expect(opts.slice(1).map((t) => t?.split(" ")[0])).toEqual(["Low", "Medium", "High", "Extra", "Max"]);
    expect(screen.getByText("not reported by this harness")).toBeTruthy();
    expect(screen.getByText("no flag (model default)")).toBeTruthy();
    expect(screen.getByText(/next activation; the session is preserved/)).toBeTruthy();
  });

  it("sends set_execution with the exact token, or without value for Model default, and marks it pending", async () => {
    const { b, sent } = setup(info(role()));
    fireEvent.click(await screen.findByRole("button", { name: /reasoning effort/ }));
    await act(async () => { fireEvent.click(screen.getByRole("option", { name: /Extra high/ })); });
    expect(sent).toEqual([["set_execution", { role: "principal", control: "reasoning_effort", value: "xhigh" }]]);
    expect(screen.getByRole("button", { name: /Extra high \(pending\)/ })).toBeTruthy();
    b.data.execution!.p1 = info(role({ current: { value: "xhigh", level: "project", origin: "p1" } }));
    fireEvent.click(screen.getByRole("button", { name: /reasoning effort/ }));
    await act(async () => { fireEvent.click(screen.getByRole("option", { name: /Model default/ })); });
    expect(sent[1]).toEqual(["set_execution", { role: "principal", control: "reasoning_effort" }]);
  });

  it("is disabled when the harness declares no effort control (no fake options)", async () => {
    setup(info(role({ options: [] }, { harness: null })));
    const pill = await screen.findByRole("button", { name: /reasoning effort/ });
    expect((pill as HTMLButtonElement).disabled).toBe(true);
  });
});
