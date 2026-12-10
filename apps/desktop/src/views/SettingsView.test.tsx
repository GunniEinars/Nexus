import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CredentialService, ProvidersInfo, RuntimeSettingsInfo, Snapshot } from "../api/types";
import type { Shortcut } from "../shell/preferences";
import { SettingsView } from "./SettingsView";

const snapshot: Snapshot = {
  api_version: 1,
  project_id: "p1",
  generated_at_utc: "2026-12-04T00:00:00Z",
  supervisor: { running: true, pid: 42, last_tick: null, paused: false, stop_requested: false, runtime: "abc" },
  tasks: [],
  tasks_source: "sqlite (authoritative)",
  runs: [],
  head_seq: null,
  drift: null,
  lease: null,
  auth_hold: null,
  configured: {
    worker_model: "deepseek/deepseek-flash",
    architect_model: "claude-opus-5-5",
    max_workers: 3,
    auto_architect: false,
    source: "configuration, not an observation",
  },
};

const shortcuts: Shortcut[] = [
  { keys: ["Ctrl", "K"], action: "Command palette" },
  { keys: ["Alt", "1"], action: "Mission Control" },
];

const runtimeSettings: RuntimeSettingsInfo = {
  settings: [
    { key: "auto_architect", group: "autonomy", type: "bool",
      label: "Automatic principal", value: false, default: false },
  ],
  groups: ["autonomy"],
  applies: "next supervisor tick",
};

const providersInfo: ProvidersInfo = {
  providers: [
    { provider: "deepseek", mode: "paid_capped", configured_mode: "paid_capped", mechanism: "prepaid",
      budgets: { daily: 20 }, models: ["deepseek-chat"], problems: [] },
  ],
  legacy: "providers without an entry keep their existing behaviour",
  modes: ["disabled", "free_only", "paid_uncapped", "paid_capped"],
  mechanisms: ["free_tier", "prepaid", "pay_as_you_go", "subscription", "local"],
};

const services: CredentialService[] = [
  { name: "deepseek", label: "DeepSeek API", used_by: "Kilo workers", env: "DEEPSEEK_API_KEY",
    url: "https://platform.deepseek.com/api_keys", present: true, set_utc: "2026-12-07T23:12:13Z" },
];

function bridgeWith(): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {},
    runtimeSettingsInfo: { p1: runtimeSettings },
    providersInfo,
    credentialServicesInfo: services.map((s) => ({ ...s })),
  });
}

function view(over: Partial<Parameters<typeof SettingsView>[0]> = {}) {
  return (
    <SettingsView
      theme="dark"
      onTheme={() => undefined}
      motion="system"
      onMotion={() => undefined}
      snapshot={snapshot}
      shortcuts={shortcuts}
      {...over}
    />
  );
}

afterEach(cleanup);

describe("SettingsView appearance", () => {
  it("reflects the passed theme and calls onTheme for the other option", () => {
    const onTheme = vi.fn();
    render(view({ theme: "dark", onTheme }));
    const dark = screen.getByLabelText("Dark") as HTMLInputElement;
    const light = screen.getByLabelText("Light") as HTMLInputElement;
    expect(dark.checked).toBe(true);
    expect(light.checked).toBe(false);

    fireEvent.click(light);
    expect(onTheme).toHaveBeenCalledTimes(1);
    expect(onTheme).toHaveBeenCalledWith("light");
  });

  it("reflects the passed motion preference and calls onMotion for the other option", () => {
    const onMotion = vi.fn();
    render(view({ motion: "reduce", onMotion }));
    const system = screen.getByLabelText("Follow system") as HTMLInputElement;
    const reduce = screen.getByLabelText("Reduce motion") as HTMLInputElement;
    expect(reduce.checked).toBe(true);
    expect(system.checked).toBe(false);

    fireEvent.click(system);
    expect(onMotion).toHaveBeenCalledTimes(1);
    expect(onMotion).toHaveBeenCalledWith("system");
  });
});

describe("SettingsView shortcuts", () => {
  it("renders the shortcut list from props with one kbd per key", () => {
    const { container } = render(view());
    const kbds = [...container.querySelectorAll("kbd")].map((k) => k.textContent);
    expect(kbds).toEqual(["Ctrl", "K", "Alt", "1"]);
    expect(screen.getByText("Command palette").tagName).toBe("TD");
    expect(screen.getByText("Mission Control").tagName).toBe("TD");
  });

  it("shows an empty state instead of inventing shortcuts", () => {
    const { container } = render(view({ shortcuts: [] }));
    expect(screen.getByText("No shortcuts registered")).toBeTruthy();
    expect(container.querySelectorAll("kbd")).toHaveLength(0);
  });
});

