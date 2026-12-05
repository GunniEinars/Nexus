import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ConversationItem } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { ConversationScreen, MAX_OWNER_TEXT } from "./ConversationScreen";

const receipt: CommandReceipt = { command_id: "c1", state: "accepted", duplicate: false, supervisor_running: true, note: "" };

const item = (seq: number, actorRole: string, content: string | null): ConversationItem => ({
  seq, event_id: `e${seq}`, kind: "message.final", observed_at_utc: "2026-12-05T00:00:00Z", recorded_at_utc: "t",
  project_id: "p1", mission_id: null, task_id: null, attempt: null, run_id: null, source: "principal",
  actor_role: actorRole, actor_id: null, provider: null, model: null, session_id: null,
  provenance: actorRole === "owner" ? "owner_stated" : "provider_reported", visibility: "project_local",
  payload: {}, content, trust: content === null ? null : "untrusted",
});

function setup(items: ConversationItem[] = []) {
  const command = vi.fn(async (_pid: string, _kind: string, _args: Record<string, unknown>, _opts?: { confirmed?: boolean }) => receipt);
  const get = vi.fn(async () => ({
    items, next_after: items.length ? items[items.length - 1].seq : 0, messages: [],
  }));
  const client: MobileClientLike = { get: get as unknown as MobileClientLike["get"], command, pair: vi.fn(), checkConfirmed: vi.fn() };
  return { client, command, get };
}

afterEach(cleanup);

async function typeAndSend(text: string) {
  fireEvent.change(screen.getByLabelText("Message to the principal"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  return screen.findByRole("dialog");
}

describe("ConversationScreen", () => {
  it("renders owner and principal turns as text, without scripts, images or live links", async () => {
    const { client } = setup([
      item(1, "owner", "Please check the build"),
      item(2, "principal", '# Title\n\n<script>alert(1)</script><img src=x onerror=alert(1)>\n\n[click](https://evil.example)'),
    ]);
    const { container } = render(<ConversationScreen client={client} projectId="p1" />);

    expect(await screen.findByText("Please check the build")).toBeTruthy();
    expect(within(container).getByText("Title")).toBeTruthy();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
  });

  it("sends owner_message with confirmed:true only after the confirmation step", async () => {
    const { client, command } = setup([item(1, "owner", "Hello")]);
    render(<ConversationScreen client={client} projectId="p1" />);
    await screen.findByText("Hello");

    const dialog = await typeAndSend("Status please");
    expect(command).not.toHaveBeenCalled();

    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: "Send" }));
    });

    expect(command).toHaveBeenCalledTimes(1);
    expect(command).toHaveBeenCalledWith(
      "p1", "owner_message", { text: "Status please", mode: "message" }, { confirmed: true },
    );
    expect(screen.getByText(/Accepted — not yet answered/)).toBeTruthy();
  });

  it("sends nothing when the confirmation is cancelled", async () => {
    const { client, command } = setup();
    render(<ConversationScreen client={client} projectId="p1" />);

    const dialog = await typeAndSend("Do not send");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(command).not.toHaveBeenCalled();
  });

  it("sends a mission when the Mission mode is chosen", async () => {
    const { client, command } = setup();
    render(<ConversationScreen client={client} projectId="p1" />);

    fireEvent.click(screen.getByRole("button", { name: "Mission" }));
    const dialog = await typeAndSend("Build it");
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: "Send" }));
    });

    expect(command).toHaveBeenCalledWith(
      "p1", "owner_message", { text: "Build it", mode: "mission" }, { confirmed: true },
    );
  });

  it("disables sending above the 20000-character limit and shows the counter", async () => {
    const { client, command } = setup();
    render(<ConversationScreen client={client} projectId="p1" />);

    fireEvent.change(screen.getByLabelText("Message to the principal"), {
      target: { value: "x".repeat(MAX_OWNER_TEXT + 1) },
    });

    expect(screen.getByText(`${MAX_OWNER_TEXT + 1} / ${MAX_OWNER_TEXT}`)).toBeTruthy();
    const send = screen.getByRole("button", { name: "Send" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    fireEvent.click(send);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(command).not.toHaveBeenCalled();
  });

  it("shows 'Use the workstation for this' for a restricted 403", async () => {
    const { client } = setup();
    (client.command as unknown as ReturnType<typeof vi.fn>).mockRejectedValue(
      new MobileError("forbidden", "this command needs the workstation", { status: 403 }),
    );
    render(<ConversationScreen client={client} projectId="p1" />);

    const dialog = await typeAndSend("hello");
    await act(async () => {
      fireEvent.click(within(dialog).getByRole("button", { name: "Send" }));
    });
    expect(screen.getByText("Use the workstation for this")).toBeTruthy();
  });

  it("uses a touch target for the primary send action", () => {
    const { client } = setup();
    render(<ConversationScreen client={client} projectId="p1" />);
    const send = screen.getByRole("button", { name: "Send" });
    expect(send.className).toContain("mt-touch");
  });
});
