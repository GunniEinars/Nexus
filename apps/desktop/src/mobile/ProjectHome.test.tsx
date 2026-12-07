import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DccEvent, Snapshot, TaskView } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { ProjectHome } from "./ProjectHome";

const sup = { running: true, pid: 42, last_tick: "t", paused: false, stop_requested: false, runtime: "abc" };

const task = (id: string, state: string, model: string | null = null): TaskView => ({
  id, state, attempts: 1, branch: `branch-${id}`, base: "main", worktree: null, depends_on: [],
  priority: 50, model, session_id: null, started: null, write_scope: null,
});

const snapshot: Snapshot = {
  api_version: 1, project_id: "p1", generated_at_utc: "t", supervisor: sup,
  tasks_source: "tasks.json (authoritative)",
  tasks: [task("T1", "RUNNING", "deepseek/flash"), task("T2", "WORKER_FAILED")],
  runs: [], head_seq: 5, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: "deepseek/flash", architect_model: "opus", max_workers: 2, auto_architect: false, source: "config" },
};

const event = (seq: number, kind: string, extra: Partial<DccEvent> = {}): DccEvent => ({
  seq, event_id: `e${seq}`, kind, observed_at_utc: "2026-12-05T00:00:00Z", recorded_at_utc: "t",
  project_id: "p1", mission_id: null, task_id: null, attempt: null, run_id: null, source: "supervisor",
  actor_role: "supervisor", actor_id: null, provider: null, model: null, session_id: null,
  provenance: "supervisor_measured", visibility: "project_local", payload: {}, raw_ref: null, has_content: false,
  ...extra,
});

const receipt: CommandReceipt = { command_id: "c1", state: "accepted", duplicate: false, supervisor_running: true, note: "" };

