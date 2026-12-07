// R20A/D117: Settings → Operations. Renders the registry from a fixture, refuses a value outside the registry's
// bounds without posting, and applies only the changed keys through the owner-command path.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { RuntimeSettingsInfo } from "../api/types";
import { RUNTIME_SETTINGS_UNAVAILABLE, RuntimeSettings } from "./RuntimeSettings";

const PROJECT = "proj-alpha";

function settingsFixture(over: Partial<RuntimeSettingsInfo> = {}): RuntimeSettingsInfo {
  return {
    settings: [
      { key: "max_auto_retries", group: "recovery", type: "int",
        label: "Automatic retries after a fast failure", min: 0, max: 10, value: 3, default: 3 },
      { key: "stall_cpu_seconds", group: "recovery", type: "float",
        label: "CPU seconds below which a silent run counts as stalled", min: 0, max: 3600, value: 2.5, default: 2.5 },
      { key: "retry_backoff_seconds", group: "recovery", type: "int_list",
        label: "Wait before each automatic retry (s)", min: 10, max: 86400, max_len: 10,
        value: [120, 600, 1800], default: [120, 600, 1800] },
      { key: "network_probe_hosts", group: "recovery", type: "host_map",
        label: "Host probed per provider when a worker fails fast (host:port)", max_len: 12,
        value: { deepseek: "api.deepseek.com:443" }, default: { deepseek: "api.deepseek.com:443" } },
      { key: "auto_architect", group: "autonomy", type: "bool",
        label: "Wake the principal automatically when events wait", value: false, default: false },
      { key: "local_min_free_ram_gb", group: "resources", type: "int",
        label: "Do not start a local-model worker below this much free RAM (GB)", min: 0, max: 512, value: 4, default: 4 },
    ],
    groups: ["recovery", "autonomy", "resources"],
    applies: "next supervisor tick",
    ...over,
  };
}

function bridgeWith(info: RuntimeSettingsInfo | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {},
    runtimeSettingsInfo: { [PROJECT]: info } });
}

afterEach(cleanup);

describe("RuntimeSettings", () => {
  it("renders every registry entry grouped, with its label, effective value and default", async () => {
    const bridge = bridgeWith(settingsFixture());
    render(<RuntimeSettings bridge={bridge} projectId={PROJECT} />);

    const recovery = await screen.findByRole("region", { name: "Recovery" });
    expect(screen.getByRole("region", { name: "Autonomy" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "Resources" })).toBeTruthy();
    expect(within(recovery).getByText(/Automatic retries after a fast failure/)).toBeTruthy();
    expect(within(recovery).getByText(/effective 3 · default 3/)).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Resources" }))
      .getByText(/effective 4 · default 4/)).toBeTruthy();

    expect((screen.getByLabelText("Automatic retries after a fast failure (max_auto_retries)") as HTMLInputElement).value)
      .toBe("3");
    expect((screen.getByLabelText("CPU seconds below which a silent run counts as stalled (stall_cpu_seconds)") as HTMLInputElement).value)
      .toBe("2.5");
    expect((screen.getByLabelText("Wait before each automatic retry (s) (retry_backoff_seconds)") as HTMLInputElement).value)
      .toBe("120, 600, 1800");
    expect((screen.getByLabelText("Wake the principal automatically when events wait (auto_architect)") as HTMLInputElement).checked)
      .toBe(false);
    expect((screen.getByLabelText("Provider 1 for network_probe_hosts") as HTMLInputElement).value).toBe("deepseek");
    expect((screen.getByLabelText("Host:port 1 for network_probe_hosts") as HTMLInputElement).value)
      .toBe("api.deepseek.com:443");
  });

  it("refuses a value outside the registry's bounds without posting a command", async () => {
    const bridge = bridgeWith(settingsFixture());
    render(<RuntimeSettings bridge={bridge} projectId={PROJECT} />);

    const retries = await screen.findByLabelText("Automatic retries after a fast failure (max_auto_retries)");
    fireEvent.change(retries, { target: { value: "11" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply runtime settings" }));

    expect((await screen.findByRole("alert")).textContent).toContain("must be at most 10");
    expect(bridge.runtimeSettingCalls).toHaveLength(0);
    expect(bridge.submitted).toHaveLength(0);
  });

  it("applies only the changed keys with an optional reason and shows before → after", async () => {
    const bridge = bridgeWith(settingsFixture());
    render(<RuntimeSettings bridge={bridge} projectId={PROJECT} />);

    fireEvent.change(await screen.findByLabelText("Automatic retries after a fast failure (max_auto_retries)"),
      { target: { value: "5" } });
    fireEvent.click(screen.getByLabelText("Wake the principal automatically when events wait (auto_architect)"));
    fireEvent.change(screen.getByLabelText("Reason for the runtime settings change"),
      { target: { value: "owner tuned recovery" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply runtime settings" }));

    expect(await screen.findByText(/Applies on the next tick, no restart/)).toBeTruthy();
    expect(bridge.runtimeSettingCalls).toEqual([{
      projectId: PROJECT,
      settings: { max_auto_retries: 5, auto_architect: true },
      reason: "owner tuned recovery",
    }]);
    expect(bridge.submitted[0]).toMatchObject({
      kind: "set_runtime_settings",
      args: { settings: { max_auto_retries: 5, auto_architect: true }, reason: "owner tuned recovery" },
    });
    const notice = screen.getByRole("status");
    expect(notice.textContent).toContain("max_auto_retries: 3 → 5");
    expect(notice.textContent).toContain("auto_architect: Off → On");
  });

  it("shows the server's error text when the command is rejected", async () => {
    const bridge = bridgeWith(settingsFixture());
    bridge.runtimeSettingResults.push({ outcome: "rejected", message: "max_auto_retries is not allowed" });
    render(<RuntimeSettings bridge={bridge} projectId={PROJECT} />);

    fireEvent.change(await screen.findByLabelText("Automatic retries after a fast failure (max_auto_retries)"),
      { target: { value: "6" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply runtime settings" }));

    expect((await screen.findByRole("alert")).textContent).toContain("max_auto_retries is not allowed");
  });

  it("says so when an older API has no settings route", async () => {
    render(<RuntimeSettings bridge={bridgeWith(null)} projectId={PROJECT} />);
    expect(await screen.findByText(RUNTIME_SETTINGS_UNAVAILABLE)).toBeTruthy();
  });
});

// A small guard that the fixture and component stay in step: every entry type has a control.
describe("RuntimeSettings controls", () => {
  it("renders a control for each registry type", async () => {
    render(<RuntimeSettings bridge={bridgeWith(settingsFixture())} projectId={PROJECT} />);
    await waitFor(() => screen.getByRole("button", { name: "Apply runtime settings" }));
    expect(screen.getByRole("switch", { name: /auto_architect/ })).toBeTruthy();
    expect(screen.getAllByRole("spinbutton").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("textbox", { name: /retry_backoff_seconds/ })).toBeTruthy();
  });
});
