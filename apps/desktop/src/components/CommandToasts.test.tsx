import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CommandToasts, type Tracked } from "./OwnerControls";

afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("command toasts", () => {
  it("finished commands leave the toast stack; in-flight ones stay (accepted is never shown as executed)", () => {
    vi.useFakeTimers();
    const now = Date.now();
    const tracked: Tracked[] = [
      { commandId: "a", projectId: "p1", kind: "owner_message", state: "succeeded", detail: "done", changedAt: now },
      { commandId: "b", projectId: "p1", kind: "pause", state: "accepted", detail: "waiting", changedAt: now },
    ];
    render(<CommandToasts tracked={tracked} holdMs={6000} />);
    expect(screen.getByText("succeeded")).toBeTruthy();
    expect(screen.getByText("accepted (not yet executed)")).toBeTruthy();
    act(() => { vi.advanceTimersByTime(7000); });
    expect(screen.queryByText("succeeded")).toBeNull();
    expect(screen.getByText("accepted (not yet executed)")).toBeTruthy();
  });
});
