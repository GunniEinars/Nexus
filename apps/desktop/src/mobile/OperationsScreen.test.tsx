// R20B: the mobile Operations screen renders the API registry and shows the gateway tier requirement instead of
// hiding the settings the phone cannot change. Production passes the phone's tier (standard, below the restricted
// requirement); a caller may pass a higher tier, in which case the requirement note is absent.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RuntimeSettingsInfo } from "../api/types";
import { MobileError } from "./client";
import { OPERATIONS_UNAVAILABLE, OperationsScreen } from "./OperationsScreen";
import { PAIRED_DEVICE_TIER } from "./operationsModel";
import type { MobileClientLike } from "./shared";

const PROJECT = "proj-alpha";

function settingsInfo(over: Partial<RuntimeSettingsInfo> = {}): RuntimeSettingsInfo {
  return {
    settings: [
      {
        key: "max_auto_retries", group: "recovery", type: "int", min: 0, max: 10,
        label: "Automatic retries after a fast failure", value: 3, default: 3,
      },
      {
        key: "retry_backoff_seconds", group: "recovery", type: "int_list", min: 10, max: 86400, max_len: 10,
        label: "Wait before each automatic retry (s)", value: [30, 120], default: [30],
      },
      {
        key: "network_probe_hosts", group: "recovery", type: "host_map", max_len: 12,
        label: "Host probed per provider when a worker fails fast (host:port)",
        value: { groq: "api.groq.com:443" }, default: { groq: "api.groq.com:443" },
      },
      {
        key: "auto_architect", group: "autonomy", type: "bool",
        label: "Wake the principal automatically when events wait", value: true, default: false,
      },
      {
        key: "stall_cpu_seconds", group: "resources", type: "float", min: 0, max: 3600,
        label: "CPU seconds below which a silent run counts as stalled", value: 1.5, default: 1.5,
      },
    ],
    groups: ["recovery", "autonomy", "resources"],
    applies: "next supervisor tick",
    ...over,
  };
}

function setup(info: RuntimeSettingsInfo | Error) {
  const command = vi.fn();
  const get = vi.fn(async () => {
    if (info instanceof Error) throw info;
    return info;
  });
  const client: MobileClientLike = {
    pair: vi.fn(),
    get: get as unknown as MobileClientLike["get"],
    command,
    checkConfirmed: vi.fn(),
  };
  return { client, get, command };
}

function rowFor(label: string): HTMLElement {
  const row = screen.getByText(label).closest("li");
  if (!row) throw new Error(`no row for ${label}`);
  return row;
}

afterEach(cleanup);

describe("OperationsScreen", () => {
  it("renders every registry entry, grouped from the API report", async () => {
    const { client } = setup(settingsInfo());
    render(<OperationsScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByRole("heading", { name: "Recovery" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Autonomy" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Resources" })).toBeTruthy();
    expect(screen.getByText("Automatic retries after a fast failure")).toBeTruthy();
    expect(screen.getByText("CPU seconds below which a silent run counts as stalled")).toBeTruthy();

    expect(rowFor("Automatic retries after a fast failure").textContent).toContain("max_auto_retries");
    expect(rowFor("Automatic retries after a fast failure").textContent).toContain("default 3");
    expect(rowFor("Automatic retries after a fast failure").textContent).toContain("Effective: 3");
    expect(rowFor("Wait before each automatic retry (s)").textContent).toContain("Effective: 30, 120");
    expect(rowFor("Host probed per provider when a worker fails fast (host:port)").textContent)
      .toContain("Effective: groq: api.groq.com:443");
    expect(rowFor("Wake the principal automatically when events wait").textContent).toContain("Effective: On");
    expect(rowFor("Wake the principal automatically when events wait").textContent).toContain("default Off");
    expect(rowFor("CPU seconds below which a silent run counts as stalled").textContent).toContain("Effective: 1.5");
  });

  it("never hides a group the report did not list", async () => {
    const { client } = setup(settingsInfo({ groups: [] }));
    render(<OperationsScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByRole("heading", { name: "Recovery" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Autonomy" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Resources" })).toBeTruthy();
    expect(screen.getByText("Automatic retries after a fast failure")).toBeTruthy();
    expect(screen.getByText("CPU seconds below which a silent run counts as stalled")).toBeTruthy();
  });

  it("shows the restricted-tier requirement and keeps the settings visible at the phone's tier", async () => {
    const { client, command } = setup(settingsInfo());
    render(<OperationsScreen client={client} projectId={PROJECT} />);

    const note = await screen.findByText(/Runtime settings are in the gateway's restricted tier/);
    expect(note.textContent).toContain("restricted tier");
    expect(note.textContent).toContain(`${PAIRED_DEVICE_TIER} tier`);
    expect(note.textContent).toContain("read-only");
    // The requirement is shown, but the registry is not hidden: every entry still renders.
    expect(screen.getByText("Automatic retries after a fast failure")).toBeTruthy();
    expect(screen.getByText("CPU seconds below which a silent run counts as stalled")).toBeTruthy();
    // Read-only: no editor and no command is ever sent from this screen.
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    expect(command).not.toHaveBeenCalled();
  });

  it("omits the requirement note when the device tier satisfies the restricted requirement", async () => {
    const { client } = setup(settingsInfo());
    render(<OperationsScreen client={client} projectId={PROJECT} deviceTier="restricted" />);

    expect(await screen.findByText("Automatic retries after a fast failure")).toBeTruthy();
    expect(screen.queryByText(/restricted tier/)).toBeNull();
  });

  it("shows an explicit not-available state when the gateway has no settings route (404)", async () => {
    const { client } = setup(new MobileError("http", "not found", { status: 404 }));
    render(<OperationsScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByText(OPERATIONS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByText("Automatic retries after a fast failure")).toBeNull();
  });

  it("offers a retry after a network failure", async () => {
    const command = vi.fn();
    const get = vi.fn()
      .mockRejectedValueOnce(new MobileError("network", "network request failed"))
      .mockResolvedValueOnce(settingsInfo());
    const client: MobileClientLike = {
      pair: vi.fn(),
      get: get as unknown as MobileClientLike["get"],
      command,
      checkConfirmed: vi.fn(),
    };
    render(<OperationsScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByText("Cannot reach the workstation")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("Automatic retries after a fast failure")).toBeTruthy();
    expect(get).toHaveBeenCalledTimes(2);
  });
});
