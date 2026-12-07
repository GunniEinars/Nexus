// R15B: the mobile Team screen shows the configured models and capacity from the project snapshot, offers only the
// worker models the snapshot lists as authorized, and submits set_model / set_capacity as confirmed owner commands.
// A server-side refusal (an unauthorized provider) is shown verbatim; a gateway 403 becomes "Use the workstation".
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CommandRecord, Snapshot } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { matchRoute } from "./main";
import { TeamScreen } from "./TeamScreen";

const PROJECT = "p1";
const receipt: CommandReceipt = { command_id: "c1", state: "accepted", duplicate: false, supervisor_running: true, note: "" };

const supervisor = { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "r" };

function snapshot(over: {
  principal?: string | null;
  worker?: string | null;
  maxWorkers?: number | null;
  localMaxWorkers?: number | null;
  authorized?: string[] | null;
} = {}): Snapshot {
  return {
    api_version: 1,
    project_id: PROJECT,
    generated_at_utc: "t",
    supervisor,
    tasks_source: "tasks.json (authoritative)",
    tasks: [],
    runs: [],
    head_seq: 0,
    drift: null,
    lease: null,
    auth_hold: null,
    configured: {
      worker_model: over.worker === undefined ? "deepseek/flash" : over.worker,
      architect_model: over.principal === undefined ? "opus" : over.principal,
      max_workers: over.maxWorkers === undefined ? 3 : over.maxWorkers,
      auto_architect: false,
      local_max_workers: over.localMaxWorkers === undefined ? 1 : over.localMaxWorkers,
      source: "configuration, not an observation",
      // The optional snapshot list this task's contract reads. Not part of the older Snapshot type.
      authorized_worker_models: over.authorized === undefined
        ? ["deepseek/flash", "lmstudio/qwen", "ollama/llama3"]
        : over.authorized,
    },
  } as unknown as Snapshot;
}

function record(over: Partial<CommandRecord> = {}): CommandRecord {
  return {
    command_id: "c1",
    kind: "set_model",
    args: { role: "worker", model: "lmstudio/qwen" },
    issued_by: "device:dev1",
    issued_at_utc: "t",
    state: "accepted",
    result: null,
    updated_at_utc: "t",
    ...over,
  } as CommandRecord;
}

function setup(
  snap: Snapshot = snapshot(),
  options: { commands?: CommandRecord[]; commandImpl?: ReturnType<typeof vi.fn> } = {},
) {
  const command = options.commandImpl ?? vi.fn(async () => receipt);
  const get = vi.fn(async (path: string) => {
    if (path.endsWith("/snapshot")) return snap;
    if (path.endsWith("/commands")) return { commands: options.commands ?? [] };
    throw new Error(`unexpected path ${path}`);
  });
  const client: MobileClientLike = {
    get: get as unknown as MobileClientLike["get"],
    command: command as unknown as MobileClientLike["command"],
    pair: vi.fn(),
    checkConfirmed: vi.fn(),
  };
  return { client, command, get };
}

async function chooseModel(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  const dialog = screen.getByRole("dialog", { name: "Set the worker model?" });
  await act(async () => {
    fireEvent.click(within(dialog).getByRole("button", { name: "Set model" }));
  });
}

afterEach(cleanup);

