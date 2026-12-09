// D148 (CREDIT): the out-of-credit alert is visible with its reason; resuming is two steps through the launcher;
// nothing is shown when no provider is held or on an older API.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ProviderHold } from "../api/bridge";
import { CreditBanner } from "./CreditBanner";

const HOLD: ProviderHold = {
  provider: "deepseek", label: "DeepSeek", since: "2026-12-08T15:20:00Z", refusals: 2,
  message: "DeepSeek credit exhausted: top up to continue", first: "nexus-r6-units/T4",
};

function bridgeWith(holds: ProviderHold[] | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, providerHoldsInfo: holds && { holds } });
}

afterEach(cleanup);

describe("CreditBanner", () => {
  it("shows nothing when no provider is held, or on an older API", async () => {
    const { container } = render(<CreditBanner bridge={bridgeWith([])} />);
    await waitFor(() => expect(container.textContent).toBe(""));
    cleanup();
    const old = render(<CreditBanner bridge={bridgeWith(null)} />);
    await waitFor(() => expect(old.container.textContent).toBe(""));
  });

  it("shows the owner alert and resumes in two steps through the launcher", async () => {
    const bridge = bridgeWith([HOLD]);
    render(<CreditBanner bridge={bridge} />);
    expect(await screen.findByText("DeepSeek credit exhausted: top up to continue")).toBeTruthy();
    expect(screen.getByText(/2 refused runs/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Resume DeepSeek" }));
    expect(bridge.controls).toEqual([]);                                   // the first click only asks
    fireEvent.click(screen.getByRole("button", { name: "Confirm: I topped up DeepSeek; resume" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["provider_resume_deepseek"]));
    await waitFor(() => expect(screen.queryByText(/credit exhausted/)).toBeNull());
  });

  it("offers no resume for a provider without a launcher action", async () => {
    render(<CreditBanner bridge={bridgeWith([{ provider: "groq", label: "Groq", message: "Groq credit exhausted" }])} />);
    expect(await screen.findByText("Groq credit exhausted")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
