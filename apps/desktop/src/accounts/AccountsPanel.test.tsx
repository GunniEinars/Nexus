// G5/CP17: the Claude accounts panel. It renders only the `GET /v1/claude-accounts` contract, shows a calm notice
// when the route is absent (older NEXUS) or no account exists, and switches the principal's account through an
// audited owner action only after a confirmation (new activations only; a running one is not interrupted).
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ClaudeAccount, ClaudeAccountsInfo } from "../api/bridge";
import {
  ACCOUNTS_EMPTY,
  ACCOUNTS_UNAVAILABLE,
  AccountsPanel,
  formatReset,
} from "./AccountsPanel";

const FIVE_HOUR = { utilization: 0.42, resets_utc: "2026-12-11T05:00:00Z", status: "allowed" };
const WEEKLY = { utilization: 0.76, resets_utc: "2026-12-14T09:00:00Z", status: "allowed" };

function account(over: Partial<ClaudeAccount> = {}): ClaudeAccount {
  return {
    name: "Personal", signed_in: true, active: false,
    five_hour: FIVE_HOUR, seven_day: WEEKLY, observed_utc: "2026-12-11T00:00:00Z", ...over,
  };
}

function info(accounts: ClaudeAccount[], reserve = 0.9): ClaudeAccountsInfo {
  return { accounts, reserve };
}

function bridgeWith(claudeAccountsInfo: ClaudeAccountsInfo | null | undefined): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, claudeAccountsInfo });
}

afterEach(() => { cleanup(); });

describe("AccountsPanel", () => {
  it("lists every account with sign-in state, usage bars, reset times, active mark and weekly reserve", async () => {
    const accounts = [
      account({ name: "Personal", active: true }),
      account({
        name: "Work", five_hour: null,
        seven_day: { utilization: 0.31, resets_utc: null, status: "allowed_warning" },
      }),
      account({ name: "Old", signed_in: false, five_hour: null, seven_day: null }),
    ];
    render(<AccountsPanel bridge={bridgeWith(info(accounts))} />);

    expect(await screen.findByText("Personal")).toBeTruthy();
    expect(screen.getByText("Work")).toBeTruthy();
    expect(screen.getByText("Old")).toBeTruthy();

    expect(screen.getAllByText("Signed in")).toHaveLength(2);
    expect(screen.getByText("not signed in yet")).toBeTruthy();
    expect(screen.getAllByText("Active")).toHaveLength(1);

    const personal = screen.getByRole("listitem", { name: "Personal" });
    expect(within(personal).getByText("Active")).toBeTruthy();
    expect(within(personal).getByText("42 %")).toBeTruthy();
    expect(within(personal).getByText("76 %")).toBeTruthy();
    expect(within(personal).getAllByRole("progressbar")).toHaveLength(2);
    expect(within(personal).getByRole("progressbar", { name: "5-hour usage" }).getAttribute("aria-valuenow"))
      .toBe("42");
    expect(within(personal).getByRole("progressbar", { name: "Weekly usage" }).getAttribute("aria-valuenow"))
      .toBe("76");
    expect(screen.getAllByText(/resets .* \(local\)/)).toHaveLength(2);

    const work = screen.getByRole("listitem", { name: "Work" });
    expect(within(work).getByText("31 %")).toBeTruthy();
    expect(within(work).getByText("not reported yet")).toBeTruthy();
    expect(within(work).getByText("reset time not known")).toBeTruthy();

    expect(screen.getByText("Weekly reserve: the principal pauses at 90 % of the weekly limit.")).toBeTruthy();
    // Plain words only: the raw rate-limit status is never rendered.
    expect(screen.queryByText("allowed")).toBeNull();
    expect(screen.queryByText("allowed_warning")).toBeNull();

    // Only the other signed-in account can be chosen for the principal.
    expect(screen.getAllByRole("button", { name: "Use for the principal" })).toHaveLength(1);
    expect(within(work).getByRole("button", { name: "Use for the principal" })).toBeTruthy();
    expect(within(personal).queryByRole("button", { name: "Use for the principal" })).toBeNull();
    const old = screen.getByRole("listitem", { name: "Old" });
    expect(within(old).queryByRole("button", { name: "Use for the principal" })).toBeNull();
    expect(within(old).getByText("Sign in to this account to see its usage.")).toBeTruthy();
  });

  it("says a newer NEXUS is needed when the API has no accounts route", async () => {
    render(<AccountsPanel bridge={bridgeWith(null)} />);
    expect(await screen.findByText(ACCOUNTS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the same calm notice when the route is absent and no value was seeded", async () => {
    render(<AccountsPanel bridge={bridgeWith(undefined)} />);
    expect(await screen.findByText(ACCOUNTS_UNAVAILABLE)).toBeTruthy();
  });

  it("says calmly when no accounts are set up yet", async () => {
    render(<AccountsPanel bridge={bridgeWith(info([]))} />);
    expect(await screen.findByText(ACCOUNTS_EMPTY)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("asks before switching the principal and calls the owner action only after confirmation", async () => {
    const bridge = bridgeWith(info([account({ name: "Personal", active: true }), account({ name: "Work" })]));
    render(<AccountsPanel bridge={bridge} />);

    const work = await screen.findByRole("listitem", { name: "Work" });
    fireEvent.click(within(work).getByRole("button", { name: "Use for the principal" }));
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]); // the first click only asks

    const dialog = screen.getByRole("alertdialog", { name: "Confirm switching to Work" });
    expect(dialog.textContent).toContain("New principal activations use Work; a running one is not interrupted");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);

    fireEvent.click(within(work).getByRole("button", { name: "Use for the principal" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm switch" }));
    await waitFor(() => expect(bridge.data.ownerActionCalls).toEqual([
      { action: "switch_claude_account", args: { name: "Work" }, projectId: undefined },
    ]));
    expect(await screen.findByText("Work is now used for new principal activations.")).toBeTruthy();
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("keeps the confirmation open and explains when the switch is refused", async () => {
    const bridge = bridgeWith(info([account({ name: "Personal", active: true }), account({ name: "Work" })]));
    bridge.data.ownerActionResult = { ok: false, message: "The principal is starting a run; try again in a moment." };
    render(<AccountsPanel bridge={bridge} />);

    const work = await screen.findByRole("listitem", { name: "Work" });
    fireEvent.click(within(work).getByRole("button", { name: "Use for the principal" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Confirm switch" }));

    expect(await screen.findByText("The principal is starting a run; try again in a moment.")).toBeTruthy();
    expect(screen.getByRole("alertdialog")).toBeTruthy();
    expect(bridge.data.ownerActionCalls).toHaveLength(1);
  });

  it("shows a reset time in local time with an explicit marker, never the raw timestamp", () => {
    const text = formatReset("2026-12-11T05:00:00Z");
    expect(text.startsWith("resets ")).toBe(true);
    expect(text.endsWith("(local)")).toBe(true);
    expect(text).not.toContain("2026-12-11T05:00:00Z");
    expect(formatReset(null)).toBe("reset time not known");
  });
});
