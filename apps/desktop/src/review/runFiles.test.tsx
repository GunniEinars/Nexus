// R21A regression: the Runs & review Files tab could not be opened while the run's events were still loading,
// because the tab bar rendered only after they resolved. The 2026-12-07 probe clicked Files once, the click was
// lost, and the screenshot still showed the Timeline tab. The Files listing itself is independent of run events.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { EventPage, RunView, TaskTree } from "../api/types";
import { RunInspector } from "../views/RunInspector";

const PROJECT = "p1";
const TASK = "R19B";

const run: RunView = {
  run_id: "R19B-1",
  task_id: TASK,
  attempt: 1,
  role: "worker",
  provider: "deepseek",
  model: "deepseek/deepseek-flash",
  session_id: "session-r19b",
  started_utc: "2026-12-07T10:00:00.000Z",
  ended_utc: null,
  exit_code: null,
  last_seq: 40,
};

const tree: TaskTree = {
  task: TASK,
  ref: "branch",
  ref_name: "r19b",
  path: "",
  entries: [
    { name: "src", path: "src", type: "dir", size: null },
    { name: "README.md", path: "README.md", type: "file", size: 10 },
  ],
  truncated: false,
  note: "Only committed content of the task branch is shown; uncommitted worktree changes are not shown.",
};

function defer<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("RunInspector Files tab (R21A)", () => {
  it("opens Files before the run's events resolve and lists the task tree", async () => {
    const events = defer<EventPage>();
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: { [PROJECT]: [] },
      trees: { [`${PROJECT}:${TASK}:branch:`]: tree },
    });
    vi.spyOn(bridge, "events").mockReturnValue(events.promise);

    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    // The tab bar is available while the events are still loading, so a single click lands.
    const files = screen.getByRole("tab", { name: /^Files/ });
    fireEvent.click(files);
    expect(files.getAttribute("aria-selected")).toBe("true");

    const panel = screen.getByLabelText("Files");
    expect(await within(panel).findByRole("button", { name: "src" })).toBeTruthy();
    expect(await within(panel).findByText("README.md")).toBeTruthy();

    // Resolving the run events afterwards must not unmount or reset the Files panel.
    await act(async () => { events.resolve({ events: [], next_after: 0 }); });
    expect(screen.getByLabelText("Files")).toBe(panel);
    expect(within(panel).getByRole("button", { name: "src" })).toBeTruthy();
  });

  it("keeps the legitimate tab path: Files shows the listing after events have loaded", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: { [PROJECT]: [] },
      trees: { [`${PROJECT}:${TASK}:branch:`]: tree },
    });
    render(<RunInspector bridge={bridge} projectId={PROJECT} run={run} />);

    fireEvent.click(await screen.findByRole("tab", { name: /^Files/ }));
    const panel = screen.getByLabelText("Files");
    expect(await within(panel).findByRole("button", { name: "src" })).toBeTruthy();
  });
});
