import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { FakeBridge } from "../api/bridge";
import { PRODUCT } from "../brand/brand";
import { AboutDialog, MAX_SPLASH_MS, MIN_SPLASH_MS, Splash } from "./Startup";

afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("NEXUS identity (D43)", () => {
  it("names the product NEXUS with its descriptive subtitle; internal name stays DCC", () => {
    expect(PRODUCT).toMatchObject({ name: "NEXUS", subtitle: "AI Development Command Center", internalName: "DCC" });
    expect(PRODUCT.windowTitle).toBe("NEXUS — AI Development Command Center");
  });

  it("splash waits for the first API answer, never less than the minimum, never more than the cap", () => {
    vi.useFakeTimers();
    const { rerender, container } = render(<Splash ready={false} status="Connecting to the local API…" />);
    expect(screen.getByText("Connecting to the local API…")).toBeTruthy();
    act(() => { vi.advanceTimersByTime(MIN_SPLASH_MS + 100); });
    expect(container.querySelector(".splash.leaving")).toBeNull();          // not ready yet: stays
    rerender(<Splash ready status="Loading projects…" />);
    expect(container.querySelector(".splash.leaving")).toBeTruthy();         // ready after the minimum: fades
    act(() => { vi.advanceTimersByTime(500); });
    expect(container.querySelector(".splash")).toBeNull();
    const second = render(<Splash ready={false} status="x" />);
    act(() => { vi.advanceTimersByTime(MAX_SPLASH_MS + 10); });
    expect(second.container.querySelector(".splash.leaving")).toBeTruthy();
    act(() => { vi.advanceTimersByTime(500); });
    expect(second.container.querySelector(".splash")).toBeNull();          // capped even if the API never answers
  });

  it("splash never hides the application or its controls", async () => {
    const sup = { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "r1" };
    const b = new FakeBridge({ projects: [{ id: "p1", name: "P", repo: null, base_branch: "main", supervisor: sup, event_store: true, head_seq: 0 }],
      snapshots: { p1: { api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: sup, tasks: [], tasks_source: "sqlite", runs: [],
        head_seq: 0, drift: [], lease: null, auth_hold: null, configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: false, source: "c" } } },
      events: { p1: [] } });
    render(<App bridge={b} />);
    expect(await screen.findByText("Needs attention")).toBeTruthy();
    expect(document.title).toBe("NEXUS — AI Development Command Center");
    fireEvent.click(screen.getByRole("button", { name: "About NEXUS" }));
    const about = screen.getByRole("dialog", { name: "About NEXUS" });
    expect(about.textContent).toContain("AI Development Command Center");
    expect(about.textContent).toContain("r1");
    expect(about.textContent).toContain("Start-menu and desktop shortcuts");
    expect(about.textContent).toContain("Settings → Update NEXUS");
  });

  it("About states connection truthfully", () => {
    render(<AboutDialog open onClose={() => undefined} runtime={null} apiReachable={false} />);
    expect(screen.getByText("not reachable")).toBeTruthy();
    expect(screen.getByText("not reported by the selected project")).toBeTruthy();
  });
});
