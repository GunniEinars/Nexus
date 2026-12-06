import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Goal, GoalCriterion, GoalsInfo } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { GoalsScreen } from "./GoalsScreen";

const receipt: CommandReceipt = { command_id: "c1", state: "accepted" };

const criterion = (over: Partial<GoalCriterion> = {}): GoalCriterion => ({
  criterion_id: "C1",
  goal_id: "G-1",
  kind: "owner_review",
  spec: { question: "Ship it?" },
  state: "pending",
  evidence: null,
  evaluated_utc: null,
  ...over,
});

const goal = (over: Partial<Goal> = {}, criteria: GoalCriterion[] = [criterion()]): Goal => ({
  goal_id: "G-1",
  parent_id: null,
  level: "mission",
  title: "Ship goals",
  outcome: "Goals are operational from the phone.",
  state: "active",
  priority: 50,
  responsible: "principal",
  spec: {},
  limits: {},
  created_by: "owner",
  created_utc: "t",
  updated_utc: "t",
  completed_utc: null,
  blocked_reason: null,
  version: 1,
  criteria,
  depends_on: [],
  ...over,
});

function setup(info: GoalsInfo = { goals: [goal()], schema: "v4" }) {
  const get = vi.fn(async (path: string): Promise<unknown> => {
    if (path === "/r/v1/projects/p1/goals") return info;
    throw new Error(`unexpected path ${path}`);
  });
  const command = vi.fn(
    async (_pid: string, _kind: string, _args: Record<string, unknown>, _opts?: { confirmed?: boolean }) => receipt,
  );
  const onBack = vi.fn();
  const onPairAgain = vi.fn();
  const client: MobileClientLike = {
    pair: vi.fn(),
    get: get as unknown as MobileClientLike["get"],
    command,
    checkConfirmed: vi.fn(),
  };
  return { client, get, command, onBack, onPairAgain };
}

async function confirmDialog(title: string, label: string) {
  const dialog = screen.getByRole("dialog", { name: title });
  await act(async () => {
    fireEvent.click(within(dialog).getByRole("button", { name: label }));
  });
}

afterEach(() => {
  cleanup();
});

