import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ConversationItem } from "../api/types";
import { MobileError, type CommandReceipt } from "./client";
import type { MobileClientLike } from "./shared";
import { ConversationScreen, LONG_PRESS_MS, MAX_OWNER_TEXT } from "./ConversationScreen";

const receipt: CommandReceipt = { command_id: "c1", state: "accepted", duplicate: false, supervisor_running: true, note: "" };

const item = (seq: number, actorRole: string, content: string | null, at = "2026-12-05T00:00:00Z"): ConversationItem => ({
  seq, event_id: `e${seq}`, kind: "message.final", observed_at_utc: at, recorded_at_utc: "t",
  project_id: "p1", mission_id: null, task_id: null, attempt: null, run_id: null, source: "principal",
  actor_role: actorRole, actor_id: null, provider: null, model: null, session_id: null,
  provenance: actorRole === "owner" ? "owner_stated" : "provider_reported", visibility: "project_local",
  payload: {}, content, trust: content === null ? null : "untrusted",
});

interface Dataset {
  headSeq: number;
  items: ConversationItem[];
}

function setup(source: ConversationItem[] | Dataset = []) {
  const data: Dataset = Array.isArray(source)
    ? { headSeq: source.length ? Math.max(...source.map((i) => i.seq)) : 0, items: source }
    : source;
  const command = vi.fn(async (_pid: string, _kind: string, _args: Record<string, unknown>, _opts?: { confirmed?: boolean }) => receipt);
  const get = vi.fn(async (path: string) => {
    if (path.endsWith("/snapshot")) return { head_seq: data.headSeq } as unknown;
    if (path.includes("/conversation")) {
      const query = new URLSearchParams(path.split("?")[1] ?? "");
      const after = Number(query.get("after") ?? 0);
      const limit = Number(query.get("limit") ?? 500);
      const page = data.items
        .filter((entry) => entry.seq > after)
        .sort((a, b) => a.seq - b.seq)
        .slice(0, limit);
      return { items: page, next_after: page.length ? page[page.length - 1].seq : after, messages: [] };
    }
    throw new Error(`unexpected path ${path}`);
  });
  const client: MobileClientLike = { get: get as unknown as MobileClientLike["get"], command, pair: vi.fn(), checkConfirmed: vi.fn() };
  return { client, command, get, data };
}

/** A busy history: dense conversation events where only a few carry text, so an old bounded forward walk stalls on
 *  the first page range and never reaches the newest message. */
function denseHistory(count: number, textAt: Map<number, string>): ConversationItem[] {
  return Array.from({ length: count }, (_, index) => {
    const seq = index + 1;
    return item(seq, seq % 2 === 0 ? "owner" : "principal", textAt.get(seq) ?? null);
  });
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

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

  it("orders turns oldest to newest, with the newest last", async () => {
    const { client } = setup([
      item(3, "principal", "third"),
      item(1, "owner", "first"),
      item(2, "principal", "second"),
    ]);
    const { container } = render(<ConversationScreen client={client} projectId="p1" />);
    await screen.findByText("first");

    const turns = [...container.querySelectorAll(".mt-turn")].map((node) => node.textContent ?? "");
    expect(turns).toHaveLength(3);
    expect(turns[0]).toContain("first");
    expect(turns[1]).toContain("second");
    expect(turns[2]).toContain("third");
  });

  it("shows the newest message, not the early history, on a long thread (D6 root cause)", async () => {
    const texts = new Map<number, string>([
      [1, "early one"],
      [2, "early two"],
      [3, "early three"],
      [4, "early four"],
      [5, "early five"],
      [25_000, "CURRENT MESSAGE"],
    ]);
    const { client } = setup({ headSeq: 25_000, items: denseHistory(25_000, texts) });
    render(<ConversationScreen client={client} projectId="p1" />);

    expect(await screen.findByText("CURRENT MESSAGE")).toBeTruthy();
    // The old forward walk from sequence 0 stopped inside the first 10,000 items and showed only these.
    expect(screen.queryByText("early one")).toBeNull();

    const turns = [...document.querySelectorAll(".mt-turn")];
    expect(turns[turns.length - 1]?.textContent).toContain("CURRENT MESSAGE");
  });

  it("refreshes to the newer message returned after the first load", async () => {
    const texts = new Map<number, string>([[1, "early one"], [24_900, "latest v1"]]);
    const items = denseHistory(24_900, texts);
    const { client, data } = setup({ headSeq: 24_900, items });
    render(<ConversationScreen client={client} projectId="p1" />);

    expect(await screen.findByText("latest v1")).toBeTruthy();

    data.items.push(item(25_000, "principal", "latest v2"));
    data.headSeq = 25_000;
    fireEvent.click(screen.getByRole("button", { name: "Refresh conversation" }));

    expect(await screen.findByText("latest v2")).toBeTruthy();
    const turns = [...document.querySelectorAll(".mt-turn")];
    expect(turns[turns.length - 1]?.textContent).toContain("latest v2");
  });

  it("renders a relative timestamp with the absolute time in title and on long press", async () => {
    const at = "2026-12-05T09:30:00Z";
    const { client } = setup([item(1, "owner", "Timed message", at)]);
    const { container } = render(<ConversationScreen client={client} projectId="p1" />);
    await screen.findByText("Timed message");

    const time = container.querySelector("time");
    expect(time).not.toBeNull();
    expect(time?.getAttribute("dateTime")).toBe(at);
    expect(time?.getAttribute("title")).toBe(at);
    expect(time?.textContent).not.toBe(at);

    vi.useFakeTimers();
    fireEvent.pointerDown(time!);
    await act(async () => { vi.advanceTimersByTime(LONG_PRESS_MS); });
    expect(time?.textContent).toBe(at);
  });

  it("keeps the composer present while showing the thread", async () => {
    const { client } = setup([item(1, "owner", "Hello")]);
    render(<ConversationScreen client={client} projectId="p1" />);
    await screen.findByText("Hello");

    expect(screen.getByLabelText("Composer")).toBeTruthy();
    expect(screen.getByLabelText("Message to the principal")).toBeTruthy();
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
