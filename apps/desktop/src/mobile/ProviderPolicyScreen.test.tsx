// R20B/D113: the mobile provider usage policy screen is read-only. It renders the gateway's report and the exact
// "change on the desktop" note; it has no edit control and sends no command.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ProvidersInfo } from "../api/types";
import { LEGACY_TEXT } from "../connections/usagePolicyModel";
import { MobileError } from "./client";
import {
  PROVIDER_POLICY_DESKTOP_ONLY, PROVIDERS_PATH, PROVIDERS_UNAVAILABLE, ProviderPolicyScreen,
} from "./ProviderPolicyScreen";
import type { MobileClientLike } from "./shared";

function providersInfo(over: Partial<ProvidersInfo> = {}): ProvidersInfo {
  return {
    providers: [
      {
        provider: "groq",
        mode: "paid_capped",
        configured_mode: "paid_capped",
        mechanism: "prepaid",
        budgets: { per_task: 2, daily: 20 },
        models: ["llama-3.3-70b", "mixtral"],
        problems: ["the per-task budget is below the last observed task cost"],
      },
      {
        provider: "legacy-co",
        mode: "legacy",
        configured_mode: null,
        mechanism: null,
        budgets: {},
        models: [],
        problems: [],
      },
    ],
    legacy: "providers without an entry keep their existing behaviour",
    modes: ["disabled", "free_only", "paid_uncapped", "paid_capped", "legacy"],
    mechanisms: ["free_tier", "prepaid", "pay_as_you_go", "subscription", "local"],
    ...over,
  };
}

function setup(info: ProvidersInfo | Error) {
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

function providerSection(name: string): HTMLElement {
  return screen.getByRole("region", { name: `Usage policy for ${name}` });
}

afterEach(cleanup);

describe("ProviderPolicyScreen", () => {
  it("renders every provider read-only with modes, budgets, models and problems", async () => {
    const { client, get, command } = setup(providersInfo());
    render(<ProviderPolicyScreen client={client} />);

    const groq = await screen.findByRole("region", { name: "Usage policy for groq" });
    expect(within(groq).getByText("groq")).toBeTruthy();
    // Effective (status chip) and configured (detail row) both report the same mode.
    expect(within(groq).getAllByText("paid, capped")).toHaveLength(2);
    expect(within(groq).getByText("prepaid")).toBeTruthy();
    expect(within(groq).getByText("per task 2 · daily 20")).toBeTruthy();
    expect(within(groq).getByText("llama-3.3-70b, mixtral")).toBeTruthy();
    expect(within(groq).getByText("the per-task budget is below the last observed task cost")).toBeTruthy();

    const legacy = providerSection("legacy-co");
    expect(within(legacy).getByText(LEGACY_TEXT)).toBeTruthy();
    expect(legacy.getAttribute("data-legacy")).toBe("true");

    expect(screen.getByText(PROVIDER_POLICY_DESKTOP_ONLY)).toBeTruthy();
    expect(PROVIDER_POLICY_DESKTOP_ONLY).toContain("change on the desktop");
    expect(get).toHaveBeenCalledWith(PROVIDERS_PATH);
    // Read-only: no edit/save control exists and no command is sent from this screen.
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(command).not.toHaveBeenCalled();
  });

  it("shows the report's legacy sentence when no provider has a policy entry", async () => {
    const { client } = setup(providersInfo({ providers: [] }));
    render(<ProviderPolicyScreen client={client} />);

    expect(await screen.findByText("providers without an entry keep their existing behaviour")).toBeTruthy();
    expect(screen.getByText(PROVIDER_POLICY_DESKTOP_ONLY)).toBeTruthy();
  });

  it("shows an explicit not-available state when the gateway has no providers route (404)", async () => {
    const { client } = setup(new MobileError("http", "not found", { status: 404 }));
    render(<ProviderPolicyScreen client={client} />);

    expect(await screen.findByText(PROVIDERS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByText(PROVIDER_POLICY_DESKTOP_ONLY)).toBeNull();
  });

  it("offers a retry after a network failure", async () => {
    const command = vi.fn();
    const get = vi.fn()
      .mockRejectedValueOnce(new MobileError("network", "network request failed"))
      .mockResolvedValueOnce(providersInfo());
    const client: MobileClientLike = {
      pair: vi.fn(),
      get: get as unknown as MobileClientLike["get"],
      command,
      checkConfirmed: vi.fn(),
    };
    render(<ProviderPolicyScreen client={client} />);

    expect(await screen.findByText("Cannot reach the workstation")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByRole("region", { name: "Usage policy for groq" })).toBeTruthy();
    expect(get).toHaveBeenCalledTimes(2);
  });
});