describe("GoalsScreen", () => {
  it("renders state, progress, blocked reason and criteria", async () => {
    const { client } = setup({
      schema: "v4",
      goals: [
        goal(
          { title: "Ship it", state: "blocked", blocked_reason: "Waiting for T2" },
          [
            criterion({ criterion_id: "C1", kind: "owner_review", spec: { question: "Ready?" }, state: "pending" }),
            criterion({ criterion_id: "C2", kind: "task_merged", spec: { task: "T2" }, state: "satisfied" }),
          ],
        ),
      ],
    });
    render(<GoalsScreen client={client} projectId="p1" />);

    expect(await screen.findByText("Ship it")).toBeTruthy();
    expect(screen.getByText("blocked")).toBeTruthy();
    expect(screen.getByText("1 of 2 criteria satisfied")).toBeTruthy();
    expect(screen.getByText("Waiting for T2")).toBeTruthy();
    expect(screen.getByText("owner review")).toBeTruthy();
    expect(screen.getByText("Question: Ready?")).toBeTruthy();
    expect(screen.getByText("task merged")).toBeTruthy();
    expect(screen.getByText("Task T2 merged")).toBeTruthy();
  });

  it("sends exactly one goal_pause with confirmed only after the sheet, and nothing when cancelled", async () => {
    const { client, command } = setup();
    render(<GoalsScreen client={client} projectId="p1" />);
    await screen.findByText("Ship goals");

    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(command).not.toHaveBeenCalled();
    await confirmDialog("Pause goal?", "Pause");

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith("p1", "goal_pause", { goal: "G-1" }, { confirmed: true });
    expect(await screen.findByText("Accepted — not yet executed")).toBeTruthy();

    command.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(command).not.toHaveBeenCalled();
  });

  it("sends goal_resume for a paused goal after the sheet", async () => {
    const { client, command } = setup({ schema: "v4", goals: [goal({ state: "paused" })] });
    render(<GoalsScreen client={client} projectId="p1" />);
    await screen.findByText("Ship goals");

    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(command).not.toHaveBeenCalled();
    await confirmDialog("Resume goal?", "Resume");

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith("p1", "goal_resume", { goal: "G-1" }, { confirmed: true });
    expect(await screen.findByText("Accepted — not yet executed")).toBeTruthy();
  });

  it("sends goal_review accept after the sheet", async () => {
    const { client, command } = setup();
    render(<GoalsScreen client={client} projectId="p1" />);
    await screen.findByText("Ship goals");

    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(command).not.toHaveBeenCalled();
    await confirmDialog("Accept criterion?", "Accept");

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith(
      "p1",
      "goal_review",
      { goal: "G-1", criterion: "C1", decision: "accept" },
      { confirmed: true },
    );
    expect(await screen.findByText("Accepted — not yet executed")).toBeTruthy();
  });

  it("sends goal_review reject with the optional note only from the sheet", async () => {
    const { client, command } = setup();
    render(<GoalsScreen client={client} projectId="p1" />);
    await screen.findByText("Ship goals");

    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(command).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Review note"), { target: { value: "Needs evidence" } });
    await confirmDialog("Reject criterion?", "Reject");

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith(
      "p1",
      "goal_review",
      { goal: "G-1", criterion: "C1", decision: "reject", note: "Needs evidence" },
      { confirmed: true },
    );
  });

  it("styles every goal action as an existing mobile button and ignores a disabled action", async () => {
    const { client, command, get } = setup();
    let resolveCommand: ((value: CommandReceipt) => void) | null = null;
    const pending = new Promise<CommandReceipt>((resolve) => { resolveCommand = resolve; });
    command.mockImplementation(() => pending);

    render(<GoalsScreen client={client} projectId="p1" />);
    await screen.findByText("Ship goals");

    // Every action is a real button using the shared mobile button/touch-target classes, never raw text.
    for (const name of ["Refresh", "Pause", "Accept", "Reject"]) {
      const button = screen.getByRole("button", { name });
      expect(button.tagName).toBe("BUTTON");
      expect(button.className).toContain("mt-btn");
      expect(button.className).toContain("mt-touch");
    }

    // Legitimate path: the button opens its confirmation sheet and only the sheet confirm sends the command.
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(command).not.toHaveBeenCalled();
    await confirmDialog("Pause goal?", "Pause");
    expect(command).toHaveBeenCalledTimes(1);

    // While that command is in flight every action is disabled, and a native click on a disabled button is ignored.
    const pause = screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement;
    const refresh = screen.getByRole("button", { name: "Refresh" }) as HTMLButtonElement;
    expect(pause.disabled).toBe(true);
    expect(refresh.disabled).toBe(true);
    pause.click();
    refresh.click();
    expect(command).toHaveBeenCalledTimes(1);
    expect(get).toHaveBeenCalledTimes(1);

    await act(async () => { resolveCommand?.(receipt); });
  });

  it("never offers create, edit, cancel-goal or completion controls", async () => {
    const { client } = setup();
    render(<GoalsScreen client={client} projectId="p1" />);
    await screen.findByText("Ship goals");

    for (const name of [/create/i, /new goal/i, /edit/i, /cancel goal/i, /^complete$/i]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
      expect(screen.queryByRole("link", { name })).toBeNull();
    }
  });

  it("shows the re-pair notice for an active device that is no longer paired", async () => {
    const { client, get, onPairAgain } = setup();
    get.mockRejectedValue(new MobileError("unauthorized", "revoked", { status: 401, pending: false }));
    render(<GoalsScreen client={client} projectId="p1" onPairAgain={onPairAgain} />);

    expect(await screen.findByText("This device is no longer paired")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Pair again" }));
    expect(onPairAgain).toHaveBeenCalledTimes(1);
  });

  it("shows the forbidden notice for a 403", async () => {
    const { client, get } = setup();
    get.mockRejectedValue(new MobileError("forbidden", "not allowed", { status: 403 }));
    render(<GoalsScreen client={client} projectId="p1" />);

    expect(await screen.findByText("Use the workstation for this")).toBeTruthy();
  });

  it("shows the disabled notice when remote access is off", async () => {
    const { client, get } = setup();
    get.mockRejectedValue(new MobileError("disabled", "off", { status: 503 }));
    render(<GoalsScreen client={client} projectId="p1" />);

    expect(await screen.findByText("Remote access is disabled on the workstation")).toBeTruthy();
  });

  it("offers Retry after a network failure and refetches", async () => {
    const { client, get } = setup();
    get.mockRejectedValueOnce(new MobileError("network", "offline"));
    render(<GoalsScreen client={client} projectId="p1" />);

    expect(await screen.findByText("Cannot reach the workstation")).toBeTruthy();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    });

    expect(await screen.findByText("Ship goals")).toBeTruthy();
    expect(get).toHaveBeenCalledTimes(2);
  });

  it("says goals are unavailable for a pre-v4 project and offers no actions", async () => {
    const { client } = setup({ goals: [], schema: "pre-v4" });
    render(<GoalsScreen client={client} projectId="p1" />);

    expect(await screen.findByText("Goals are not available for this project yet")).toBeTruthy();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("renders a malicious title and blocked reason as text, never as markup", async () => {
    const title = '<img src=x onerror="alert(1)">';
    const reason = '<script>alert("x")</script>';
    const { client } = setup({ schema: "v4", goals: [goal({ title, blocked_reason: reason })] });
    const { container } = render(<GoalsScreen client={client} projectId="p1" />);

    expect(await screen.findByText(title)).toBeTruthy();
    expect(screen.getByText(reason)).toBeTruthy();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
  });
});
