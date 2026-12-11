// G7/N08: the DeepSeek balance panel. It renders only the `GET /v1/providers/deepseek/balance` contract, calls out a
// balance under 2.00, states the error in plain words, shows a calm notice when the route is absent (older NEXUS) or
// has nothing to show, and re-reads only through Refresh (no owner action, so nothing to confirm).
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { DeepSeekBalance as DeepSeekBalanceInfo } from "../../api/bridge";
import {
  DEEPSEEK_BALANCE_EMPTY,
  DEEPSEEK_BALANCE_NOT_AVAILABLE,
  DEEPSEEK_BALANCE_READ_FAILED,
  DEEPSEEK_BALANCE_UNAVAILABLE,
  DeepSeekBalance,
  formatChecked,
  isLowBalance,
} from "./DeepSeekBalance";

const CHECKED = "2026-12-11T02:00:00Z";

function balanceInfo(over: Partial<DeepSeekBalanceInfo> = {}): DeepSeekBalanceInfo {
  return {
    available: true,
    balances: [{ currency: "USD", total: "12.34" }, { currency: "CNY", total: "8.00" }],
    checked_utc: CHECKED,
    error: null,
    ...over,
  };
}

function bridgeWith(deepseekBalanceInfo: DeepSeekBalanceInfo | null | undefined): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, deepseekBalanceInfo });
}

afterEach(() => { cleanup(); });

describe("DeepSeekBalance", () => {
  it("shows the balance per currency and when it was checked, with only Refresh as an action", async () => {
    const bridge = bridgeWith(balanceInfo());
    render(<DeepSeekBalance bridge={bridge} />);

    const table = await screen.findByRole("table", { name: "DeepSeek balances" });
    const usd = within(table).getByRole("row", { name: /USD/ });
    const cny = within(table).getByRole("row", { name: /CNY/ });
    expect(within(usd).getByText("12.34")).toBeTruthy();
    expect(within(cny).getByText("8.00")).toBeTruthy();

    expect(screen.getByText(formatChecked(CHECKED))).toBeTruthy();
    expect(screen.getByText(formatChecked(CHECKED)).textContent?.startsWith("checked ")).toBe(true);
    expect(screen.queryByText(CHECKED)).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();

    expect(screen.getByRole("button", { name: "Refresh" })).toBeTruthy();
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
    expect(bridge.controls).toEqual([]);
  });

  it("warns once for balances under 2.00 and leaves a balance of exactly 2.00 alone", async () => {
    const bridge = bridgeWith(balanceInfo({
      balances: [
        { currency: "USD", total: "1.99" },
        { currency: "CNY", total: "2.00" },
        { currency: "EUR", total: "0" },
      ],
    }));
    render(<DeepSeekBalance bridge={bridge} />);

    const warning = await screen.findByRole("status");
    expect(warning.textContent).toContain("Low balance:");
    expect(warning.textContent).toContain("USD 1.99");
    expect(warning.textContent).toContain("EUR 0");
    expect(warning.textContent).not.toContain("CNY 2.00");
    expect(warning.textContent).toContain("Top up DeepSeek soon");

    expect(isLowBalance("1.99")).toBe(true);
    expect(isLowBalance("2.00")).toBe(false);
    expect(isLowBalance("not a number")).toBe(false);
  });

  it("says calmly when no balance is reported yet and when the back end cannot read it", async () => {
    const empty = render(<DeepSeekBalance bridge={bridgeWith(balanceInfo({ balances: [], checked_utc: null }))} />);
    expect(await screen.findByText(DEEPSEEK_BALANCE_EMPTY)).toBeTruthy();
    expect(screen.getByText("checked not yet")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    empty.unmount();

    render(<DeepSeekBalance bridge={bridgeWith(balanceInfo({ available: false, balances: [] }))} />);
    expect(await screen.findByText(DEEPSEEK_BALANCE_NOT_AVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the back end's error in plain words, without a second availability notice", async () => {
    render(<DeepSeekBalance bridge={bridgeWith(balanceInfo({
      available: false,
      balances: [],
      error: "DeepSeek refused the saved key.",
    }))} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Could not read the balance: DeepSeek refused the saved key.");
    expect(screen.queryByText(DEEPSEEK_BALANCE_NOT_AVAILABLE)).toBeNull();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeTruthy();
  });

  it("says a newer NEXUS is needed when the API has no balance route, not an error", async () => {
    render(<DeepSeekBalance bridge={bridgeWith(null)} />);

    expect(await screen.findByText(DEEPSEEK_BALANCE_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("re-reads only through Refresh, and tries again after a read failure", async () => {
    const bridge = bridgeWith(balanceInfo());
    const spy = vi.spyOn(bridge, "deepseekBalance").mockRejectedValueOnce(new Error("offline"));
    render(<DeepSeekBalance bridge={bridge} />);

    expect(await screen.findByText(DEEPSEEK_BALANCE_READ_FAILED)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    const table = await screen.findByRole("table", { name: "DeepSeek balances" });
    expect(within(table).getByText("12.34")).toBeTruthy();
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(3));
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
    expect(bridge.controls).toEqual([]);
  });
});
