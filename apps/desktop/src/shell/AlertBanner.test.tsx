// D152/D154: owner alerts are shown with their message; nothing is shown without alerts or on an older API.
// Alerts are grouped and coloured by severity, filtered by project, and only info alerts can be dismissed.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { OwnerAlert } from "../api/bridge";
import { AlertBanner } from "./AlertBanner";

type TestAlert = OwnerAlert & { severity?: string | null; project?: string | null };

function bridgeWith(alerts: TestAlert[] | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, alertsInfo: alerts && { alerts } });
}

function alert(id: string, message: string, extra: Partial<TestAlert> = {}): TestAlert {
  return { id, since: "2026-12-09T15:00:00Z", message, ...extra };
}

afterEach(cleanup);

describe("AlertBanner", () => {
  it("shows each alert's message and since", async () => {
    render(<AlertBanner bridge={bridgeWith([{ id: "protected-list", since: "2026-12-09T15:00:00Z",
      message: "The protected-locations list is missing, unreadable or malformed: new worker dispatch is paused." }])} />);
    expect(await screen.findByText(/new worker dispatch is paused/)).toBeTruthy();
    expect(screen.getByText(/since 2026-12-09T15:00:00Z/)).toBeTruthy();
  });

  it("shows the first line as a headline and the details below it (D179)", async () => {
    const { container } = render(<AlertBanner bridge={bridgeWith([{ id: "claude-limit-p", since: "2026-12-14T20:24:12Z",
      message: "p: Principal parked until Mon 22:24, weekly limit\nClaude weekly usage reached the reserve." }])} />);
    expect(await screen.findByText("p: Principal parked until Mon 22:24, weekly limit")).toBeTruthy();
    const head = container.querySelector(".alert-headline");
    const details = container.querySelector(".alert-details");
    expect(head?.textContent).toBe("p: Principal parked until Mon 22:24, weekly limit");
    expect(details?.textContent).toContain("reached the reserve");
  });

  it("shows nothing without alerts, or on an older API", async () => {
    const { container } = render(<AlertBanner bridge={bridgeWith([])} />);
    await waitFor(() => expect(container.textContent).toBe(""));
    cleanup();
    const old = render(<AlertBanner bridge={bridgeWith(null)} />);
    await waitFor(() => expect(old.container.textContent).toBe(""));
  });

  it("colours each severity with its class and overall colour uses the most severe", async () => {
    const cases: { severity: NonNullable<OwnerAlert["severity"]>; className: string; text: string }[] = [
      { severity: "stopped", className: "banner-red", text: "Stopped alert" },
      { severity: "action", className: "banner-rose", text: "Action alert" },
      { severity: "warning", className: "banner-amber", text: "Warning alert" },
      { severity: "info", className: "banner-info", text: "Info alert" },
    ];
    for (const c of cases) {
      render(<AlertBanner bridge={bridgeWith([alert(c.severity, c.text, { severity: c.severity })])} />);
      const banner = await screen.findByRole("alert");
      expect(banner.className).toContain(c.className);
      expect(banner.getAttribute("data-severity")).toBe(c.severity);
      cleanup();
    }

    render(<AlertBanner bridge={bridgeWith([
      alert("w", "Warn", { severity: "warning" }),
      alert("s", "Stop", { severity: "stopped" }),
    ])} />);
    const banner = await screen.findByRole("alert");
    expect(banner.className).toContain("banner-red");
  });

  it("orders groups stopped, action, warning, info", async () => {
    const { container } = render(<AlertBanner bridge={bridgeWith([
      alert("i", "Info one", { severity: "info" }),
      alert("w", "Warning one", { severity: "warning" }),
      alert("a", "Action one", { severity: "action" }),
      alert("s", "Stopped one", { severity: "stopped" }),
    ])} />);
    await screen.findByText(/Stopped one/);
    const rows = Array.from(container.querySelectorAll(".alert-item"));
    expect(rows.map((r) => r.getAttribute("data-severity"))).toEqual(["stopped", "action", "warning", "info"]);
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining("Stopped one"),
      expect.stringContaining("Action one"),
      expect.stringContaining("Warning one"),
      expect.stringContaining("Info one"),
    ]);
  });

  it("shows global alerts and only the selected project's alerts", async () => {
    const { container } = render(<AlertBanner bridge={bridgeWith([
      alert("global", "Global alert"),
      alert("p1", "Project one alert", { project: "p1" }),
      alert("p2", "Project two alert", { project: "p2" }),
      alert("null-project", "Null project alert", { project: null }),
    ])} projectId="p1" />);
    expect(await screen.findByText(/Global alert/)).toBeTruthy();
    expect(screen.getByText(/Project one alert/)).toBeTruthy();
    expect(screen.queryByText(/Project two alert/)).toBeNull();
    expect(screen.getByText(/Null project alert/)).toBeTruthy();
    expect(container.textContent).not.toContain("Project two alert");
  });

  it("shows all alerts when no project is selected", async () => {
    render(<AlertBanner bridge={bridgeWith([
      alert("global", "Global alert"),
      alert("p1", "Project one alert", { project: "p1" }),
      alert("p2", "Project two alert", { project: "p2" }),
    ])} />);
    expect(await screen.findByText(/Global alert/)).toBeTruthy();
    expect(screen.getByText(/Project one alert/)).toBeTruthy();
    expect(screen.getByText(/Project two alert/)).toBeTruthy();
  });

  it("shows Dismiss only on info alerts and calls onDismiss with the alert id", async () => {
    const onDismiss = vi.fn();
    render(<AlertBanner onDismiss={onDismiss} bridge={bridgeWith([
      alert("info-1", "Info one", { severity: "info" }),
      alert("warning-1", "Warning one", { severity: "warning" }),
      alert("action-1", "Action one", { severity: "action" }),
      alert("stopped-1", "Stopped one", { severity: "stopped" }),
    ])} />);
    await screen.findByText(/Info one/);
    const dismissButtons = screen.getAllByRole("button", { name: "Dismiss" });
    expect(dismissButtons).toHaveLength(1);
    fireEvent.click(dismissButtons[0]);
    expect(onDismiss).toHaveBeenCalledTimes(1);
    expect(onDismiss).toHaveBeenCalledWith("info-1");
  });

  it("treats a missing severity as action", async () => {
    render(<AlertBanner bridge={bridgeWith([alert("legacy", "Legacy alert")])} />);
    const banner = await screen.findByRole("alert");
    expect(banner.getAttribute("data-severity")).toBe("action");
    expect(banner.className).toContain("banner-rose");
    expect(screen.queryByRole("button", { name: "Dismiss" })).toBeNull();
  });
});