function setup(
  events: DccEvent[] = [event(4, "task.transition", { task_id: "T3", payload: { to_state: "MERGED" } })],
  snap: Snapshot = snapshot,
) {
  const command = vi.fn(async (_pid: string, _kind: string, _args: Record<string, unknown>, _opts?: { confirmed?: boolean }) => receipt);
  const get = vi.fn(async (path: string) => {
    if (path.endsWith("/snapshot")) return snap;
    if (path.includes("/events")) {
      const query = new URLSearchParams(path.split("?")[1] ?? "");
      const after = Number(query.get("after") ?? 0);
      const limit = Number(query.get("limit") ?? 200);
      const page = events
        .filter((entry) => entry.seq > after)
        .sort((a, b) => a.seq - b.seq)
        .slice(0, limit);
      return { events: page };
    }
    if (path.includes("/conversation")) {
      const query = new URLSearchParams(path.split("?")[1] ?? "");
      const after = Number(query.get("after") ?? 0);
      const limit = Number(query.get("limit") ?? 500);
      const missions = events
        .filter((e) => e.kind === "owner.instruction" && e.seq > after)
        .sort((a, b) => a.seq - b.seq)
        .slice(0, limit)
        .map((e) => ({ ...e, content: e.payload.text as string, trust: "untrusted" }));
      return { items: missions, next_after: missions.length ? missions[missions.length - 1].seq : after, messages: [] };
    }
    throw new Error(`unexpected path ${path}`);
  });
  const onNavigate = vi.fn();
  const client: MobileClientLike = { pair: vi.fn(), get: get as unknown as MobileClientLike["get"], command, checkConfirmed: vi.fn() };
  return { client, command, get, onNavigate };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("ProjectHome", () => {
  it("renders the operational status, mission headline, workers, attention and integrations", async () => {
    const mission = event(3, "owner.instruction", {
      actor_role: "owner", payload: { mode: "mission", text: "# Ship the mobile app\n\nDetails follow." },
    });
    const { client } = setup([
      mission,
      event(4, "task.transition", { task_id: "T3", payload: { to_state: "MERGED" } }),
    ]);
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);

    expect(await screen.findByText("Ship the mobile app")).toBeTruthy();
    expect(screen.getAllByText(/Developing · 1 worker/).length).toBeGreaterThan(0);
    expect(screen.getByText("Worker T1")).toBeTruthy();
    expect(screen.getByText("deepseek/flash")).toBeTruthy();
    expect(screen.getByText(/T2 failed/)).toBeTruthy();
    expect(screen.getByText("T3")).toBeTruthy();
  });

  it("shows the current mission's title and state", async () => {
    const mission = event(3, "owner.instruction", {
      actor_role: "owner", payload: { mode: "mission", text: "# R2 mobile mission\n\nDetails follow." },
    });
    const { client } = setup([mission, event(4, "task.transition", { task_id: "T3", payload: { to_state: "MERGED" } })]);
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);

    expect(await screen.findByText("R2 mobile mission")).toBeTruthy();
    expect(screen.getByText("Current mission")).toBeTruthy();
    expect(screen.getAllByText(/Developing · 1 worker/).length).toBeGreaterThan(0);
  });

  it("says No active mission only when the rule finds none", async () => {
    const { client } = setup([event(4, "task.transition", { task_id: "T3", payload: { to_state: "MERGED" } })]);
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);

    expect(await screen.findByText("No active mission")).toBeTruthy();
  });

  it("does not treat a message-mode instruction alone as a mission", async () => {
    const message = event(3, "owner.instruction", {
      actor_role: "owner", payload: { mode: "message", text: "# Just a chat message" },
    });
    const { client } = setup([message]);
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);

    expect(await screen.findByText("No active mission")).toBeTruthy();
    expect(screen.queryByText("Just a chat message")).toBeNull();
  });

  it("finds a current mission older than the previous 200-event window", async () => {
    const mission = event(3, "owner.instruction", {
      actor_role: "owner", payload: { mode: "mission", text: "# Older mission still current" },
    });
    const filler = Array.from({ length: 300 }, (_, index) => event(index + 4, "usage.observed"));
    const busy: Snapshot = { ...snapshot, head_seq: 303 };
    const { client } = setup([mission, ...filler], busy);
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);

    // The old code fetched only head_seq - 200 = 103.., which excludes sequence 3.
    expect(await screen.findByText("Older mission still current")).toBeTruthy();
  });

  it("shows a running worker's branch on its own muted monospace line", async () => {
    const { client } = setup();
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    const id = screen.getByText("Worker T1");
    const branch = screen.getByText("branch-T1");

    // The branch is its own element, not text appended inside the id element.
    expect(branch).not.toBe(id);
    expect(id.contains(branch)).toBe(false);
    expect(branch.contains(id)).toBe(false);
    expect(id.parentElement).toBe(branch.parentElement);
    expect(id.textContent).toBe("Worker T1");

    // The rendered text keeps the id and the branch as separate words even though the branch is block-level.
    expect(id.parentElement?.textContent).toBe("Worker T1 branch-T1");

    // Block-level secondary line, muted and monospace (Signal 2 tokens, existing mono font token).
    expect(branch.tagName).toBe("SPAN");
    expect(branch.className).toContain("mt-row-sub");
    expect(branch.className).toContain("mt-muted");
    expect(branch.className).toContain("mt-mono");
  });

  it("says branch unknown when a running worker has no branch", async () => {
    const noBranch: Snapshot = { ...snapshot, tasks: [{ ...task("T9", "RUNNING"), branch: null }] };
    const { client } = setup([], noBranch);
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    const id = screen.getByText("Worker T9");
    const branch = screen.getByText("branch unknown");
    expect(id.contains(branch)).toBe(false);
    expect(branch.contains(id)).toBe(false);
    expect(branch.className).toContain("mt-row-sub");
    expect(branch.className).toContain("mt-muted");
    expect(branch.className).toContain("mt-mono");

    // A missing branch still reads as two words, not "Worker T9branch unknown".
    expect(id.parentElement?.textContent).toBe("Worker T9 branch unknown");
  });

  it("renders the Goals card as one link with a title, description and chevron", async () => {
    const { client } = setup();
    const { container } = render(<ProjectHome client={client} projectId="p / 1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    const href = `/app/p/${encodeURIComponent("p / 1")}/goals`;
    expect(container.querySelectorAll("a")).toHaveLength(4);

    const link = screen.getByRole("link", { name: /Goals/ });
    expect(link.getAttribute("href")).toBe(href);
    expect(link.className).toContain("mt-card");
    expect(link.className).toContain("mt-goal-card");
    expect(link.className).toContain("mt-touch");
    expect(within(link).getByText("Goals")).toBeTruthy();
    expect(within(link).getByText("Inspect, pause, resume and review goals")).toBeTruthy();

    // The title and the description are separate words for assistive technology, not "GoalsInspect…".
    expect(link.textContent).toBe("Goals Inspect, pause, resume and review goals");
    expect(screen.getByRole("link", { name: "Goals Inspect, pause, resume and review goals" })).toBe(link);

    const chevron = link.querySelector("svg");
    expect(chevron).not.toBeNull();
    expect(chevron?.getAttribute("aria-hidden")).toBe("true");

    // The old raw link line is gone.
    expect(screen.queryByText("inspect · pause · resume · review")).toBeNull();
  });

  it("renders the Usage card as one link to the usage screen", async () => {
    const { client } = setup();
    const { container } = render(<ProjectHome client={client} projectId="p / 1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    const href = `/app/p/${encodeURIComponent("p / 1")}/usage`;
    expect(container.querySelectorAll("a")).toHaveLength(4);

    const link = screen.getByRole("link", { name: "Usage Today's tokens and reported cost" });
    expect(link.getAttribute("href")).toBe(href);
    expect(link.className).toContain("mt-card");
    expect(link.className).toContain("mt-goal-card");
    expect(link.className).toContain("mt-touch");
    expect(within(link).getByText("Usage")).toBeTruthy();
    expect(within(link).getByText("Today's tokens and reported cost")).toBeTruthy();
    expect(link.textContent).toBe("Usage Today's tokens and reported cost");
    expect(link.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
  });

  it("sends exactly one emergency_stop after a one-second hold", async () => {
    const { client, command } = setup();
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    vi.useFakeTimers();
    const button = screen.getByRole("button", { name: "Emergency stop" });
    fireEvent.pointerDown(button);
    await act(async () => { vi.advanceTimersByTime(1000); });

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith("p1", "emergency_stop", {});

    // Releasing after the hold and waiting does not send a second command.
    fireEvent.pointerUp(button);
    await act(async () => { vi.advanceTimersByTime(4000); });
    expect(command).toHaveBeenCalledTimes(1);
  });

  it("sends nothing when released early", async () => {
    const { client, command } = setup();
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    vi.useFakeTimers();
    const button = screen.getByRole("button", { name: "Emergency stop" });
    fireEvent.pointerDown(button);
    await act(async () => { vi.advanceTimersByTime(600); });
    fireEvent.pointerUp(button);
    await act(async () => { vi.advanceTimersByTime(2000); });

    expect(command).not.toHaveBeenCalled();
  });

  it("sends nothing for a short tap", async () => {
    const { client, command } = setup();
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    vi.useFakeTimers();
    const button = screen.getByRole("button", { name: "Emergency stop" });
    fireEvent.pointerDown(button);
    fireEvent.pointerUp(button);
    await act(async () => { vi.advanceTimersByTime(2000); });

    expect(command).not.toHaveBeenCalled();
  });

  it("keeps emergency stop reachable and the primary buttons are touch targets", async () => {
    const { client } = setup();
    const { container } = render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    const button = await screen.findByRole("button", { name: "Emergency stop" });
    expect(button.className).toContain("mt-touch");
    expect(container.querySelector(".mt-touch")).toBeTruthy();
  });

  it("links to the mobile owner settings screens", async () => {
    const { client } = setup();
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" />);
    await screen.findByText("Recent integrations");

    const operations = screen.getByRole("link", { name: /Operations/ });
    expect(operations.getAttribute("href")).toBe("/app/p/p1/operations");
    const policies = screen.getByRole("link", { name: /Provider usage/ });
    expect(policies.getAttribute("href")).toBe("/app/p/p1/policies");
  });

  it("shows the revoked re-pair state on a non-pending 401", async () => {
    const { client } = setup();
    (client.get as unknown as ReturnType<typeof vi.fn>).mockRejectedValue(
      new MobileError("unauthorized", "revoked", { status: 401, pending: false }),
    );
    const onPairAgain = vi.fn();
    render(<ProjectHome client={client} projectId="p1" projectName="Project One" onPairAgain={onPairAgain} />);

    expect(await screen.findByText("This device is no longer paired")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Pair again" }));
    expect(onPairAgain).toHaveBeenCalledTimes(1);
  });
});