describe("SettingsView models", () => {
  it("labels both configured models as configured", () => {
    render(view());
    const models = screen.getByText("Models").closest("section") as HTMLElement;
    const scoped = within(models);
    expect(scoped.getByText("deepseek/deepseek-flash").textContent).toBe("deepseek/deepseek-flash");
    expect(scoped.getByText("claude-opus-5-5").textContent).toBe("claude-opus-5-5");
    expect(scoped.getByText("Worker model")).toBeTruthy();
    expect(scoped.getByText("Principal model")).toBeTruthy();
    expect(scoped.getAllByText("configured")).toHaveLength(2);
    expect(scoped.getByText(/not observed model evidence/)).toBeTruthy();
  });

  it("shows unknown models with a note when the snapshot is null", () => {
    render(view({ snapshot: null }));
    const models = screen.getByText("Models").closest("section") as HTMLElement;
    const scoped = within(models);
    expect(scoped.getAllByText("unknown")).toHaveLength(2);
    expect(scoped.getByText(/No snapshot received/)).toBeTruthy();
  });

  it("shows an unknown model when a configured field is null", () => {
    render(view({
      snapshot: {
        ...snapshot,
        configured: { ...snapshot.configured, worker_model: null, architect_model: null },
      },
    }));
    const models = screen.getByText("Models").closest("section") as HTMLElement;
    expect(within(models).getAllByText("unknown")).toHaveLength(2);
  });
});

describe("SettingsView advisor", () => {
  it("shows the advisor as off and never as available", () => {
    render(view());
    expect(screen.getByText("off — consultation not authorized by the owner (D14)")).toBeTruthy();
    expect(screen.getByText(/off — consultation not authorized by the owner \(D14\)/)).toBeTruthy();
    expect(screen.queryByText(/\bavailable\b/i)).toBeNull();
  });
});

describe("SettingsView categories and provenance", () => {
  it("lists every category and labels billed routes as needing owner authorization", () => {
    render(view());
    const nav = screen.getByRole("navigation", { name: "Settings categories" });
    for (const name of ["Appearance", "Providers & models", "Principal", "Workers", "Runtime & resources",
      "Security & permissions", "Project policies", "Shortcuts", "Diagnostics"]) {
      expect(within(nav).getByRole("button", { name })).toBeTruthy();
    }
    const routes = screen.getByLabelText("Provider routes");
    expect(within(routes).getByText("Gateway not used — direct DeepSeek route")).toBeTruthy();
    expect(within(routes).getByText("Fable disabled pending authorization")).toBeTruthy();
    expect(within(routes).getAllByText("needs owner authorization")).toHaveLength(3);
    expect(within(routes).queryByText("editable")).toBeNull();
  });

  it("labels only appearance values as editable and shows configured limits from the snapshot", () => {
    const { container } = render(view());
    const pane = container.querySelector(".set-pane") as HTMLElement;
    expect(within(pane).getAllByText("editable")).toHaveLength(2);
    const capacity = screen.getByLabelText("Capacity");
    expect(within(capacity).getByText("3")).toBeTruthy();
    expect(within(capacity).getAllByText("configured")).toHaveLength(1);
    expect(within(capacity).getByText("unavailable")).toBeTruthy();
  });

  it("marks snapshot-derived values unavailable when there is no snapshot", () => {
    render(view({ snapshot: null }));
    const capacity = screen.getByLabelText("Capacity");
    expect(within(capacity).queryByText("configured")).toBeNull();
    expect(within(capacity).queryByText("observed")).toBeNull();
    expect(within(capacity).getAllByText("unavailable")).toHaveLength(3);
  });
});

describe("SettingsView finished panels", () => {
  function category(container: HTMLElement, id: string): HTMLElement {
    return container.querySelector(`[data-cat="${id}"]`) as HTMLElement;
  }

  it("mounts runtime settings, provider usage policy and service keys in their categories", async () => {
    const { container } = render(view({ bridge: bridgeWith() }));

    const runtime = category(container, "runtime");
    expect(await within(runtime).findByRole("heading", { name: "Operations" })).toBeTruthy();
    // The runtime panel read the registry for the selected project (p1), not another project.
    expect(within(runtime).getByLabelText("Automatic principal (auto_architect)")).toBeTruthy();

    const providers = category(container, "providers");
    expect(await within(providers).findByRole("table", { name: "Provider usage policies" })).toBeTruthy();

    const security = category(container, "security");
    expect(await within(security).findByRole("table", { name: "Service keys" })).toBeTruthy();
  });

  it("does not mount panels that need a selected project while there is no snapshot", async () => {
    const { container } = render(view({ snapshot: null, bridge: bridgeWith() }));

    const runtime = category(container, "runtime");
    expect(within(runtime).queryByRole("heading", { name: "Operations" })).toBeNull();

    const providers = category(container, "providers");
    expect(within(providers).queryByRole("table", { name: "Provider usage policies" })).toBeNull();

    // Service keys needs only the bridge, so it stays available.
    const security = category(container, "security");
    expect(await within(security).findByRole("table", { name: "Service keys" })).toBeTruthy();
  });

  it("does not mount bridge panels without a bridge", () => {
    const { container } = render(view());

    expect(within(category(container, "runtime")).queryByRole("heading", { name: "Operations" })).toBeNull();
    expect(within(category(container, "providers")).queryByRole("table", { name: "Provider usage policies" })).toBeNull();
    expect(within(category(container, "security")).queryByRole("table", { name: "Service keys" })).toBeNull();
  });
});
