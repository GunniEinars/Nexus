import { describe, expect, it } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { FakeBridge } from "../api/bridge";
import { AutonomyBanner } from "./AutonomyBanner";

describe("AutonomyBanner (D139)", () => {
  it("is shown while paused and resumes in two steps through the launcher action", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, autonomyInfo: { paused: true, since: "2026-12-08T10:00:00Z", reason: "freeze" } });
    let changed = 0;
    render(<AutonomyBanner bridge={bridge} info={{ paused: true, since: "2026-12-08T10:00:00Z", reason: "freeze" }}
                           onChanged={() => { changed += 1; }} />);
    expect(screen.getByRole("alert", { name: "All autonomy paused" }).textContent).toContain("no new");
    fireEvent.click(screen.getByRole("button", { name: "Resume autonomy" }));
    expect(bridge.controls).toEqual([]);                                   // first click only asks to confirm
    fireEvent.click(screen.getByRole("button", { name: "Confirm: resume all autonomy" }));
    await waitFor(() => expect(bridge.controls.map((c) => c.action)).toEqual(["autonomy_resume"]));
    expect(changed).toBe(1);
    expect((await bridge.autonomy())?.paused).toBe(false);
  });

  it("renders nothing while autonomy runs or on an older API", () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    const { container, rerender } = render(<AutonomyBanner bridge={bridge} info={null} onChanged={() => {}} />);
    expect(container.textContent).toBe("");
    rerender(<AutonomyBanner bridge={bridge} info={{ paused: false, since: null, reason: null }} onChanged={() => {}} />);
    expect(container.textContent).toBe("");
  });
});
