import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PreviewsPanel } from "./PreviewsPanel";
import { FakeBridge } from "../api/bridge";
import type { PreviewStatus, PreviewsInfo } from "../api/types";

const PROJECT = "p1";
const TASK = "T1";

function status(over: Partial<PreviewStatus> = {}): PreviewStatus {
  return {
    task_id: TASK, name: "web", state: "ready", port: 41123, url: "http://127.0.0.1:41123/",
    pid: 123, started_at: "2026-12-06T00:00:00Z", ready_at: "2026-12-06T00:00:01Z", ended_at: null,
    detail: "ready", ...over,
  };
}

function bridgeWith(info: PreviewsInfo): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, previews: { [`${PROJECT}:${TASK}`]: info } });
}

async function row(name: string): Promise<HTMLElement> {
  return ((await screen.findByText(name)).closest("li") as HTMLElement);
}

const originalClipboard = navigator.clipboard;
afterEach(() => {
  cleanup();
  Object.defineProperty(navigator, "clipboard", { value: originalClipboard, configurable: true });
  vi.useRealTimers();
});

describe("PreviewsPanel", () => {
  it("shows configured previews, their state and the loopback URL as text", async () => {
    const bridge = bridgeWith({
      configured: ["web", "api"],
      launcher: "bound",
      previews: [
        status(),
        status({ name: "api", state: "stopped", url: null, ready_at: null,
                 ended_at: "2026-12-06T00:00:05Z", detail: "stopped" }),
      ],
    });
    const { container } = render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    expect(await screen.findByText("web")).toBeTruthy();
    expect(screen.getByText("api")).toBeTruthy();
    expect(screen.getAllByText("ready").length).toBeGreaterThan(0);   // the state chip and its detail
    expect(screen.getAllByText("stopped").length).toBeGreaterThan(0);
    expect(screen.getByText("http://127.0.0.1:41123/").tagName).toBe("CODE");
    expect(container.querySelector("a")).toBeNull();                 // never an auto-opened link
  });

  it("starts through the bridge and refreshes after the action", async () => {
    const bridge = bridgeWith({
      configured: ["web"], launcher: "bound",
      previews: [status({ state: "stopped", url: null, ready_at: null })],
    });
    const previewsSpy = vi.spyOn(bridge, "previews");
    render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await within(await row("web")).findByRole("button", { name: "Start preview web" }));
    await waitFor(() => expect(bridge.previewCalls).toEqual([
      { action: "start", projectId: PROJECT, taskId: TASK, name: "web" },
    ]));
    await waitFor(() => expect(previewsSpy).toHaveBeenCalledTimes(2));    // mount + after the action
  });

  it("stops through the bridge", async () => {
    const bridge = bridgeWith({ configured: ["web"], launcher: "bound", previews: [status()] });
    render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await within(await row("web")).findByRole("button", { name: "Stop preview web" }));
    await waitFor(() => expect(bridge.previewCalls).toEqual([
      { action: "stop", projectId: PROJECT, taskId: TASK, name: "web" },
    ]));
  });

  it("explains an unbound launcher plainly and disables start and stop", async () => {
    const bridge = bridgeWith({ configured: ["web"], launcher: "unbound", previews: [] });
    render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    const notice = await screen.findByRole("status");
    expect(notice.textContent).toMatch(/preview launcher is not configured/);
    const r = await row("web");
    expect(within(r).getByRole("button", { name: "Start preview web" }).hasAttribute("disabled")).toBe(true);
    expect(within(r).getByRole("button", { name: "Stop preview web" }).hasAttribute("disabled")).toBe(true);
  });

  it("copies the loopback URL on request instead of linking it", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const bridge = bridgeWith({ configured: ["web"], launcher: "bound", previews: [status()] });
    render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    await screen.findByText("http://127.0.0.1:41123/");
    fireEvent.click(screen.getByRole("button", { name: "Copy URL" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("http://127.0.0.1:41123/"));
    expect(await screen.findByText("Copied")).toBeTruthy();
  });

  it("shows a server configuration error as text", async () => {
    const bridge = bridgeWith({
      configured: [], launcher: "bound", previews: [], error: "preview 'web': argv must be a list of strings",
    });
    render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/configuration is invalid/);
    expect(alert.textContent).toMatch(/argv must be a list of strings/);
  });

  it("shows a control outcome instead of throwing", async () => {
    const bridge = bridgeWith({
      configured: ["web"], launcher: "bound",
      previews: [status({ state: "stopped", url: null, ready_at: null })],
    });
    bridge.previewResults.start = { outcome: "conflict", detail: "HTTP 409: task is not live" };
    render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);

    fireEvent.click(await within(await row("web")).findByRole("button", { name: "Start preview web" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/could not be changed/);
  });

  it("clears the 5 s refresh interval on unmount", async () => {
    vi.useFakeTimers();
    const clearSpy = vi.spyOn(window, "clearInterval");
    const bridge = bridgeWith({ configured: ["web"], launcher: "unbound", previews: [] });
    const { unmount } = render(<PreviewsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);
    await act(async () => { await Promise.resolve(); });
    unmount();
    expect(clearSpy).toHaveBeenCalled();
    vi.useRealTimers();
  });
});
