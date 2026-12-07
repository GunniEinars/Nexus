// R13D: the Service Health panel renders the keeper, every service state, and the service interpreter. The reads go
// through the existing FakeBridge, and an older API without the route resolves to null instead of crashing.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ServicesInfo } from "../api/types";
import { BLOCKED_HINT, SERVICE_HEALTH_UNAVAILABLE, ServiceHealth, type ServiceHealthSource } from "./ServiceHealth";

const ALL_STATES: ServicesInfo = {
  keeper: {
    enabled: true,
    running: true,
    utc: "2026-12-07T01:00:00Z",
    services: {
      "supervisor:alpha": "ok",
      "supervisor:beta": "wait",
      "supervisor:gamma": "restart",
      api: "blocked",
    },
  },
  python: { path: "C:/nexus/runtime/python.exe", selected: "dedicated" },
};

function bridgeWith(servicesInfo: ServicesInfo | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, servicesInfo });
}

function chipFor(service: string): HTMLElement {
  const row = screen.getByText(service).closest("tr") as HTMLElement;
  return row.querySelector(".state-chip") as HTMLElement;
}

afterEach(cleanup);

describe("ServiceHealth", () => {
  it("renders the keeper state, every service status and the dedicated interpreter", async () => {
    render(<ServiceHealth bridge={bridgeWith(ALL_STATES)} />);

    expect(await screen.findByText("running")).toBeTruthy();
    expect(screen.getByText("enabled")).toBeTruthy();
    expect(screen.getByText("2026-12-07T01:00:00Z")).toBeTruthy();
    expect(screen.getByText("C:/nexus/runtime/python.exe")).toBeTruthy();
    expect(screen.getByText(/dedicated NEXUS Python/)).toBeTruthy();

    for (const name of ["supervisor:alpha", "supervisor:beta", "supervisor:gamma", "api"]) {
      expect(screen.getByText(name)).toBeTruthy();
    }

    // Signal 2 tones: ok emerald; wait and restart amber; blocked violet. Every state is visible.
    expect(chipFor("supervisor:alpha").textContent).toBe("ok");
    expect(chipFor("supervisor:alpha").className).toContain("tone-emerald");
    expect(chipFor("supervisor:beta").textContent).toBe("wait");
    expect(chipFor("supervisor:beta").className).toContain("tone-amber");
    expect(chipFor("supervisor:gamma").textContent).toBe("restart");
    expect(chipFor("supervisor:gamma").className).toContain("tone-amber");
    expect(chipFor("api").textContent).toBe("blocked");
    expect(chipFor("api").className).toContain("tone-violet");

    expect(screen.getByText(BLOCKED_HINT)).toBeTruthy();
  });

  it("shows the current interpreter as not dedicated", async () => {
    render(<ServiceHealth bridge={bridgeWith({
      ...ALL_STATES,
      python: { path: "C:/store/python.exe", selected: "current" },
    })} />);

    expect(await screen.findByText("C:/store/python.exe")).toBeTruthy();
    expect(screen.getByText(/not the dedicated one/)).toBeTruthy();
  });

  it("shows service health not available when the older API has no route", async () => {
    render(<ServiceHealth bridge={bridgeWith(null)} />);

    expect(await screen.findByText(SERVICE_HEALTH_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("shows service health not available when the read fails, without crashing", async () => {
    const failing: ServiceHealthSource = { services: async () => { throw new Error("HTTP 500: boom"); } };
    render(<ServiceHealth bridge={failing} />);

    expect(await screen.findByText(SERVICE_HEALTH_UNAVAILABLE)).toBeTruthy();
  });

  it("does not claim success for an unknown service state", async () => {
    const malformed = {
      ...ALL_STATES,
      keeper: { ...ALL_STATES.keeper, services: { "supervisor:alpha": "mystery" } },
    } as unknown as ServicesInfo;
    render(<ServiceHealth bridge={bridgeWith(malformed)} />);

    const chip = await screen.findByText("mystery");
    expect(chip.className).toContain("tone-slate");
    expect(chip.className).not.toContain("tone-emerald");
  });
});
