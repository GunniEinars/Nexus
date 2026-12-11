// N23: the readiness strip above Send. A fully seeded FakeBridge shows the calm ready line; a blocked project
// shows each reason with the fix; an older NEXUS (null answers) shows a calm note, never an error.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { AlertsInfo, AutonomyInfo } from "../../api/bridge";
import type { ActivationInfo, Snapshot } from "../../api/types";
import { MissionReadiness, READINESS_READY, READINESS_UNAVAILABLE } from "./MissionReadiness";

const PROJECT = "demo";

function snapshot(over: Partial<Snapshot> = {}): Snapshot {
  return {
    api_version: 1,
    project_id: PROJECT,
    generated_at_utc: "2026-12-11T00:00:00Z",
    supervisor: { running: true, pid: 4242, last_tick: null, paused: false, stop_requested: false, runtime: null },
    tasks: [],
    tasks_source: "test",
    runs: [],
    head_seq: 0,
    drift: null,
    lease: null,
    auth_hold: null,
    configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: true, source: "test" },
    ...over,
  };
}

function activation(over: Partial<ActivationInfo> = {}): ActivationInfo {
  return {
    allowance: { date: "2026-12-11", limit: 20, default: 20, temporary: false, reason: "" },
    consumed: 3,
    remaining: 17,
    reset: "2026-12-12T00:00:00Z",
    timezone: "Europe/Berlin",
    utc_offset: "+01:00",
    paused: false,
    breaker_open: false,
    network_wait: false,
    history: [],
    ...over,
  };
}

function bridgeWith(over: {
  activations?: ActivationInfo | null;
  autonomy?: AutonomyInfo | null;
  alerts?: AlertsInfo | null;
} = {}): FakeBridge {
  return new FakeBridge({
    projects: [],
    snapshots: {},
    events: {},
    activationsInfo: { [PROJECT]: over.activations === undefined ? activation() : over.activations },
    autonomyInfo: over.autonomy === undefined ? { paused: false, since: null, reason: null } : over.autonomy,
    alertsInfo: over.alerts === undefined ? { alerts: [] } : over.alerts,
  });
}

afterEach(cleanup);

describe("MissionReadiness", () => {
  it("says the principal will pick it up when nothing blocks the mission", async () => {
    render(<MissionReadiness bridge={bridgeWith()} projectId={PROJECT} snapshot={snapshot()} />);

    expect(await screen.findByText(READINESS_READY)).toBeTruthy();
    const strip = screen.getByRole("status", { name: "Mission readiness" });
    expect(within(strip).queryByText(READINESS_UNAVAILABLE)).toBeNull();
    expect(strip.textContent).not.toContain("This mission will wait");
  });

  it("lists the blockers from the snapshot with the fix the owner can take", async () => {
    render(<MissionReadiness
      bridge={bridgeWith()}
      projectId={PROJECT}
      snapshot={snapshot({
        auth_hold: "the Claude sign-in no longer matches",
        configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: false, source: "test" },
      })}
    />);

    const strip = screen.getByRole("status", { name: "Mission readiness" });
    expect(await within(strip).findByText("This mission will wait")).toBeTruthy();
    expect(within(strip).getByText("The automatic principal is off for this project.")).toBeTruthy();
    expect(within(strip).getByText(/Turn on automatic activation in Settings → Runtime/)).toBeTruthy();
    expect(within(strip).getByText("An authentication hold is stopping principal activations.")).toBeTruthy();
    expect(within(strip).getByText(/Sign in to Claude again to clear the hold/)).toBeTruthy();
    expect(within(strip).queryByText(READINESS_READY)).toBeNull();
  });

  it("lists the allowance, autonomy, supervisor and Claude-limit blockers from the bridge", async () => {
    render(<MissionReadiness
      bridge={bridgeWith({
        activations: activation({ remaining: 0, consumed: 20 }),
        autonomy: { paused: true, since: "2026-12-11T01:00:00Z", reason: "owner" },
        alerts: { alerts: [{ id: "claude-limit-1", message: "Claude limit reached", since: null }] },
      })}
      projectId={PROJECT}
      snapshot={snapshot({ supervisor: { running: false, pid: null, last_tick: null, paused: true,
        stop_requested: false, runtime: null } })}
    />);

    const strip = screen.getByRole("status", { name: "Mission readiness" });
    expect(await within(strip).findByText("Today's allowance of automatic activations is used up.")).toBeTruthy();
    expect(within(strip).getByText("All autonomy is paused.")).toBeTruthy();
    expect(within(strip).getByText("The supervisor is not running.")).toBeTruthy();
    expect(within(strip).getByText("This project is paused.")).toBeTruthy();
    expect(within(strip).getByText("A Claude usage limit alert is active.")).toBeTruthy();
  });

  it("shows a calm note, not an error, when the bridge answers null on an older NEXUS", async () => {
    render(<MissionReadiness
      bridge={bridgeWith({ activations: null, autonomy: null, alerts: null })}
      projectId={PROJECT}
      snapshot={snapshot()}
    />);

    const strip = screen.getByRole("status", { name: "Mission readiness" });
    expect(await within(strip).findByText(READINESS_UNAVAILABLE)).toBeTruthy();
    expect(within(strip).queryByText(READINESS_READY)).toBeNull();
    expect(within(strip).queryByText("This mission will wait")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
