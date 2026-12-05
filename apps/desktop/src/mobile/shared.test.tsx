import { cleanup } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import css from "./mobile.css?raw";
import { MobileClient, MobileError } from "./client";
import { describeError, firstLine, isHttpStatus, type MobileClientLike } from "./shared";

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
