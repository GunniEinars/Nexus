// D152/D154: owner alerts are shown with their message; nothing is shown without alerts or on an older API.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { OwnerAlert } from "../api/bridge";
import { AlertBanner } from "./AlertBanner";

function bridgeWith(alerts: OwnerAlert[] | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, alertsInfo: alerts && { alerts } });
}

afterEach(cleanup);

describe("AlertBanner", () => {
  it("shows each alert's message and since", async () => {
    render(<AlertBanner bridge={bridgeWith([{ id: "protected-list", since: "2026-12-09T15:00:00Z",
      message: "The protected-locations list is missing, unreadable or malformed: new worker dispatch is paused." }])} />);
    expect(await screen.findByText(/new worker dispatch is paused/)).toBeTruthy();
    expect(screen.getByText(/since 2026-12-09T15:00:00Z/)).toBeTruthy();
  });

  it("shows nothing without alerts, or on an older API", async () => {
    const { container } = render(<AlertBanner bridge={bridgeWith([])} />);
    await waitFor(() => expect(container.textContent).toBe(""));
    cleanup();
    const old = render(<AlertBanner bridge={bridgeWith(null)} />);
    await waitFor(() => expect(old.container.textContent).toBe(""));
  });
});