describe("TeamScreen", () => {
  it("is registered at /app/p/:id/team", () => {
    expect(matchRoute("/app/p/p1/team")).toEqual({ name: "team", projectId: "p1" });
    expect(matchRoute("/app/p/BAD/team")).toEqual({ name: "projects" });
  });

  it("renders the configured principal and worker models and the capacity from the snapshot", async () => {
    const { client } = setup();
    const { container } = render(<TeamScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByText("Configured, not observed")).toBeTruthy();
    expect(container.textContent).toContain("Principal");
    expect(container.textContent).toContain("opus");
    expect(container.textContent).toContain("Worker");
    expect(container.textContent).toContain("deepseek/flash");
    expect(container.textContent).toContain("Max workers");
    expect(container.textContent).toContain("3");
    expect(container.textContent).toContain("Local workers");
    expect(container.textContent).toContain("1");
    expect(screen.getByText(/configuration, not an observation/)).toBeTruthy();
  });

  it("offers only the worker models the snapshot lists as authorized", async () => {
    const { client } = setup();
    render(<TeamScreen client={client} projectId={PROJECT} />);

    await screen.findByRole("group", { name: "Worker model options" });
    expect(screen.getByRole("button", { name: /^deepseek\/flash/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: "lmstudio/qwen" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "ollama/llama3" })).toBeTruthy();
    // Not listed by the snapshot, so not offered in any form.
    expect(screen.queryByRole("button", { name: /openrouter/ })).toBeNull();
    // The only model control is the authorized-option group; there is no free-text worker model input.
    expect(screen.queryByRole("textbox")).toBeNull();
    // The current model is marked and cannot be re-submitted.
    expect((screen.getByRole("button", { name: /^deepseek\/flash/ }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("does not invent choices when the snapshot lists no other authorized model", async () => {
    const { client } = setup(snapshot({ authorized: null }));
    render(<TeamScreen client={client} projectId={PROJECT} />);

    expect(await screen.findByText(/no other authorized worker model/i)).toBeTruthy();
    const buttons = within(screen.getByRole("group", { name: "Worker model options" })).getAllByRole("button");
    expect(buttons.length).toBe(1);
    expect(buttons[0].textContent).toContain("deepseek/flash");
  });

  it("sends exactly one set_model command with the worker role after confirmation", async () => {
    const { client, command } = setup();
    render(<TeamScreen client={client} projectId={PROJECT} />);
    await screen.findByRole("group", { name: "Worker model options" });

    fireEvent.click(screen.getByRole("button", { name: "lmstudio/qwen" }));
    expect(command).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Set the worker model?" });
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: "Set model" }));
    });

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith(
      PROJECT, "set_model", { role: "worker", model: "lmstudio/qwen" }, { confirmed: true },
    );
    expect(await screen.findByText(/Accepted — not yet applied/)).toBeTruthy();
  });

  it("sends exactly one set_capacity command with max_workers after confirmation", async () => {
    const { client, command } = setup();
    render(<TeamScreen client={client} projectId={PROJECT} />);
    await screen.findByLabelText("Maximum workers (1–16)");

    fireEvent.change(screen.getByLabelText("Maximum workers (1–16)"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Change capacity" }));
    expect(command).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Change the worker capacity?" });
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: "Change capacity" }));
    });

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith(PROJECT, "set_capacity", { max_workers: 5 }, { confirmed: true });
  });

  it("never submits an out-of-range capacity", async () => {
    const { client, command } = setup();
    render(<TeamScreen client={client} projectId={PROJECT} />);
    const input = await screen.findByLabelText("Maximum workers (1–16)");

    for (const value of ["0", "17", "2.5", ""]) {
      fireEvent.change(input, { target: { value } });
      expect((screen.getByRole("button", { name: "Change capacity" }) as HTMLButtonElement).disabled).toBe(true);
      fireEvent.click(screen.getByRole("button", { name: "Change capacity" }));
    }
    expect(command).not.toHaveBeenCalled();
  });

  it("shows the command's server refusal verbatim (unauthorized provider)", async () => {
    const reason = "provider 'openrouter' is not an authorized worker route (allowed: deepseek); adding one needs "
      + "the owner's billing authorization (D14)";
    const { client } = setup(snapshot(), {
      commands: [record({ state: "rejected", result: { error: reason } })],
    });
    render(<TeamScreen client={client} projectId={PROJECT} />);
    await screen.findByRole("group", { name: "Worker model options" });

    await chooseModel("lmstudio/qwen");

    expect(await screen.findByText(reason)).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("not an authorized worker route");
  });

  it("shows 'Use the workstation for this' when the gateway refuses the command kind", async () => {
    const forbidden = new MobileError("forbidden", "this command needs the workstation", { status: 403 });
    const command = vi.fn(async () => { throw forbidden; });
    const { client } = setup(snapshot(), { commandImpl: command });
    render(<TeamScreen client={client} projectId={PROJECT} />);
    await screen.findByRole("group", { name: "Worker model options" });

    await chooseModel("lmstudio/qwen");

    expect(await screen.findByText("Use the workstation for this")).toBeTruthy();
    expect(command).toHaveBeenCalledTimes(1);
  });
});
