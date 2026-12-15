// AP3: the last ended Autopilot run card. Covers nothing for a missing or active run, every line for an ended
// run, "not recorded" for missing times, and the absence of raw ISO timestamps.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { AutopilotRun } from "../api/bridge";
import { LastRunCard } from "./LastRunCard";

const STARTED = "2026-12-14T22:15:00Z";
const ENDED = "2026-12-15T06:45:00Z";
const TIME_OPTIONS: Intl.DateTimeFormatOptions = { weekday: "short", hour: "2-digit", minute: "2-digit" };

function run(overrides: Partial<AutopilotRun> = {}): AutopilotRun {
  return {
    active: false,
    kind: "back",
    limit: "Until I'm back",
    until_utc: null,
    started_utc: STARTED,
    ended_utc: ENDED,
    end_reason: "The owner was back",
    ...overrides,
  };
}

afterEach(cleanup);

describe("LastRunCard", () => {
  it("renders nothing when there is no run", () => {
    const nullView = render(<LastRunCard run={null} />);
    expect(nullView.container.textContent).toBe("");
    cleanup();
    const undefinedView = render(<LastRunCard run={undefined} />);
    expect(undefinedView.container.textContent).toBe("");
  });

  it("renders nothing for an active run", () => {
    const view = render(<LastRunCard run={run({ active: true, ended_utc: null, end_reason: null })} />);
    expect(view.container.textContent).toBe("");
  });

  it("shows every line for an ended run", () => {
    render(<LastRunCard run={run()} />);

    expect(screen.getByText("Last Autopilot run")).toBeTruthy();
    const started = new Date(STARTED).toLocaleString(undefined, TIME_OPTIONS);
    const ended = new Date(ENDED).toLocaleString(undefined, TIME_OPTIONS);
    expect(screen.getByText(`Started ${started}`)).toBeTruthy();
    expect(screen.getByText(`Ended ${ended}, The owner was back`)).toBeTruthy();
    expect(screen.getByText("Run limit: Until I'm back")).toBeTruthy();
    expect(screen.getByText("The Handback report is on the Handback page.")).toBeTruthy();
  });

  it("shows 'not recorded' for missing times and a missing end reason", () => {
    render(<LastRunCard run={run({ started_utc: null, ended_utc: null, end_reason: null })} />);

    expect(screen.getByText("Started not recorded")).toBeTruthy();
    expect(screen.getByText("Ended not recorded, not recorded")).toBeTruthy();
    expect(screen.getByText("Run limit: Until I'm back")).toBeTruthy();
  });

  it("shows no raw ISO strings", () => {
    const view = render(<LastRunCard run={run()} />);

    expect(view.container.textContent).not.toContain(STARTED);
    expect(view.container.textContent).not.toContain(ENDED);
    expect(view.container.textContent).not.toMatch(/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/);
  });
});
