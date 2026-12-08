// R13D/R22A: the Service Health panel renders the keeper, every service state and the service interpreter, and (R22A)
// the NEXUS service controls. The reads go through the existing FakeBridge, and an older API without the route
// resolves to null instead of crashing. Controls are exercised with the fake launcher only.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ServicesInfo } from "../api/types";
import {
  AUTOSTART_EXPLANATION, AUTOSTART_LABEL, BLOCKED_HINT, SERVICE_HEALTH_UNAVAILABLE, ServiceHealth,
  type ServiceHealthSource,
} from "./ServiceHealth";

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

function bridgeWith(servicesInfo: ServicesInfo | null, over: {
  keeperInfo?: { enabled: boolean; running: boolean };
  autostartInfo?: boolean;
} = {}): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, servicesInfo, ...over });
}

function chipFor(service: string): HTMLElement {
  const row = screen.getByText(service).closest("tr") as HTMLElement;
  return row.querySelector(".state-chip") as HTMLElement;
}

function nexusKeeper(): HTMLElement {
  return screen.getByLabelText("NEXUS keeper");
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
    const failing: ServiceHealthSource = {
      services: async () => { throw new Error("HTTP 500: boom"); },
      serviceControl: async () => ({}),
    };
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

describe("ServiceHealth NEXUS services (R22A)", () => {
  it("shows the keeper state from keeper_status and enables it through the launcher", async () => {
    const bridge = bridgeWith(ALL_STATES, { keeperInfo: { enabled: false, running: false } });
    render(<ServiceHealth bridge={bridge} />);

    await waitFor(() => expect(within(nexusKeeper()).getByText("disabled · not running")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "Enable" }));

    expect(await screen.findByText("Keeper enabled")).toBeTruthy();
    expect(within(nexusKeeper()).getByText("enabled · running")).toBeTruthy();
    expect(bridge.serviceControlCalls).toContain("keeper_enable");
    expect(bridge.serviceControlCalls).toContain("keeper_status");
  });

  it("disables the keeper through the launcher", async () => {
    const bridge = bridgeWith(ALL_STATES, { keeperInfo: { enabled: true, running: true } });
    render(<ServiceHealth bridge={bridge} />);

    await waitFor(() => expect(within(nexusKeeper()).getByText("enabled · running")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Disable" }));

    expect(await screen.findByText("Keeper disabled")).toBeTruthy();
    expect(within(nexusKeeper()).getByText("disabled · not running")).toBeTruthy();
    expect(bridge.serviceControlCalls).toContain("keeper_disable");
  });

  it("toggles the sign-in start switch through autostart_on and autostart_off", async () => {
    const bridge = bridgeWith(ALL_STATES, { autostartInfo: false });
    render(<ServiceHealth bridge={bridge} />);

    const toggle = screen.getByRole("switch", { name: AUTOSTART_LABEL }) as HTMLInputElement;
    expect(screen.getByText(AUTOSTART_EXPLANATION)).toBeTruthy();
    await waitFor(() => expect(toggle.disabled).toBe(false));
    expect(toggle.checked).toBe(false);

    fireEvent.click(toggle);
    await waitFor(() => expect(toggle.checked).toBe(true));
    expect(bridge.serviceControlCalls).toContain("autostart_on");

    fireEvent.click(toggle);
    await waitFor(() => expect(toggle.checked).toBe(false));
    expect(bridge.serviceControlCalls).toContain("autostart_off");
    expect(bridge.serviceControlCalls.filter((a) => a === "autostart_on")).toHaveLength(1);
    expect(bridge.serviceControlCalls.filter((a) => a === "autostart_off")).toHaveLength(1);
  });

  it("starts and restarts the local API and shows the launcher result", async () => {
    const bridge = bridgeWith(ALL_STATES);
    render(<ServiceHealth bridge={bridge} />);
    await waitFor(() => expect(bridge.serviceControlCalls).toContain("autostart_status"));

    fireEvent.click(screen.getByRole("button", { name: "Start local API" }));
    expect(await screen.findByText("API starting")).toBeTruthy();
    expect(bridge.serviceControlCalls).toContain("api_start");

    fireEvent.click(screen.getByRole("button", { name: "Restart local API" }));
    expect(await screen.findByText("API restarting")).toBeTruthy();
    expect(bridge.serviceControlCalls).toContain("api_restart");
  });

  it("shows the launcher's error text when an action fails", async () => {
    const bridge = bridgeWith(ALL_STATES);
    bridge.serviceControlErrors.keeper_enable = "keeper: access denied";
    render(<ServiceHealth bridge={bridge} />);

    fireEvent.click(screen.getByRole("button", { name: "Enable" }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "keeper: access denied");
  });

  it("disables the buttons while an action is in flight", async () => {
    const bridge = bridgeWith(ALL_STATES);
    const original = bridge.serviceControl.bind(bridge);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    bridge.serviceControl = async (action) => {
      if (action === "keeper_enable") await pending;
      return original(action);
    };
    render(<ServiceHealth bridge={bridge} />);
    await waitFor(() => expect(bridge.serviceControlCalls).toContain("autostart_status"));

    fireEvent.click(screen.getByRole("button", { name: "Enable" }));
    const inFlight = await screen.findByRole("button", { name: "Enabling…" }) as HTMLButtonElement;
    expect(inFlight.disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Disable" }) as HTMLButtonElement).disabled).toBe(true);

    release();
    expect(await screen.findByText("Keeper enabled")).toBeTruthy();
  });
});
