import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";
import { FakeBridge } from "../api/bridge";
import type { Snapshot } from "../api/types";

afterEach(cleanup);
const sup = { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "r" };
const snap = (id: string): Snapshot => ({ api_version: 1, project_id: id, generated_at_utc: "t", supervisor: sup, tasks: [], tasks_source: "sqlite",
  runs: [], head_seq: 0, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: false, source: "c" } });
const proj = (id: string, name: string) => ({ id, name, repo: null, base_branch: "main", supervisor: sup, event_store: true, head_seq: 0 });

describe("project isolation in the shell (found in R6)", () => {
  it("a command submitted in one project is not shown, or polled, as another project's", async () => {
    const b = new FakeBridge({ projects: [proj("p1", "Alpha"), proj("p2", "Beta")], snapshots: { p1: snap("p1"), p2: snap("p2") },
                               events: { p1: [], p2: [] } });
    const polled: string[] = [];
    const orig = b.commandStatus.bind(b);
    b.commandStatus = async (pid: string, cid: string) => { polled.push(pid); return orig(pid, cid); };
    render(<App bridge={b} />);
    await screen.findByText("Needs attention");
    fireEvent.click(screen.getByRole("button", { name: /^Operations:/ }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Pause/ })); });
    expect(b.submitted).toMatchObject([{ projectId: "p1", kind: "pause" }]);
    expect(screen.getAllByText("accepted (not yet executed)").length).toBeGreaterThan(0);
    fireEvent.keyDown(window, { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: /^Project:/ }));
    await act(async () => { fireEvent.click(screen.getByRole("option", { name: /Beta/ })); });
    await screen.findByText(/Beta/, { selector: ".page-subtitle" });
    expect(screen.queryByText("accepted (not yet executed)")).toBeNull();      // not shown under Beta
    await act(async () => { await new Promise((r) => setTimeout(r, 1200)); });
    expect(polled.length).toBeGreaterThan(0);
    expect(new Set(polled)).toEqual(new Set(["p1"]));                          // still followed in its own project
    fireEvent.click(screen.getByRole("button", { name: /^Project:/ }));
    await act(async () => { fireEvent.click(screen.getByRole("option", { name: /Alpha/ })); });
    expect((await screen.findAllByText("accepted (not yet executed)")).length).toBeGreaterThan(0);
  }, 30_000);  // explicit budget: this test is CPU-heavy and failed only under machine load (owner-decisions #9)
});
