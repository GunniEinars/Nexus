import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TaskDiff } from "../api/types";
import { MobileError } from "./client";
import type { MobileClientLike } from "./shared";
import { DiffScreen } from "./DiffScreen";

const PATCH = [
  "diff --git a/src/a.ts b/src/a.ts",
  "index 1111111..2222222 100644",
  "--- a/src/a.ts",
  "+++ b/src/a.ts",
  "@@ -1,2 +1,2 @@",
  "-line one",
  "+<script>alert(1)</script><img src=x onerror=alert(1)>",
  " context line",
].join("\n") + "\n";

function fixture(overrides: Partial<TaskDiff> = {}): TaskDiff {
  return {
    task: "T1", base: "main", branch: "r2b", files: [{ path: "src/a.ts", additions: 1, deletions: 1 }],
    commits: [{ sha: "abcdef1234567890", subject: "Change <b>a</b>" }], patch: PATCH, truncated: false, trust: "untrusted",
    ...overrides,
  };
}

function setup(impl: () => Promise<TaskDiff>) {
  const get = vi.fn(impl);
  const client: MobileClientLike = { get: get as unknown as MobileClientLike["get"], command: vi.fn(), pair: vi.fn(), checkConfirmed: vi.fn() };
  const onBack = vi.fn();
  return { client, get, onBack };
}

afterEach(cleanup);

describe("DiffScreen", () => {
  it("renders add/del/context rows with markers and collapses files", async () => {
    const { client } = setup(async () => fixture());
    const { container } = render(<DiffScreen client={client} projectId="p1" taskId="T1" />);

    const toggle = await screen.findByRole("button", { name: "Collapse src/a.ts" });
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(container.querySelector(".mt-diff-row.is-add .mt-diff-marker")?.textContent).toBe("+");
    expect(container.querySelector(".mt-diff-row.is-del .mt-diff-marker")?.textContent).toBe("−");
    expect(container.querySelector(".mt-diff-row.is-ctx .mt-diff-text")?.textContent).toBe("context line");

    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(container.querySelector(".mt-diff-row")).toBeNull();
  });

  it("renders untrusted patch text as text, never as script or image elements", async () => {
    const { client } = setup(async () => fixture());
    const { container } = render(<DiffScreen client={client} projectId="p1" taskId="T1" />);

    await screen.findByRole("button", { name: "Collapse src/a.ts" });
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<script>alert(1)</script>");
    expect(container.textContent).toContain("Change <b>a</b>");
  });

  it("shows the truncated banner", async () => {
    const { client } = setup(async () => fixture({ truncated: true }));
    render(<DiffScreen client={client} projectId="p1" taskId="T1" />);
    expect(await screen.findByText(/truncated at 400 kB/i)).toBeTruthy();
  });

  it("says no branch yet on a 404", async () => {
    const { client } = setup(async () => { throw new MobileError("http", "no diff", { status: 404 }); });
    render(<DiffScreen client={client} projectId="p1" taskId="T1" />);
    expect(await screen.findByText(/no branch yet/i)).toBeTruthy();
  });

  it("shows an error state for other failures", async () => {
    const { client } = setup(async () => { throw new MobileError("network", "down"); });
    render(<DiffScreen client={client} projectId="p1" taskId="T1" />);
    expect(await screen.findByText("Cannot reach the workstation")).toBeTruthy();
  });

  it("uses a touch target for the file toggle", async () => {
    const { client } = setup(async () => fixture());
    render(<DiffScreen client={client} projectId="p1" taskId="T1" />);
    const toggle = await screen.findByRole("button", { name: "Collapse src/a.ts" });
    expect(toggle.className).toContain("mt-touch");
  });
});
