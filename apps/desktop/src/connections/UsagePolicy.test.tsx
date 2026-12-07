// R20A/D113: Connections → Usage policy. Legacy rows and problems render from the report; a paid mode needs the
// explicit confirmation dialog, while the free-only path saves without one.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ProvidersInfo } from "../api/types";
import { CREDENTIAL_NOTE, PROVIDERS_UNAVAILABLE, UsagePolicy } from "./UsagePolicy";

const PROJECT = "proj-alpha";

function providersFixture(over: Partial<ProvidersInfo> = {}): ProvidersInfo {
  return {
    providers: [
      { provider: "deepseek", mode: "paid_capped", configured_mode: "paid_capped", mechanism: "prepaid",
        budgets: { daily: 20, monthly: 100 }, models: ["deepseek-chat", "deepseek-reasoner"], problems: [] },
      { provider: "groq", mode: "legacy", configured_mode: null, mechanism: null, budgets: {}, models: [], problems: [] },
      { provider: "broken", mode: "free_only", configured_mode: "free_only", mechanism: "free_tier", budgets: {},
        models: [], problems: ["free_only on a pay-as-you-go account needs free_allowance_confirmed"] },
    ],
    legacy: "providers without an entry keep their existing behaviour",
    modes: ["disabled", "free_only", "paid_uncapped", "paid_capped"],
    mechanisms: ["free_tier", "prepaid", "pay_as_you_go", "subscription", "local"],
    ...over,
  };
}

function bridgeWith(info: ProvidersInfo | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, providersInfo: info });
}

afterEach(cleanup);

describe("UsagePolicy", () => {
  it("renders the effective and configured mode, mechanism, budgets, models, legacy and problems", async () => {
    render(<UsagePolicy bridge={bridgeWith(providersFixture())} projectId={PROJECT} />);

    const table = await screen.findByRole("table", { name: "Provider usage policies" });
    const deepseek = within(table).getByText("deepseek").closest("tr") as HTMLElement;
    expect(deepseek.textContent).toContain("paid, capped");
    expect(deepseek.textContent).toContain("prepaid");
    expect(deepseek.textContent).toContain("daily 20 · monthly 100");
    expect(deepseek.textContent).toContain("deepseek-chat, deepseek-reasoner");

    const groq = within(table).getByText("groq").closest("tr") as HTMLElement;
    expect(groq.textContent).toContain("legacy — existing behaviour");

    const broken = within(table).getByText("broken").closest("tr") as HTMLElement;
    expect(broken.textContent).toContain("free_only on a pay-as-you-go account needs free_allowance_confirmed");
  });

  it("requires the paid-mode confirmation before posting the command", async () => {
    const bridge = bridgeWith(providersFixture());
    render(<UsagePolicy bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Edit policy for deepseek" }));
    fireEvent.change(screen.getByLabelText("Usage mode for deepseek"), { target: { value: "paid_uncapped" } });
    fireEvent.click(screen.getByRole("button", { name: "Save policy for deepseek" }));

    const dialog = screen.getByRole("alertdialog", { name: "Confirm paid usage mode" });
    expect(dialog.textContent).toContain("Budgets are estimates; provider billing is authoritative");
    expect(bridge.submitted).toHaveLength(0);

    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm paid mode" }));
    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].kind).toBe("set_provider_policy");
    expect(bridge.submitted[0].args).toEqual({
      provider: "deepseek", entry: { mode: "paid_uncapped", mechanism: "prepaid" },
    });
    expect((await screen.findByRole("status")).textContent).toContain("paid_capped → paid_uncapped");
  });

  it("saves a free-only policy without a dialog", async () => {
    const bridge = bridgeWith(providersFixture());
    render(<UsagePolicy bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Edit policy for groq" }));
    fireEvent.change(screen.getByLabelText("Usage mode for groq"), { target: { value: "free_only" } });
    fireEvent.click(screen.getByRole("button", { name: "Save policy for groq" }));

    expect(screen.queryByRole("alertdialog")).toBeNull();
    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].args).toEqual({
      provider: "groq", entry: { mode: "free_only", mechanism: "free_tier" },
    });
  });

  it("requires the free-allowance acknowledgement on a pay-as-you-go account", async () => {
    const bridge = bridgeWith(providersFixture());
    render(<UsagePolicy bridge={bridge} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Edit policy for groq" }));
    fireEvent.change(screen.getByLabelText("Usage mode for groq"), { target: { value: "free_only" } });
    fireEvent.change(screen.getByLabelText("Billing mechanism for groq"), { target: { value: "pay_as_you_go" } });
    fireEvent.click(screen.getByRole("button", { name: "Save policy for groq" }));

    expect((await screen.findByRole("alert")).textContent).toContain("Confirm the free allowance");
    expect(bridge.submitted).toHaveLength(0);

    fireEvent.click(screen.getByLabelText("Free allowance confirmed for groq"));
    fireEvent.click(screen.getByRole("button", { name: "Save policy for groq" }));
    await waitFor(() => expect(bridge.submitted).toHaveLength(1));
    expect(bridge.submitted[0].args).toEqual({
      provider: "groq",
      entry: { mode: "free_only", mechanism: "pay_as_you_go", free_allowance_confirmed: true },
    });
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("shows budgets only for paid_capped and never a credentials field", async () => {
    render(<UsagePolicy bridge={bridgeWith(providersFixture())} projectId={PROJECT} />);

    fireEvent.click(await screen.findByRole("button", { name: "Edit policy for deepseek" }));
    expect(screen.getByLabelText("Daily budget for deepseek")).toBeTruthy();
    expect(screen.getByText(CREDENTIAL_NOTE)).toBeTruthy();
    expect(screen.queryByLabelText(/api key|token|secret|credential/i)).toBeNull();

    fireEvent.change(screen.getByLabelText("Usage mode for deepseek"), { target: { value: "free_only" } });
    expect(screen.queryByLabelText("Daily budget for deepseek")).toBeNull();
  });

  it("says so when an older API has no providers route", async () => {
    render(<UsagePolicy bridge={bridgeWith(null)} projectId={PROJECT} />);
    expect(await screen.findByText(PROVIDERS_UNAVAILABLE)).toBeTruthy();
  });
});
