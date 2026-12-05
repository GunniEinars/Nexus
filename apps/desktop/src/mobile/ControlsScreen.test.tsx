import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ExecutionInfo, ExecutionRole } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { ControlsScreen } from "./ControlsScreen";

const receipt: CommandReceipt = { command_id: "c1", state: "accepted", duplicate: false, supervisor_running: true, note: "" };

const role = (over: Partial<ExecutionRole["reasoning_effort"]> = {}, extra: Partial<ExecutionRole> = {}): ExecutionRole => ({
  harness: "claude-code", harness_version_tested: "2.1.336", model_configured: "opus",
  reasoning_effort: {
    options: ["low", "medium", "high"], model_default: "medium documented", warnings: { high: "may cost more" },
    current: null, scope: "project", change_in_session: "next_activation", confirmation: "none", ...over,
  },
  last_applied: null, ...extra,
});

const info = (principal: ExecutionRole, worker: ExecutionRole = role({ options: [] }, { harness: null })): ExecutionInfo =>
  ({ project_id: "p1", roles: { principal, worker }, note: "" });

function setup(execution: ExecutionInfo = info(role())) {
  const command = vi.fn(async (_pid: string, _kind: string, _args: Record<string, unknown>, _opts?: { confirmed?: boolean }) => receipt);
  const get = vi.fn(async () => execution);
  const client: MobileClientLike = { get: get as unknown as MobileClientLike["get"], command, pair: vi.fn(), checkConfirmed: vi.fn() };
  return { client, command, get };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("ControlsScreen", () => {
  it("sends emergency-tier controls without confirmed", async () => {
    const { client, command } = setup();
    render(<ControlsScreen client={client} projectId="p1" />);

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Pause/ })); });
    expect(command).toHaveBeenCalledWith("p1", "pause", {});
    expect((command.mock.calls[0] as unknown[]).length).toBe(3);

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Drain/ })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Stop$/ })); });
    expect(command).toHaveBeenCalledWith("p1", "drain", {});
    expect(command).toHaveBeenCalledWith("p1", "stop", {});
  });

  it("sends the emergency stop exactly once after a one-second hold, without confirmed", async () => {
    const { client, command } = setup();
    render(<ControlsScreen client={client} projectId="p1" />);
    await screen.findAllByText(/Current override:/);

    vi.useFakeTimers();
    const button = screen.getByRole("button", { name: "Emergency stop" });
    fireEvent.pointerDown(button);
    await act(async () => { vi.advanceTimersByTime(1000); });

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith("p1", "emergency_stop", {});
    fireEvent.pointerUp(button);
    await act(async () => { vi.advanceTimersByTime(3000); });
    expect(command).toHaveBeenCalledTimes(1);
  });

  it("sends resume with confirmed:true only after the confirmation sheet, and nothing when cancelled", async () => {
    const { client, command } = setup();
    render(<ControlsScreen client={client} projectId="p1" />);

    fireEvent.click(screen.getByRole("button", { name: /Resume/ }));
    expect(command).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Resume work?" });
    await act(async () => { fireEvent.click(within(dialog).getByRole("button", { name: "Resume" })); });
    expect(command).toHaveBeenCalledWith("p1", "resume", {}, { confirmed: true });

    command.mockClear();
    fireEvent.click(screen.getByRole("button", { name: /Resume/ }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(command).not.toHaveBeenCalled();
  });

  it("shows declared effort tokens, model default and origin, and sends set_execution with confirmed:true", async () => {
    const { client, command } = setup(info(role({ current: { value: "medium", level: "project", origin: "p1" } })));
    const { container } = render(<ControlsScreen client={client} projectId="p1" />);

    await screen.findAllByText(/Current override:/);
    expect(container.textContent).toContain("origin p1");
    expect(container.textContent).toContain("medium documented");

    fireEvent.click(screen.getByRole("button", { name: /^high/ }));
    expect(command).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Set Principal reasoning effort?" });
    await act(async () => { fireEvent.click(within(dialog).getByRole("button", { name: "Set effort" })); });

    expect(command).toHaveBeenCalledWith(
      "p1", "set_execution",
      { role: "principal", control: "reasoning_effort", value: "high" },
      { confirmed: true },
    );
  });

  it("omits the value for Model default", async () => {
    const { client, command } = setup();
    render(<ControlsScreen client={client} projectId="p1" />);
    await screen.findAllByText(/Current override:/);

    fireEvent.click(screen.getByRole("button", { name: "Model default" }));
    const dialog = screen.getByRole("dialog", { name: "Set Principal reasoning effort?" });
    await act(async () => { fireEvent.click(within(dialog).getByRole("button", { name: "Set effort" })); });

    expect(command).toHaveBeenCalledWith(
      "p1", "set_execution",
      { role: "principal", control: "reasoning_effort" },
      { confirmed: true },
    );
  });

  it("shows 'Use the workstation for this' for a restricted 403", async () => {
    const { client } = setup();
    (client.command as unknown as ReturnType<typeof vi.fn>).mockRejectedValue(
      new MobileError("forbidden", "this command needs the workstation", { status: 403 }),
    );
    render(<ControlsScreen client={client} projectId="p1" />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Pause/ })); });
    expect(screen.getByText("Use the workstation for this")).toBeTruthy();
  });

  it("does not invent effort options when the harness declares none", async () => {
    const { client } = setup(info(role({ options: [] })));
    render(<ControlsScreen client={client} projectId="p1" />);
    expect((await screen.findAllByText("This harness/model declares no reasoning-effort control.")).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Model default" })).toBeNull();
  });

  it("uses touch targets for the owner controls", () => {
    const { client } = setup();
    render(<ControlsScreen client={client} projectId="p1" />);
    expect(screen.getByRole("button", { name: /Pause/ }).className).toContain("mt-touch");
    expect(screen.getByRole("button", { name: "Emergency stop" }).className).toContain("mt-touch");
  });
});
