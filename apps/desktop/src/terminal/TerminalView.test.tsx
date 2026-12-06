import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Snapshot, TaskView } from "../api/types";
import { FakeTerminalBridge, type TerminalSessionInfo } from "./bridge";
import { TERMINAL_OPTIONS } from "./xterm";
import { TerminalView } from "./TerminalView";

type DataCb = (data: string) => void;
type ResizeCb = (size: { cols: number; rows: number }) => void;

const hoisted = vi.hoisted(() => {
  const terminals: MockTerminal[] = [];
  const fitAddons: MockFitAddon[] = [];

  class MockTerminal {
    options: Record<string, unknown>;
    write = vi.fn();
    loadAddon = vi.fn((addon: MockFitAddon) => { addon.attach(this); });
    open = vi.fn();
    dispose = vi.fn();
    focus = vi.fn();
    getSelection = vi.fn(() => "selected text");
    private dataCbs: DataCb[] = [];
    private resizeCbs: ResizeCb[] = [];
    constructor(options: Record<string, unknown>) {
      this.options = options;
      terminals.push(this);
    }
    onData(cb: DataCb): { dispose: () => void } {
      this.dataCbs.push(cb);
      return { dispose: () => { this.dataCbs = this.dataCbs.filter((item) => item !== cb); } };
    }
    onResize(cb: ResizeCb): { dispose: () => void } {
      this.resizeCbs.push(cb);
      return { dispose: () => { this.resizeCbs = this.resizeCbs.filter((item) => item !== cb); } };
    }
    emitData(data: string): void {
      for (const cb of [...this.dataCbs]) cb(data);
    }
    emitResize(cols: number, rows: number): void {
      for (const cb of [...this.resizeCbs]) cb({ cols, rows });
    }
  }

  class MockFitAddon {
    term: MockTerminal | null = null;
    dims = { cols: 100, rows: 40 };
    fit = vi.fn(() => { this.term?.emitResize(this.dims.cols, this.dims.rows); });
    proposeDimensions = vi.fn(() => ({ ...this.dims }));
    constructor() { fitAddons.push(this); }
    attach(term: MockTerminal): void { this.term = term; }
  }

  return { terminals, fitAddons, MockTerminal, MockFitAddon };
});

vi.mock("@xterm/xterm", () => ({ Terminal: hoisted.MockTerminal }));
vi.mock("@xterm/addon-fit", () => ({ FitAddon: hoisted.MockFitAddon }));

class ResizeObserverStub {
  static instances: ResizeObserverStub[] = [];
  private cb: ResizeObserverCallback;
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
  constructor(cb: ResizeObserverCallback) {
    this.cb = cb;
    ResizeObserverStub.instances.push(this);
  }
  trigger(): void {
    this.cb([], this as unknown as ResizeObserver);
  }
}

const task = (id: string): TaskView => ({
  id, state: "READY", attempts: 0, branch: id.toLowerCase(), base: "main", worktree: null, depends_on: [],
  priority: 50, model: null, session_id: null, started: null, write_scope: null,
});

const snapshot: Snapshot = {
  api_version: 1,
  project_id: "p1",
  generated_at_utc: "t",
  supervisor: { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "rt" },
  tasks: [task("T1"), task("T2")],
  tasks_source: "sqlite (authoritative)",
  runs: [],
  head_seq: 1,
  drift: [],
  lease: null,
  auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: false, source: "test" },
};

let fake: FakeTerminalBridge;

function setup(seed: { sessions?: TerminalSessionInfo[] } = {}) {
  fake = new FakeTerminalBridge(seed);
  return fake;
}

function renderView() {
  return render(<TerminalView bridge={fake} projectId="p1" snapshot={snapshot} onOpenRuns={() => undefined} />);
}

function openButton(): HTMLElement {
  return screen.getByRole("button", { name: "Open" });
}

