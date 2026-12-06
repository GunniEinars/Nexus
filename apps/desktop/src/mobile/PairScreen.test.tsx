import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MobileError } from "./client";
import type { MobileClientLike } from "./shared";
import { PairScreen } from "./PairScreen";

function setup(overrides: Partial<MobileClientLike> = {}) {
  const pair = vi.fn().mockResolvedValue({
    deviceId: "dev-1", confirmationCode: "123456", projects: ["p1"], status: "pending",
  });
  const checkConfirmed = vi.fn().mockResolvedValue(false);
  const client: MobileClientLike = { pair, checkConfirmed, get: vi.fn(), command: vi.fn(), ...overrides };
  return { client, pair, checkConfirmed };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("PairScreen", () => {
  it("shows the confirmation code and calls onPaired exactly once when the workstation confirms", async () => {
    vi.useFakeTimers();
    const { client, checkConfirmed } = setup();
    checkConfirmed.mockResolvedValue(true);
    const onPaired = vi.fn();
    render(<PairScreen client={client} persistent onPaired={onPaired} />);

    fireEvent.change(screen.getByLabelText("Pairing secret"), { target: { value: "one-time-secret" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Pair" })); });

    expect(screen.getByText("123456")).toBeTruthy();
    expect(screen.getByText(/Confirm this code on your workstation/i)).toBeTruthy();
    expect(onPaired).not.toHaveBeenCalled();

    await act(async () => { vi.advanceTimersByTime(3000); await Promise.resolve(); });
    expect(onPaired).toHaveBeenCalledTimes(1);

    // The poll keeps running but never calls onPaired a second time.
    await act(async () => { vi.advanceTimersByTime(9000); await Promise.resolve(); });
    expect(onPaired).toHaveBeenCalledTimes(1);
  });

  it("shows the confirmation code and the pairing guidance after a successful redeem", async () => {
    const { client } = setup();
    render(<PairScreen client={client} persistent onPaired={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("Pairing secret"), { target: { value: "one-time-secret" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Pair" })); });

    expect(screen.getByText("123456")).toBeTruthy();
    const command = screen.getByText("dcc remote pending");
    expect(command.tagName).toBe("CODE");
    expect(command.closest("p")?.textContent).toBe(
      "Ask the workstation owner to confirm this code in NEXUS (Connections → Mobile devices) or with dcc remote pending. "
        + "The code belongs to this phone only.",
    );
  });

  it("does not show the pairing guidance before pairing", () => {
    const { client } = setup();
    render(<PairScreen client={client} persistent onPaired={vi.fn()} />);
    expect(screen.queryByText("dcc remote pending")).toBeNull();
    expect(screen.queryByText(/The code belongs to this phone only/)).toBeNull();
  });

  it("does not call onPaired before the workstation confirms and stops polling on unmount", async () => {
    vi.useFakeTimers();
    const { client, checkConfirmed } = setup();
    checkConfirmed.mockResolvedValue(false);
    const onPaired = vi.fn();
    const { unmount } = render(<PairScreen client={client} persistent onPaired={onPaired} />);

    fireEvent.change(screen.getByLabelText("Pairing secret"), { target: { value: "secret" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Pair" })); });
    await act(async () => { vi.advanceTimersByTime(3000); await Promise.resolve(); });

    expect(checkConfirmed).toHaveBeenCalledTimes(1);
    expect(onPaired).not.toHaveBeenCalled();

    unmount();
    await act(async () => { vi.advanceTimersByTime(9000); await Promise.resolve(); });
    expect(checkConfirmed).toHaveBeenCalledTimes(1); // the interval was cleared
  });

  it("prefills the secret from the link fragment without rendering it", () => {
    const { client } = setup();
    render(<PairScreen client={client} persistent initialSecret="from-the-fragment" onPaired={vi.fn()} />);
    const input = screen.getByLabelText("Pairing secret") as HTMLInputElement;
    expect(input.value).toBe("from-the-fragment");
    expect(input.type).toBe("password");
    expect(screen.queryByText("from-the-fragment")).toBeNull();
  });

  it("says pairing was refused", async () => {
    const { client } = setup({
      pair: vi.fn().mockRejectedValue(new MobileError("forbidden", "pairing refused")),
    });
    render(<PairScreen client={client} persistent onPaired={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Pairing secret"), { target: { value: "bad" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Pair" })); });
    expect(screen.getByRole("alert").textContent).toMatch(/pairing refused/i);
  });

  it("says remote access is disabled on the workstation", async () => {
    const { client } = setup({
      pair: vi.fn().mockRejectedValue(new MobileError("disabled", "remote access is disabled")),
    });
    render(<PairScreen client={client} persistent onPaired={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Pairing secret"), { target: { value: "secret" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Pair" })); });
    expect(screen.getByRole("alert").textContent).toMatch(/disabled on the workstation/i);
  });

  it("warns when the browser cannot keep the pairing", () => {
    const { client } = setup();
    render(<PairScreen client={client} persistent={false} onPaired={vi.fn()} />);
    expect(screen.getByText("This browser cannot keep the pairing; you will pair again next time")).toBeTruthy();
  });

  it("uses a touch target for the primary action", () => {
    const { client } = setup();
    render(<PairScreen client={client} persistent onPaired={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Pairing secret"), { target: { value: "secret" } });
    const button = screen.getByRole("button", { name: "Pair" });
    expect(button.className).toContain("mt-touch");
  });
});
