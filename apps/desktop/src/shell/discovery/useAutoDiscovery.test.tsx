// N27 (audit 3.15): automatic rediscovery. A stale or missing profile is refreshed once through the existing
// `host_discover` control; a fresh profile, a run in the last 24 h, an older API or a failed run are all quiet. The
// calm notice shows for 10 s. Fake timers and FakeBridge keep this deterministic and free.
import { act, cleanup, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../../api/bridge";
import type { HostInfo, HostProfile } from "../../api/types";
import {
  AUTO_DISCOVERY_INTERVAL_MS, AUTO_DISCOVERY_LAST_RUN_KEY, DISCOVERY_NOTICE_MS, DISCOVERY_NOTICE_TEXT,
  DiscoveryNotice, discoveryIsStale, useAutoDiscovery,
} from "./useAutoDiscovery";

const HOUR = 60 * 60 * 1000;
const BASE = Date.parse("2026-12-11T12:00:00Z");

let clock = BASE;
const now = () => clock;

function profileAged(ageMs: number): HostProfile {
  return {
    host_id: "host-test", name: "Test computer",
    discovered_utc: new Date(BASE - ageMs).toISOString(),
    python: "3.12", data_root: "C:/state",
    hardware: { os: "win32", machine: "AMD64", logical_cpus: 8 },
    tools: {}, notes: [],
  };
}

/** A host profile found `ageMs` ago; null means no profile has been discovered yet. */
function hostWith(ageMs: number | null): HostInfo {
  return {
    identity: null,
    profile: ageMs === null ? null : profileAged(ageMs),
    stale_hint: ageMs === null ? "not discovered yet" : "",
  };
}

function bridgeWith(host: HostInfo): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, host });
}

async function flush() {
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });
}

beforeEach(() => {
  clock = BASE;
  try { localStorage.clear(); } catch { /* no storage */ }
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  try { localStorage.clear(); } catch { /* no storage */ }
});

describe("discoveryIsStale", () => {
  it("treats a missing, unreadable or older-than-a-day time as stale, and a recent one as fresh", () => {
    expect(discoveryIsStale(null, BASE)).toBe(true);
    expect(discoveryIsStale(undefined, BASE)).toBe(true);
    expect(discoveryIsStale("not a date", BASE)).toBe(true);
    expect(discoveryIsStale(profileAged(2 * HOUR).discovered_utc, BASE)).toBe(false);
    expect(discoveryIsStale(profileAged(AUTO_DISCOVERY_INTERVAL_MS).discovered_utc, BASE)).toBe(false);
    expect(discoveryIsStale(profileAged(AUTO_DISCOVERY_INTERVAL_MS + 1).discovered_utc, BASE)).toBe(true);
  });
});

describe("useAutoDiscovery", () => {
  it("runs the rediscover control once for a stale profile and shows the notice for 10 s", async () => {
    const bridge = bridgeWith(hostWith(25 * HOUR));
    const { result } = renderHook(() => useAutoDiscovery(bridge, now));

    await flush();
    expect(bridge.controls.map((c) => c.action)).toEqual(["host_discover"]);
    expect(result.current.notice).toBe(true);
    expect(localStorage.getItem(AUTO_DISCOVERY_LAST_RUN_KEY)).toBe(String(BASE));

    await act(async () => { await vi.advanceTimersByTimeAsync(DISCOVERY_NOTICE_MS); });
    expect(result.current.notice).toBe(false);
  });

  it("does nothing for a profile discovered less than a day ago", async () => {
    const bridge = bridgeWith(hostWith(2 * HOUR));
    const { result } = renderHook(() => useAutoDiscovery(bridge, now));

    await flush();
    expect(bridge.controls).toEqual([]);
    expect(result.current.notice).toBe(false);
    expect(localStorage.getItem(AUTO_DISCOVERY_LAST_RUN_KEY)).toBeNull();
  });

  it("treats a missing profile as needing discovery", async () => {
    const bridge = bridgeWith(hostWith(null));
    const { result } = renderHook(() => useAutoDiscovery(bridge, now));

    await flush();
    expect(bridge.controls.map((c) => c.action)).toEqual(["host_discover"]);
    expect(result.current.notice).toBe(true);
  });

  it("does not run a second time within 24 h, then runs again after the day has passed", async () => {
    const first = bridgeWith(hostWith(25 * HOUR));
    const one = renderHook(() => useAutoDiscovery(first, now));
    await flush();
    expect(first.controls).toHaveLength(1);
    one.unmount();

    clock = BASE + 23 * HOUR; // still inside the 24 h window
    const second = bridgeWith(hostWith(25 * HOUR));
    const two = renderHook(() => useAutoDiscovery(second, now));
    await flush();
    expect(second.controls).toEqual([]);
    two.unmount();

    clock = BASE + 25 * HOUR; // window reopened
    const third = bridgeWith(hostWith(25 * HOUR));
    const three = renderHook(() => useAutoDiscovery(third, now));
    await flush();
    expect(third.controls.map((c) => c.action)).toEqual(["host_discover"]);
    three.unmount();
  });

  it("never throws when the rediscover control fails; it only warns and hides the notice", async () => {
    const bridge = bridgeWith(hostWith(25 * HOUR));
    bridge.controlErrors = { host_discover: "launcher refused discovery" };
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);

    const { result } = renderHook(() => useAutoDiscovery(bridge, now));
    await flush();

    expect(result.current.notice).toBe(false);
    expect(bridge.controls).toHaveLength(1);
    expect(warn).toHaveBeenCalled();
    // The attempt is remembered, so a failing control is not retried on every mount.
    expect(localStorage.getItem(AUTO_DISCOVERY_LAST_RUN_KEY)).toBe(String(BASE));
  });

  it("stays quiet when the profile cannot be read (an older NEXUS)", async () => {
    const bridge = bridgeWith(hostWith(25 * HOUR));
    bridge.host = async () => { throw new Error("HTTP 404: not found"); };
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);

    const { result } = renderHook(() => useAutoDiscovery(bridge, now));
    await flush();

    expect(result.current.notice).toBe(false);
    expect(bridge.controls).toEqual([]);
    expect(warn).toHaveBeenCalled();
  });
});

describe("DiscoveryNotice", () => {
  it("renders the calm one-line notice after a run and removes it after ten seconds", async () => {
    const bridge = bridgeWith(hostWith(25 * HOUR));
    render(<DiscoveryNotice bridge={bridge} now={now} />);
    await flush();

    expect(screen.getByText(DISCOVERY_NOTICE_TEXT)).toBeTruthy();
    expect(bridge.controls.map((c) => c.action)).toEqual(["host_discover"]);

    await act(async () => { await vi.advanceTimersByTimeAsync(DISCOVERY_NOTICE_MS); });
    expect(screen.queryByText(DISCOVERY_NOTICE_TEXT)).toBeNull();
  });

  it("renders nothing when the profile is fresh", async () => {
    const bridge = bridgeWith(hostWith(HOUR));
    const { container } = render(<DiscoveryNotice bridge={bridge} now={now} />);
    await flush();

    expect(container.textContent).toBe("");
    expect(bridge.controls).toEqual([]);
  });
});