async function openSession(profile: "owner" | "task-low" = "owner", taskId = "T1"): Promise<void> {
  if (profile !== "owner") {
    fireEvent.change(screen.getByLabelText("Terminal profile"), { target: { value: profile } });
    fireEvent.change(screen.getByLabelText("Task"), { target: { value: taskId } });
  }
  fireEvent.click(openButton());
  await waitFor(() => expect(fake.opens.length).toBeGreaterThan(0));
}

async function latestTerminal(): Promise<(typeof hoisted.terminals)[number]> {
  await waitFor(() => expect(hoisted.terminals.length).toBeGreaterThan(0));
  return hoisted.terminals[hoisted.terminals.length - 1];
}

function writesText(): string {
  return fake.writes.map((write) => write.data).join("");
}

function setClipboard(readText: () => Promise<string>) {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { readText, writeText: vi.fn(async () => undefined) },
  });
}

beforeEach(() => {
  hoisted.terminals.length = 0;
  hoisted.fitAddons.length = 0;
  ResizeObserverStub.instances = [];
  Object.defineProperty(globalThis, "ResizeObserver", { value: ResizeObserverStub, configurable: true, writable: true });
  setClipboard(async () => "");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("terminal open", () => {
  it("opens the owner profile and the task-low profile with exact camelCase args", async () => {
    setup();
    renderView();
    await waitFor(() => expect(fake.listCalls).toBe(1));

    fireEvent.click(openButton());
    await waitFor(() => expect(fake.opens).toHaveLength(1));
    expect(fake.opens[0]).toEqual({ projectId: "p1", taskId: null, profile: "owner", cols: 80, rows: 24 });

    fireEvent.change(screen.getByLabelText("Terminal profile"), { target: { value: "task-low" } });
    fireEvent.change(screen.getByLabelText("Task"), { target: { value: "T2" } });
    fireEvent.click(openButton());
    await waitFor(() => expect(fake.opens).toHaveLength(2));
    expect(fake.opens[1]).toEqual({ projectId: "p1", taskId: "T2", profile: "task-low", cols: 80, rows: 24 });
  });

  it("refuses task-low without a task and opens the legitimate path once a task is chosen (D26)", async () => {
    setup();
    renderView();
    await waitFor(() => expect(fake.listCalls).toBe(1));

    fireEvent.change(screen.getByLabelText("Terminal profile"), { target: { value: "task-low" } });
    expect((openButton() as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Choose a task for the task sandbox.")).toBeTruthy();
    fireEvent.click(openButton());
    expect(fake.opens).toHaveLength(0);

    fireEvent.change(screen.getByLabelText("Task"), { target: { value: "T1" } });
    expect((openButton() as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(openButton());
    await waitFor(() => expect(fake.opens).toHaveLength(1));
    expect(fake.opens[0]).toMatchObject({ taskId: "T1", profile: "task-low" });
  });

  it("caps the tab list at four sessions, with a visible reason", async () => {
    setup();
    renderView();
    await waitFor(() => expect(fake.listCalls).toBe(1));

    for (let i = 0; i < 4; i++) {
      fireEvent.click(openButton());
      await waitFor(() => expect(fake.opens).toHaveLength(i + 1));
    }
    expect((openButton() as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Maximum 4 terminal sessions. Close one first.")).toBeTruthy();
    fireEvent.click(openButton());
    expect(fake.opens).toHaveLength(4);
  });
});

describe("terminal data flow", () => {
  it("writes typed input through the bridge", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();

    act(() => term.emitData("Get-Location\r"));
    expect(fake.writes.map((write) => write.data)).toEqual(["Get-Location\r"]);
  });

  it("splits input larger than 64 KiB into UTF-8 chunks of at most 64 KiB", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();

    const big = "x".repeat(70_000);
    act(() => term.emitData(big));

    expect(fake.writes).toHaveLength(2);
    expect(fake.writes.every((write) => write.bytes <= 64 * 1024)).toBe(true);
    expect(fake.writes.map((write) => write.data).join("")).toBe(big);
  });

  it("renders a data event into xterm and ignores another session id", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();
    await waitFor(() => expect(fake.subscriberCount).toBe(1));

    act(() => fake.emit({ session_id: "fake-1", kind: "data", data: "hello" }));
    expect(term.write).toHaveBeenCalledWith("hello");

    act(() => fake.emit({ session_id: "not-this-session", kind: "data", data: "for another tab" }));
    expect(term.write).not.toHaveBeenCalledWith("for another tab");
  });

  it("clamps resize to cols 20-400 and rows 5-200", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();

    act(() => term.emitResize(500, 2));
    expect(fake.resizes.at(-1)).toEqual({ sessionId: "fake-1", cols: 400, rows: 5 });

    act(() => term.emitResize(1, 900));
    expect(fake.resizes.at(-1)).toEqual({ sessionId: "fake-1", cols: 20, rows: 200 });
  });

  it("fits on a container resize through the debounced ResizeObserver", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();
    const addon = hoisted.fitAddons[0];
    const observer = ResizeObserverStub.instances.at(-1);
    expect(observer).toBeTruthy();

    addon.dims = { cols: 123, rows: 45 };
    act(() => observer!.trigger());
    await waitFor(() => expect(fake.resizes.at(-1)).toEqual({ sessionId: "fake-1", cols: 123, rows: 45 }));
    expect(addon.fit).toHaveBeenCalled();
    expect(term.write).not.toHaveBeenCalled();
  });
});

describe("terminal lifecycle", () => {
  it("confirms before closing a running session and dismisses an ended one", async () => {
    setup();
    renderView();
    await openSession();
    const label = "p1 · main · owner";

    fireEvent.click(screen.getByRole("button", { name: `Close ${label}` }));
    expect(fake.closes).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(fake.closes).toHaveLength(0);

    fireEvent.click(screen.getByRole("button", { name: `Close ${label}` }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Confirm" })); });
    await waitFor(() => expect(fake.closes).toEqual(["fake-1"]));
    expect(screen.getAllByText("ended").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: `Close ${label}` }));
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
  });

  it("confirms close-all before calling terminal_close_all", async () => {
    setup();
    renderView();
    await openSession();

    fireEvent.click(screen.getByRole("button", { name: "Close all" }));
    expect(fake.closeAllCalls).toBe(0);
    expect(screen.getByRole("dialog", { name: "Confirm terminal action" })).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Confirm" })); });
    await waitFor(() => expect(fake.closeAllCalls).toBe(1));
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
  });

  it("shows ended (exit N) and keeps the tab until dismissed", async () => {
    setup();
    renderView();
    await openSession();
    await waitFor(() => expect(fake.subscriberCount).toBe(1));

    act(() => fake.emit({ session_id: "fake-1", kind: "exit", exit_code: 7 }));
    expect(screen.getAllByText("ended (exit 7)").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
  });

  it("shows a task-low session as ended after an emergency project close, with no polling", async () => {
    setup();
    renderView();
    await waitFor(() => expect(fake.listCalls).toBe(1));
    await openSession("task-low", "T1");
    await waitFor(() => expect(fake.subscriberCount).toBe(1));
    expect(screen.queryByText("ended")).toBeNull();

    await act(async () => { expect(await fake.closeProject("p1", "task-low")).toBe(1); });

    expect(screen.getAllByText("ended").length).toBeGreaterThan(0);
    expect(screen.getByText("p1 · T1 · task-low")).toBeTruthy();
  });

  it("shows terminal_list survivors with their reported state and attaches the stream", async () => {
    setup({
      sessions: [
        { session_id: "srv-run", project_id: "p1", task_id: null, profile: "owner", integrity: "medium",
          started_utc: "t", state: "running", exit_code: null },
        { session_id: "srv-end", project_id: "p2", task_id: "T9", profile: "task-low", integrity: "low",
          started_utc: "t", state: "ended", exit_code: 2 },
      ],
    });
    renderView();
    await waitFor(() => expect(fake.listCalls).toBe(1));
    await waitFor(() => expect(screen.getAllByRole("tab")).toHaveLength(2));
    expect(screen.getByText("p1 · main · owner")).toBeTruthy();
    expect(screen.getByText("p2 · T9 · task-low")).toBeTruthy();
    expect(screen.getAllByText("ended (exit 2)").length).toBeGreaterThan(0);

    await waitFor(() => expect(hoisted.terminals.length).toBeGreaterThanOrEqual(2));
    await waitFor(() => expect(fake.subscriberCount).toBe(1));
    act(() => fake.emit({ session_id: "srv-run", kind: "data", data: "restored" }));
    const wroteRestored = hoisted.terminals.some((term) =>
      term.write.mock.calls.some((call) => call[0] === "restored"));
    expect(wroteRestored).toBe(true);
  });
});

describe("terminal banners and paste", () => {
  it("shows the permanent banner from the open result for both profiles", async () => {
    setup();
    renderView();
    await openSession("owner");
    const ownerBanner = screen.getByText("OWNER TERMINAL · MEDIUM · NOT A SANDBOX");
    expect(ownerBanner.closest(".term-banner")?.className).toContain("is-owner");

    await openSession("task-low", "T2");
    const lowBanner = screen.getByText("TASK SANDBOX · LOW · CLONE OF T2");
    expect(lowBanner.closest(".term-banner")?.className).toContain("is-low");
  });

  it("asks before a multi-line paste (showing the line count); cancel writes nothing, confirm writes", async () => {
    setup();
    renderView();
    await openSession();
    setClipboard(async () => "a\nb\nc");

    fireEvent.click(screen.getByRole("button", { name: "Paste" }));
    await waitFor(() => expect(screen.getByText(/3 lines/)).toBeTruthy());
    expect(writesText()).toBe("");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(writesText()).toBe("");

    fireEvent.click(screen.getByRole("button", { name: "Paste" }));
    await waitFor(() => expect(screen.getByText(/3 lines/)).toBeTruthy());
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Confirm" })); });
    await waitFor(() => expect(writesText()).toBe("a\nb\nc"));
  });

  it("writes a single-line paste directly without a confirmation", async () => {
    setup();
    renderView();
    await openSession();
    setClipboard(async () => "Get-Date");

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Paste" })); });
    await waitFor(() => expect(writesText()).toBe("Get-Date"));
    expect(screen.queryByRole("dialog", { name: "Confirm terminal action" })).toBeNull();
  });

  it("copies only the explicit selection on the Copy selection action", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Copy selection" })); });
    expect(term.getSelection).toHaveBeenCalled();
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith("selected text");
  });
});

describe("terminal renderer and persistence rules", () => {
  it("loads exactly one FitAddon and uses the hardened xterm options", async () => {
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();

    expect(term.loadAddon).toHaveBeenCalledTimes(1);
    expect(term.loadAddon.mock.calls[0][0]).toBeInstanceOf(hoisted.MockFitAddon);
    expect(hoisted.fitAddons).toHaveLength(1);

    expect(TERMINAL_OPTIONS.scrollback).toBe(5000);
    expect(TERMINAL_OPTIONS.allowProposedApi).toBe(false);
    expect(TERMINAL_OPTIONS.logLevel).toBe("error");
    expect(TERMINAL_OPTIONS.windowsPty).toEqual({ backend: "conpty" });

    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);
    TERMINAL_OPTIONS.linkHandler?.activate?.({} as MouseEvent, "https://example.invalid", {
      start: { x: 1, y: 1 }, end: { x: 2, y: 2 },
    });
    expect(openSpy).not.toHaveBeenCalled();
  });

  it("never writes to local or session storage", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    setup();
    renderView();
    await openSession();
    const term = await latestTerminal();
    act(() => fake.emit({ session_id: "fake-1", kind: "data", data: "hello" }));
    act(() => term.emitData("typed"));
    setClipboard(async () => "one line");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Paste" })); });
    await waitFor(() => expect(writesText()).toContain("typed"));

    expect(setItem).not.toHaveBeenCalled();
  });
});
