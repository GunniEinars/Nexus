/// <reference types="vite/client" />
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { StreamStatus } from "../api/bridge";
import type { Snapshot, SupervisorInfo } from "../api/types";
import { formatAge, HealthBar } from "./HealthBar";
import healthBarSource from "./HealthBar.tsx?raw";

afterEach(cleanup);

const NOW = Date.parse("2026-01-01T12:00:00Z");

function supervisor(over: Partial<SupervisorInfo> = {}): SupervisorInfo {
  return {
    running: true,
    pid: 4242,
    last_tick: "2026-01-01T11:59:00Z",
    paused: false,
    stop_requested: false,
    runtime: "python 3.12",
    ...over,
  };
}

function snapshot(over: Partial<Snapshot> = {}): Snapshot {
  return {
    api_version: 1,
    project_id: "p1",
    generated_at_utc: "2026-01-01T12:00:00Z",
    supervisor: supervisor(),
    tasks: [],
    tasks_source: "tasks.json (authoritative)",
    runs: [],
    head_seq: 10,
    drift: [],
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: "deepseek/deepseek-flash",
      architect_model: "opus",
      max_workers: 3,
      auto_architect: false,
      source: "configuration, not an observation",
    },
    ...over,
  };
}

const liveStream: StreamStatus = { state: "live", lastSeq: 42 };

describe("formatAge", () => {
  it("formats seconds, minutes and hours", () => {
    expect(formatAge(new Date(NOW - 5_000).toISOString(), NOW)).toBe("5s ago");
    expect(formatAge(new Date(NOW - 90_000).toISOString(), NOW)).toBe("90s ago");
    expect(formatAge(new Date(NOW - 120_000).toISOString(), NOW)).toBe("2m ago");
    expect(formatAge(new Date(NOW - 90 * 60_000).toISOString(), NOW)).toBe("90m ago");
    expect(formatAge(new Date(NOW - 120 * 60_000).toISOString(), NOW)).toBe("2h ago");
    expect(formatAge(new Date(NOW - 26 * 3_600_000).toISOString(), NOW)).toBe("26h ago");
  });

  it("clamps future timestamps and reports unknown input", () => {
    expect(formatAge(new Date(NOW + 60_000).toISOString(), NOW)).toBe("0s ago");
    expect(formatAge(null, NOW)).toBe("unknown");
    expect(formatAge("not-a-date", NOW)).toBe("unknown");
    expect(formatAge("", NOW)).toBe("unknown");
  });
});

