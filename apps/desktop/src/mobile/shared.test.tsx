import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import css from "./mobile.css?raw";
import { MobileClient, MobileError } from "./client";
import { describeError, ErrorNotice, firstLine, isHttpStatus, NeedsRepairNotice, type MobileClientLike } from "./shared";

afterEach(cleanup);

describe("shared mobile building blocks", () => {
  it("the real MobileClient satisfies the injected interface", () => {
    const check: MobileClientLike = null as unknown as MobileClient;
    expect(check).toBeNull();
  });

  it("maps typed failures to the fixed mobile language", () => {
    expect(describeError(new MobileError("unauthorized", "pending", { pending: true }))).toMatchObject({
      tone: "pending", title: "Waiting for confirmation", retry: false, rePair: false,
    });
    expect(describeError(new MobileError("unauthorized", "revoked", { pending: false }))).toMatchObject({
      tone: "revoked", title: "This device is no longer paired", rePair: true,
    });
    expect(describeError(new MobileError("needs_repair", "no longer accepted"))).toMatchObject({
      tone: "revoked",
      title: "This device is no longer accepted by the workstation — pair again",
      retry: false,
      rePair: true,
      rePairLabel: "Re-pair",
    });
    expect(describeError(new MobileError("forbidden", "no"))).toMatchObject({
      title: "Use the workstation for this",
    });
    expect(describeError(new MobileError("disabled", "no"))).toMatchObject({
      title: "Remote access is disabled on the workstation",
    });
    expect(describeError(new MobileError("network", "down"))).toMatchObject({
      title: "Cannot reach the workstation", retry: true,
    });
    expect(describeError(new MobileError("http", "boom", { status: 500 }))).toMatchObject({
      title: "The workstation returned an error", retry: true,
    });
    expect(describeError(new Error("raw"))).toMatchObject({ tone: "error", title: "Something went wrong" });
  });

  it("recognises a 404 exactly and derives a single-line headline", () => {
    expect(isHttpStatus(new MobileError("http", "no diff", { status: 404 }), 404)).toBe(true);
    expect(isHttpStatus(new MobileError("http", "boom", { status: 500 }), 404)).toBe(false);
    expect(isHttpStatus(new Error("404"), 404)).toBe(false);

    expect(firstLine("# Ship it\n\nmore")).toBe("Ship it");
    expect(firstLine("-   spaced")).toBe("spaced");
    expect(firstLine("   \n\n")).toBeNull();
    expect(firstLine("x".repeat(200))?.endsWith("…")).toBe(true);
  });

  it("defines >= 44 px touch targets and safe-area padding using tokens only", () => {
    expect(css).toMatch(/--mt-touch:\s*44px/);
    expect(css).toMatch(/\.mt-touch\s*\{[^}]*min-height:\s*var\(--mt-touch\)/s);
    expect(css).toMatch(/\.mt-touch\s*\{[^}]*min-width:\s*var\(--mt-touch\)/s);
    expect(css).toContain("env(safe-area-inset-bottom)");
    expect(css).toContain("env(safe-area-inset-top)");
    expect(css).toContain("prefers-color-scheme");
    expect(css).toContain("data-theme");
    expect(css).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgba?\(/);
  });
});

describe("needs_repair notice (G7/T6B)", () => {
  const TEXT = "This device is no longer accepted by the workstation — pair again";

  it("renders the exact text and a Re-pair action that triggers the pairing navigation", () => {
    const onPairAgain = vi.fn();
    render(<ErrorNotice error={new MobileError("needs_repair", TEXT)} onPairAgain={onPairAgain} />);

    expect(screen.getByText(TEXT)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Re-pair" }));
    expect(onPairAgain).toHaveBeenCalledTimes(1);
  });

  it("keeps the clock notice unchanged (no Re-pair action)", () => {
    const onPairAgain = vi.fn();
    render(<ErrorNotice error={new MobileError("clock", "clock")} onPairAgain={onPairAgain} />);

    expect(screen.getByText("This phone's clock is off")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Re-pair" })).toBeNull();
    expect(onPairAgain).not.toHaveBeenCalled();
  });

  it("keeps the rate notice unchanged (no Re-pair action)", () => {
    render(<ErrorNotice error={new MobileError("rate_limited", "rate")} />);

    expect(screen.getByText("Too many requests")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Re-pair" })).toBeNull();
  });

  it("shows the persisted flag notice on load and wires its Re-pair action", async () => {
    const onPairAgain = vi.fn();
    const fake = { needsRepair: async () => true };
    render(<NeedsRepairNotice client={fake} onPairAgain={onPairAgain} />);

    expect(await screen.findByText(TEXT)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Re-pair" }));
    expect(onPairAgain).toHaveBeenCalledTimes(1);
  });
});
