import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PlanHold, PlanHoldState } from "../plans/holds";
import { heldText, PlanHoldBanner } from "./PlanHoldBanner";

afterEach(cleanup);

function hold(messageId: string, heldTaskIds: string[], over: Partial<PlanHold> = {}): PlanHold {
  return {
    messageId,
    openedSeq: 1,
    openedUtc: "2026-12-05T16:45:00Z",
    heldTaskIds,
    ...over,
  };
}

function planState(open: PlanHold[], windowComplete = true): PlanHoldState {
  return { open, released: [], heldFor: {}, releasedBy: {}, windowComplete };
}

describe("heldText", () => {
  it("says zero in words and pluralises the count", () => {
    expect(heldText(0)).toBe("no tasks registered yet");
    expect(heldText(1)).toBe("1 held task");
    expect(heldText(2)).toBe("2 held tasks");
  });
});

describe("PlanHoldBanner", () => {
  it("renders nothing when there are no open holds", () => {
    const { container } = render(<PlanHoldBanner state={planState([])} onOpenPrincipal={vi.fn()} />);

    expect(container.firstChild).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows one open hold with its id, exact count and a principal link", () => {
    const onOpenPrincipal = vi.fn();
    render(
      <PlanHoldBanner
        state={planState([hold("MSG-20261205T164454234", ["P1", "P2"])])}
        onOpenPrincipal={onOpenPrincipal}
      />,
    );

    expect(screen.getByText("Plan awaiting your approval")).toBeTruthy();
    expect(screen.getByText("MSG-20261205T164454234")).toBeTruthy();
    expect(screen.getByText("2 held tasks")).toBeTruthy();
    expect(
      screen.getByText("Tasks registered for this plan wait until you approve it in the Principal workspace."),
    ).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Open Principal workspace" }));
    expect(onOpenPrincipal).toHaveBeenCalledTimes(1);
  });

  it("says no tasks are registered yet when the hold has none", () => {
    render(<PlanHoldBanner state={planState([hold("M1", [])])} onOpenPrincipal={vi.fn()} />);

    expect(screen.getByText("no tasks registered yet")).toBeTruthy();
    expect(screen.queryByText(/held task/)).toBeNull();
  });

  it("lists every open hold under a plural title", () => {
    render(
      <PlanHoldBanner
        state={planState([hold("M1", ["P1"]), hold("M2", ["P2", "P3"], { openedSeq: 2 })])}
        onOpenPrincipal={vi.fn()}
      />,
    );

    expect(screen.getByText("2 plans awaiting your approval")).toBeTruthy();
    expect(screen.getByText("M1")).toBeTruthy();
    expect(screen.getByText("M2")).toBeTruthy();
    expect(screen.getByText("1 held task")).toBeTruthy();
    expect(screen.getByText("2 held tasks")).toBeTruthy();
  });

  it("warns that the loaded window may hide older plan history", () => {
    const { rerender } = render(
      <PlanHoldBanner state={planState([hold("M1", [])], false)} onOpenPrincipal={vi.fn()} />,
    );

    expect(
      screen.getByText("Older plan history is outside the loaded window; counts may be incomplete."),
    ).toBeTruthy();

    rerender(<PlanHoldBanner state={planState([hold("M1", [])], true)} onOpenPrincipal={vi.fn()} />);
    expect(
      screen.queryByText("Older plan history is outside the loaded window; counts may be incomplete."),
    ).toBeNull();
  });

  it("renders an untrusted message id as text, never as HTML", () => {
    const untrusted = "<img src=x onerror=alert(1)>";
    const { container } = render(
      <PlanHoldBanner state={planState([hold(untrusted, [])])} onOpenPrincipal={vi.fn()} />,
    );

    expect(screen.getByText(untrusted)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });

  it("never offers an approve control: approval stays in the Principal workspace", () => {
    render(<PlanHoldBanner state={planState([hold("M1", ["P1"])])} onOpenPrincipal={vi.fn()} />);

    expect(screen.queryByRole("button", { name: /approve/i })).toBeNull();
  });
});