describe("HealthBar", () => {
  it("shows unknown for every item when nothing is known, without an alert", () => {
    render(
      <HealthBar apiReachable={null} stream={null} snapshot={null} lastEventObservedAt={null} now={NOW} />,
    );

    const bar = screen.getByRole("status", { name: "Health" });
    expect(bar).toBeTruthy();
    // API, stream, last event, supervisor and drift are each exactly "unknown".
    expect(screen.getAllByText("unknown")).toHaveLength(5);
    expect(screen.getByText("worker unknown (configured)")).toBeTruthy();
    expect(screen.getByText("principal unknown (configured)")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("renders a healthy project", () => {
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot()}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        newestSeq={42}
        now={NOW}
      />,
    );

    expect(screen.getByText("reachable")).toBeTruthy();
    expect(screen.getByText("live")).toBeTruthy();
    expect(screen.getByText("last seq 42")).toBeTruthy();
    expect(screen.getByText("5s ago")).toBeTruthy();
    expect(screen.getByText("running (pid 4242)")).toBeTruthy();
    expect(screen.getByText("none")).toBeTruthy();
    expect(screen.getByText("worker deepseek/deepseek-flash (configured)")).toBeTruthy();
    expect(screen.getByText("principal opus (configured)")).toBeTruthy();
    expect(screen.queryByText("dispatch paused")).toBeNull();
    expect(screen.queryByText("stop requested")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the newest retained seq, not the stale stream status seq", () => {
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot()}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        newestSeq={57}
        now={NOW}
      />,
    );

    expect(screen.getByText("last seq 57")).toBeTruthy();
    expect(screen.queryByText("last seq 42")).toBeNull();
  });

  it("shows 'last seq unknown' when the newest seq is null or undefined", () => {
    const { rerender } = render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot()}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        newestSeq={null}
        now={NOW}
      />,
    );
    expect(screen.getByText("last seq unknown")).toBeTruthy();
    expect(screen.queryByText("last seq 42")).toBeNull();

    rerender(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot()}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        now={NOW}
      />,
    );
    expect(screen.getByText("last seq unknown")).toBeTruthy();
    expect(screen.queryByText("last seq 42")).toBeNull();
  });

  it("surfaces a degraded state and treats auth-hold text as literal text", () => {
    const holdText = "<b>hold</b> & <script>alert(1)</script>";
    render(
      <HealthBar
        apiReachable={false}
        apiError="connection refused"
        stream={{ state: "reconnecting", lastSeq: 9, detail: "retrying in 2s" }}
        snapshot={snapshot({
          supervisor: supervisor({ paused: true, stop_requested: true }),
          drift: ["task T1 missing", "run R2 ended"],
          auth_hold: holdText,
        })}
        lastEventObservedAt={new Date(NOW - 125_000).toISOString()}
        now={NOW}
      />,
    );

    expect(screen.getByText("unreachable")).toBeTruthy();
    expect(screen.getByText(/connection refused/)).toBeTruthy();
    const reconnect = screen.getByText("reconnecting");
    expect(reconnect.className).toContain("warn");
    expect(screen.getByText(/retrying in 2s/)).toBeTruthy();
    expect(screen.getByText("2m ago")).toBeTruthy();
    expect(screen.getByText("dispatch paused")).toBeTruthy();
    expect(screen.getByText("stop requested")).toBeTruthy();
    const drift = screen.getByText("task T1 missing, run R2 ended");
    expect(drift.className).toContain("warn");

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("Auth hold — principal activations halted:");
    expect(alert.textContent).toContain(holdText);
    // HTML-like text stays text: no element is created from it.
    expect(screen.getByText(holdText)).toBeTruthy();
    expect(alert.querySelector("b")).toBeNull();
    expect(alert.querySelector("script")).toBeNull();
  });

  it("warns that the local API serves an older runtime, with the ids", () => {
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot({
          api_runtime: { serving: "rt-20260101-aaaa", promoted: "rt-20260202-bbbb", stale: true },
        })}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        now={NOW}
      />,
    );

    expect(screen.getByText("Local API serves an older runtime — restart the API")).toBeTruthy();
    expect(screen.getByText("serving rt-20260101-aaaa · promoted rt-20260202-bbbb")).toBeTruthy();
    // A status, not an alert: the Health region plus the warning item.
    expect(screen.getAllByRole("status")).toHaveLength(2);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("restarts from the stale warning only when a handler is given", () => {
    const onRestartApi = vi.fn();
    const stale = snapshot({ api_runtime: { serving: "rt-old", promoted: "rt-new", stale: true } });
    const base = { apiReachable: true, stream: liveStream, lastEventObservedAt: new Date(NOW - 5_000).toISOString(), now: NOW };
    const { rerender } = render(<HealthBar {...base} snapshot={stale} onRestartApi={onRestartApi} />);

    fireEvent.click(screen.getByRole("button", { name: "Restart API" }));
    expect(onRestartApi).toHaveBeenCalledTimes(1);

    rerender(<HealthBar {...base} snapshot={stale} onRestartApi={onRestartApi} restarting />);
    const busy = screen.getByRole("button", { name: "Restarting…" }) as HTMLButtonElement;
    expect(busy.disabled).toBe(true);

    // Not stale: no control even with a handler.
    rerender(<HealthBar {...base} snapshot={snapshot({ api_runtime: { serving: "rt", promoted: "rt", stale: false } })}
                        onRestartApi={onRestartApi} />);
    expect(screen.queryByRole("button", { name: "Restart API" })).toBeNull();

    // Stale but no handler: text only, the T7C behaviour.
    rerender(<HealthBar {...base} snapshot={stale} />);
    expect(screen.queryByRole("button", { name: "Restart API" })).toBeNull();
  });

  it("does not warn when the API runtime is not stale", () => {
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot({
          api_runtime: { serving: "rt-20260101-aaaa", promoted: "rt-20260202-bbbb", stale: false },
        })}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        now={NOW}
      />,
    );

    expect(screen.queryByText(/Local API serves an older runtime/)).toBeNull();
    expect(screen.queryByText(/promoted/)).toBeNull();
    expect(screen.getAllByRole("status")).toHaveLength(1);
  });

  it("does not warn when an older API omits api_runtime", () => {
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot()}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        now={NOW}
      />,
    );

    expect(screen.queryByText(/Local API serves an older runtime/)).toBeNull();
  });

  it("does not warn when api_runtime is null", () => {
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot({ api_runtime: null })}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        now={NOW}
      />,
    );

    expect(screen.queryByText(/Local API serves an older runtime/)).toBeNull();
  });

  it("renders stale runtime ids as literal text", () => {
    const serving = "<b>serving</b>";
    const promoted = "<script>alert(1)</script>";
    render(
      <HealthBar
        apiReachable={true}
        stream={liveStream}
        snapshot={snapshot({ api_runtime: { serving, promoted, stale: true } })}
        lastEventObservedAt={new Date(NOW - 5_000).toISOString()}
        now={NOW}
      />,
    );

    const ids = screen.getByText(`serving ${serving} · promoted ${promoted}`);
    expect(ids.textContent).toBe(`serving ${serving} · promoted ${promoted}`);
    // HTML-like text stays text: no element is created from it.
    expect(ids.querySelector("b")).toBeNull();
    expect(ids.querySelector("script")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("never uses HTML injection", () => {
    expect(healthBarSource).not.toMatch(/dangerouslySetInnerHTML/);
    expect(healthBarSource).not.toMatch(/\binnerHTML\b/);
  });
});
