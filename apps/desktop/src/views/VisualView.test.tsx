import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { FakeBridge } from "../api/bridge";
import type { CommandKind, ProjectSummary, Snapshot, TaskView, VisualCapture, VisualFeedbackRecord, VisualImage } from "../api/types";
import {
  BAD_MAGIC,
  DECODE_FAILED,
  MAX_IMPORT_BYTES,
  TOO_LARGE,
  WRONG_TYPE,
} from "../visual/importImage";
import { VisualView } from "./VisualView";

const PROJECT = "p1";
const IMG = "data:image/png;base64,AAAA";
const HOSTILE = "<img src=x onerror=alert(1)>";

const T1: TaskView = {
  id: "T1", state: "RUNNING", attempts: 1, branch: "t1", base: "main", worktree: null, depends_on: [], priority: 50,
  model: null, session_id: null, started: null, write_scope: null,
};
const T2: TaskView = {
  id: "T2", state: "READY", attempts: 0, branch: "t2", base: "main", worktree: null, depends_on: [], priority: 50,
  model: null, session_id: null, started: null, write_scope: null,
};

const snapshot: Snapshot = {
  api_version: 1, project_id: PROJECT, generated_at_utc: "2026-12-05T10:00:00Z",
  supervisor: { running: true, pid: 1, last_tick: null, paused: false, stop_requested: false, runtime: "rt" },
  tasks: [T1, T2], tasks_source: "sqlite", runs: [], head_seq: null, drift: [], lease: null, auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: 2, auto_architect: false, source: "test" },
};

const project: ProjectSummary = {
  id: PROJECT, name: "Project One", repo: null, base_branch: "main", supervisor: snapshot.supervisor,
  event_store: true, head_seq: null,
};

function makeCapture(id: string, overrides: Partial<VisualCapture> = {}): VisualCapture {
  return {
    capture_id: id, created_utc: "2026-12-05T10:00:00Z", source: "native_capture", package: "T1", task: "T1",
    source_revision: "abcdef1234567", window_title: `Window ${id}`, label: null, width: 400, height: 300,
    sha256: "sha", bytes: 1000, feedback: [], review: null, ...overrides,
  };
}

function makeFeedback(n: number, overrides: Partial<VisualFeedbackRecord> = {}): VisualFeedbackRecord {
  return {
    n, annotated: `fb${n}.png`, sha256: "sha", message_id: `message-${n}`, annotations: [], note: null,
    task: null, compare_to: null, command_id: "cmd", created_utc: "2026-12-05T09:00:00Z", ...overrides,
  };
}

function makeImage(captureId: string, file?: string, width = 400, height = 300): VisualImage {
  return { capture_id: captureId, file: file ?? `${captureId}.png`, width, height, data_url: IMG };
}

function imageMap(...ids: string[]): Record<string, VisualImage> {
  const images: Record<string, VisualImage> = {};
  for (const id of ids) images[`${PROJECT}:${id}.png`] = makeImage(id);
  return images;
}

function makeBridge(captures: VisualCapture[], images: Record<string, VisualImage> = {}): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, visual: { [PROJECT]: captures }, images });
}

function makeSubmit() {
  return vi.fn(async (_kind: CommandKind, _args?: Record<string, unknown>) => undefined);
}

type TestSubmit = (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;

const PNG_BYTES = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0]);
const JPEG_BYTES = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 0, 0, 0, 0, 0, 0, 0]);
const NOT_AN_IMAGE = new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0, 0, 0, 0, 0, 0]);

function imageFile(name: string, type: string, bytes: Uint8Array = PNG_BYTES): File {
  return new File([bytes.buffer as ArrayBuffer], name, { type });
}

function oversizedImageFile(name: string): File {
  const file = imageFile(name, "image/png");
  Object.defineProperty(file, "size", { configurable: true, value: MAX_IMPORT_BYTES + 1 });
  return file;
}

type UrlWithObjectUrls = typeof URL & {
  createObjectURL?: (blob: Blob) => string;
  revokeObjectURL?: (url: string) => void;
};

const ORIGINAL_CREATE_OBJECT_URL = (URL as UrlWithObjectUrls).createObjectURL;
const ORIGINAL_REVOKE_OBJECT_URL = (URL as UrlWithObjectUrls).revokeObjectURL;

function stubObjectUrls() {
  let n = 0;
  const create = vi.fn((_blob: Blob) => `blob:imported-${++n}`);
  const revoke = vi.fn((_url: string) => undefined);
  (URL as UrlWithObjectUrls).createObjectURL = create;
  (URL as UrlWithObjectUrls).revokeObjectURL = revoke;
  return { create, revoke };
}

function restoreObjectUrls() {
  const target = URL as UrlWithObjectUrls;
  target.createObjectURL = ORIGINAL_CREATE_OBJECT_URL;
  target.revokeObjectURL = ORIGINAL_REVOKE_OBJECT_URL;
}

function stubDecode(width = 640, height = 480) {
  const close = vi.fn();
  const decode = vi.fn(async () => ({ width, height, close }));
  vi.stubGlobal("createImageBitmap", decode);
  return { decode, close };
}

function stubDecodeFailure() {
  const decode = vi.fn(async () => { throw new Error("cannot decode"); });
  vi.stubGlobal("createImageBitmap", decode);
  return decode;
}

async function chooseScreenshot(file: File) {
  await act(async () => {
    fireEvent.change(screen.getByLabelText("Screenshot file"), { target: { files: [file] } });
    await Promise.resolve();
  });
}

function renderView(bridge: FakeBridge, submit: TestSubmit = makeSubmit()) {
  return { submit, ...render(<VisualView bridge={bridge} projectId={PROJECT} snapshot={snapshot} submit={submit} />) };
}

const RECT = {
  left: 0, top: 0, width: 400, height: 300, right: 400, bottom: 300, x: 0, y: 0,
  toJSON: () => ({}),
} as DOMRect;

function drawBox(overlay: Element) {
  vi.spyOn(overlay, "getBoundingClientRect").mockReturnValue(RECT);
  fireEvent.pointerDown(overlay, { clientX: 100, clientY: 75, pointerId: 1, button: 0 });
  fireEvent.pointerMove(overlay, { clientX: 300, clientY: 225, pointerId: 1 });
  fireEvent.pointerUp(overlay, { clientX: 300, clientY: 225, pointerId: 1 });
}

const DRAWN_BOX = { kind: "box", x: 0.25, y: 0.25, w: 0.5, h: 0.5 };

afterEach(() => {
  cleanup();
  restoreObjectUrls();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("VisualView gallery", () => {
  it("renders captures newest first with package, task, feedback count and review badges", async () => {
    const newest = makeCapture("V-20261205T120000-aaaa", {
      window_title: "Newest window", package: "pkg-new", task: "T2", source_revision: "abcdef1234567",
      feedback: [makeFeedback(1), makeFeedback(2)], review: { decision: "accept", note: null, at: "t", command_id: "c" },
    });
    const middle = makeCapture("V-20261205T110000-bbbb", {
      window_title: "Middle window", package: null, task: null, source_revision: null,
      review: { decision: "reject", note: "wrong", at: "t", command_id: "c" },
    });
    const oldest = makeCapture("V-20261205T100000-cccc", { window_title: "Oldest window", package: "pkg-old", task: "T1" });
    renderView(makeBridge([newest, middle, oldest], imageMap(newest.capture_id, middle.capture_id, oldest.capture_id)));

    await screen.findByText("Newest window");
    const cards = screen.getAllByTestId("vv-capture-card");
    expect(cards).toHaveLength(3);
    expect(cards[0].textContent).toContain("Newest window");
    expect(cards[1].textContent).toContain("Middle window");
    expect(cards[2].textContent).toContain("Oldest window");

    expect(within(cards[0]).getByText("package pkg-new")).toBeTruthy();
    expect(within(cards[0]).getByText("task T2")).toBeTruthy();
    expect(within(cards[0]).getByText("2 feedback")).toBeTruthy();
    expect(within(cards[0]).getByText("accepted")).toBeTruthy();
    expect(within(cards[1]).getByText("package unknown")).toBeTruthy();
    expect(within(cards[1]).getByText("task no task")).toBeTruthy();
    expect(within(cards[1]).getByText("rejected")).toBeTruthy();
    expect(within(cards[2]).getByText("not reviewed")).toBeTruthy();
  });

  it("shows revision unknown for null and the 7-character source revision otherwise", async () => {
    const known = makeCapture("V-20261205T120000-aaaa", { window_title: "Known", source_revision: "abcdef1234567" });
    const unknown = makeCapture("V-20261205T110000-bbbb", { window_title: "Unknown", source_revision: null });
    renderView(makeBridge([known, unknown], imageMap(known.capture_id, unknown.capture_id)));

    await screen.findByText("Known");
    const cards = screen.getAllByTestId("vv-capture-card");
    expect(within(cards[0]).getByText("abcdef1")).toBeTruthy();
    expect(within(cards[1]).getByText("revision unknown")).toBeTruthy();
  });

  it("renders a hostile window title as text and never creates HTML from it", async () => {
    const capture = makeCapture("V-20261205T120000-aaaa", { window_title: HOSTILE, label: null });
    const { container } = renderView(makeBridge([capture], imageMap(capture.capture_id)));

    await screen.findByText(HOSTILE);
    expect(container.querySelector('img[src="x"]')).toBeNull();
    expect(container.querySelector("script")).toBeNull();
  });
});

describe("VisualView capture request", () => {
  it("submits visual_capture with the selected task and label", async () => {
    const bridge = makeBridge([]);
    const submit = makeSubmit();
    renderView(bridge, submit);
    await screen.findByText("No captures yet");

    fireEvent.change(screen.getByLabelText("Task (optional)"), { target: { value: "T2" } });
    fireEvent.change(screen.getByLabelText("Label (optional)"), { target: { value: "  build 42  " } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Capture running build" })); });

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("visual_capture", { task: "T2", label: "build 42" });
    expect(screen.getByText(/Capture requested — accepted by NEXUS/)).toBeTruthy();
  });

  it("omits empty task and label keys", async () => {
    const bridge = makeBridge([]);
    const submit = makeSubmit();
    renderView(bridge, submit);
    await screen.findByText("No captures yet");

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Capture running build" })); });
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("visual_capture", {});
  });
});

describe("VisualView feedback drafting", () => {
  async function openDetail(captures: VisualCapture[], images: Record<string, VisualImage>, submit: TestSubmit = makeSubmit()) {
    const rendered = renderView(makeBridge(captures, images), submit);
    await screen.findByText(captures[0].window_title ?? captures[0].capture_id);
    fireEvent.click(screen.getAllByTestId("vv-capture-card")[0]);
    const overlay = await screen.findByTestId("ac-overlay");
    return { ...rendered, overlay };
  }

  it("sends one normalized visual_feedback with task and compare_to, then clears the draft", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current", task: "T1" });
    const older = makeCapture("V-20261205T110000-bbbb", { window_title: "Older", task: "T1" });
    const submit = makeSubmit();
    const { overlay } = await openDetail([current, older], imageMap(current.capture_id, older.capture_id), submit);

    drawBox(overlay);
    fireEvent.change(screen.getByLabelText("Link to task"), { target: { value: "T2" } });
    fireEvent.change(screen.getByLabelText("Compare with…"), { target: { value: older.capture_id } });

    const send = screen.getByRole("button", { name: "Send to the principal (1 annotations)" });
    expect((send as HTMLButtonElement).disabled).toBe(false);
    await act(async () => {
      fireEvent.click(send);
      fireEvent.click(send);
      await Promise.resolve();
    });

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit.mock.calls[0][0]).toBe("visual_feedback");
    expect(submit.mock.calls[0][1]).toEqual({
      capture: current.capture_id,
      annotations: [DRAWN_BOX],
      task: "T2",
      compare_to: older.capture_id,
    });
    expect(screen.getByText(/Sent — accepted by NEXUS/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Send to the principal (0 annotations)" })).toBeTruthy();
    expect(screen.queryByTestId("ac-marker-1")).toBeNull();
  });

  it("disables Send for zero annotations and enables it after drawing one", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current" });
    const { overlay } = await openDetail([current], imageMap(current.capture_id));

    const before = screen.getByRole("button", { name: "Send to the principal (0 annotations)" });
    expect((before as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByText("1..30 annotations")).toBeNull();   // an empty draft is not shown as an error

    drawBox(overlay);
    const after = screen.getByRole("button", { name: "Send to the principal (1 annotations)" });
    expect((after as HTMLButtonElement).disabled).toBe(false);
  });

  it("shows an alert and keeps the draft when submit rejects", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current" });
    const submit = vi.fn(async () => { throw new Error("boom"); });
    const { overlay } = await openDetail([current], imageMap(current.capture_id), submit);

    drawBox(overlay);
    fireEvent.change(screen.getByLabelText("Owner note (optional)"), { target: { value: "keep me" } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send to the principal (1 annotations)" }));
      await Promise.resolve();
    });

    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("boom"));
    expect(screen.getByTestId("ac-marker-1")).toBeTruthy();
    expect((screen.getByLabelText("Owner note (optional)") as HTMLTextAreaElement).value).toBe("keep me");
  });

  it("omits task and compare_to when neither is chosen", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current", task: null });
    const submit = makeSubmit();
    const { overlay } = await openDetail([current], imageMap(current.capture_id), submit);

    drawBox(overlay);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send to the principal (1 annotations)" }));
      await Promise.resolve();
    });

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit.mock.calls[0][0]).toBe("visual_feedback");
    expect(submit.mock.calls[0][1]).toEqual({ capture: current.capture_id, annotations: [DRAWN_BOX] });
  });

  it("only offers snapshot tasks: an unknown capture task cannot be linked", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current", task: "T9" });
    const submit = makeSubmit();
    const { overlay } = await openDetail([current], imageMap(current.capture_id), submit);

    const picker = screen.getByLabelText("Link to task") as HTMLSelectElement;
    expect(picker.value).toBe("");
    expect(within(picker).queryByRole("option", { name: "T9" })).toBeNull();
    expect(screen.getByText(/not in this snapshot/)).toBeTruthy();

    drawBox(overlay);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send to the principal (1 annotations)" }));
      await Promise.resolve();
    });
    expect(submit.mock.calls[0][1]).toEqual({ capture: current.capture_id, annotations: [DRAWN_BOX] });
  });

  it("renders slider and side-by-side comparison modes with keyboard control", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current" });
    const older = makeCapture("V-20261205T110000-bbbb", { window_title: "Older" });
    await openDetail([current, older], imageMap(current.capture_id, older.capture_id));

    fireEvent.change(screen.getByLabelText("Compare with…"), { target: { value: older.capture_id } });
    const slider = await screen.findByLabelText("Before/after split") as HTMLInputElement;
    expect(slider.getAttribute("aria-valuenow")).toBe("50");

    await act(async () => { fireEvent.keyDown(slider, { key: "ArrowRight" }); });
    const moved = screen.getByLabelText("Before/after split") as HTMLInputElement;
    expect(moved.value).toBe("51");
    expect(moved.getAttribute("aria-valuenow")).toBe("51");

    await act(async () => { fireEvent.keyDown(moved, { key: "Home" }); });
    expect((screen.getByLabelText("Before/after split") as HTMLInputElement).value).toBe("0");

    fireEvent.click(screen.getByRole("button", { name: "Side by side" }));
    const side = screen.getByTestId("vv-side-by-side");
    expect(within(side).getByAltText(`Before capture ${older.capture_id}`)).toBeTruthy();
    expect(within(side).getByAltText(`After capture ${current.capture_id}`)).toBeTruthy();
    expect(screen.queryByLabelText("Before/after split")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Slider" }));
    expect(screen.getByLabelText("Before/after split")).toBeTruthy();
  });
});

describe("VisualView external screenshot import", () => {
  it("accepts a PNG, annotates it, and sends text as owner_message (never visual_feedback)", async () => {
    const urls = stubObjectUrls();
    const { decode } = stubDecode(640, 480);
    const submit = makeSubmit();
    renderView(makeBridge([]), submit);
    await screen.findByText("No captures yet");

    await chooseScreenshot(imageFile("shot.png", "image/png"));
    await screen.findByText(/Imported: shot\.png/);
    expect(decode).toHaveBeenCalledTimes(1);
    expect(screen.getByAltText("Imported screenshot (annotation base)").getAttribute("src")).toBe("blob:imported-1");

    drawBox(screen.getByTestId("ac-overlay"));
    fireEvent.change(screen.getByLabelText("Imported screenshot owner note"), { target: { value: "check this" } });
    const send = screen.getByRole("button", { name: "Send annotations to the principal (1 annotations)" });
    expect((send as HTMLButtonElement).disabled).toBe(false);
    await act(async () => {
      fireEvent.click(send);
      fireEvent.click(send);
      await Promise.resolve();
    });

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit.mock.calls[0][0]).toBe("owner_message");
    const args = submit.mock.calls[0][1] as { text: string; mode: string };
    expect(args.mode).toBe("message");
    expect(args.text).toContain("check this");
    expect(args.text).toContain("1. box");
    expect(submit.mock.calls.map(([kind]) => kind)).not.toContain("visual_feedback");
    expect(screen.getByText(/Sent as an owner message/)).toBeTruthy();
    expect(urls.create).toHaveBeenCalledTimes(1);
  });

  it("accepts a JPEG (D26 legitimate path)", async () => {
    stubObjectUrls();
    const { decode } = stubDecode(320, 240);
    renderView(makeBridge([]));
    await screen.findByText("No captures yet");

    await chooseScreenshot(imageFile("shot.jpg", "image/jpeg", JPEG_BYTES));
    await screen.findByText(/Imported: shot\.jpg · 320 × 240 px · JPEG/);
    expect(decode).toHaveBeenCalledTimes(1);
  });

  it("refuses a wrong MIME type without decoding", async () => {
    stubObjectUrls();
    const { decode } = stubDecode();
    renderView(makeBridge([]));
    await screen.findByText("No captures yet");

    await chooseScreenshot(imageFile("notes.txt", "text/plain", NOT_AN_IMAGE));
    await screen.findByText(WRONG_TYPE);
    expect(decode).not.toHaveBeenCalled();
    expect(screen.queryByText(/Imported:/)).toBeNull();
  });

  it("refuses bytes that are not PNG or JPEG", async () => {
    stubObjectUrls();
    const { decode } = stubDecode();
    renderView(makeBridge([]));
    await screen.findByText("No captures yet");

    await chooseScreenshot(imageFile("fake.png", "image/png", NOT_AN_IMAGE));
    await screen.findByText(BAD_MAGIC);
    expect(decode).not.toHaveBeenCalled();
  });

  it("refuses an image larger than 10 MB before decoding", async () => {
    stubObjectUrls();
    const { decode } = stubDecode();
    renderView(makeBridge([]));
    await screen.findByText("No captures yet");

    await chooseScreenshot(oversizedImageFile("huge.png"));
    await screen.findByText(TOO_LARGE);
    expect(decode).not.toHaveBeenCalled();
    expect(screen.queryByText(/Imported:/)).toBeNull();
  });

  it("rejects a file that cannot be decoded and revokes its object URL", async () => {
    const urls = stubObjectUrls();
    stubDecodeFailure();
    renderView(makeBridge([]));
    await screen.findByText("No captures yet");

    await chooseScreenshot(imageFile("broken.png", "image/png"));
    await screen.findByText(DECODE_FAILED);
    expect(urls.revoke).toHaveBeenCalledWith("blob:imported-1");
    expect(screen.queryByText(/Imported:/)).toBeNull();
  });

  it("revokes object URLs on replace and unmount", async () => {
    const urls = stubObjectUrls();
    stubDecode();
    const { unmount } = renderView(makeBridge([]));
    await screen.findByText("No captures yet");

    await chooseScreenshot(imageFile("first.png", "image/png"));
    await screen.findByText(/Imported: first\.png/);
    await chooseScreenshot(imageFile("second.png", "image/png"));
    await screen.findByText(/Imported: second\.png/);
    expect(urls.revoke).toHaveBeenCalledWith("blob:imported-1");

    unmount();
    expect(urls.revoke).toHaveBeenCalledWith("blob:imported-2");
  });

  it("compares an imported screenshot with a server capture in both modes", async () => {
    stubObjectUrls();
    stubDecode(640, 480);
    const older = makeCapture("V-20261205T110000-bbbb", { window_title: "Older" });
    renderView(makeBridge([older], imageMap(older.capture_id)));
    await screen.findByText("Older");

    await chooseScreenshot(imageFile("shot.png", "image/png"));
    await screen.findByText(/Imported: shot\.png/);
    fireEvent.change(screen.getByLabelText("Compare imported screenshot with capture"),
                     { target: { value: older.capture_id } });

    const slider = await screen.findByLabelText("Before/after split") as HTMLInputElement;
    expect(slider.getAttribute("aria-valuenow")).toBe("50");
    fireEvent.click(screen.getByRole("button", { name: "Side by side" }));
    const side = screen.getByTestId("vv-side-by-side");
    expect(within(side).getByAltText(`Capture ${older.capture_id}`)).toBeTruthy();
    expect(within(side).getByAltText("Imported screenshot")).toBeTruthy();
  });
});

describe("VisualView review, feedback history and states", () => {
  it("submits accept and a reject note as visual_review", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", { window_title: "Current" });
    const submit = makeSubmit();
    renderView(makeBridge([current], imageMap(current.capture_id)), submit);
    await screen.findByText("Current");
    fireEvent.click(screen.getAllByTestId("vv-capture-card")[0]);

    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: "Accept" }));
      await Promise.resolve();
    });
    expect(submit.mock.calls[0][0]).toBe("visual_review");
    expect(submit.mock.calls[0][1]).toEqual({ capture: current.capture_id, decision: "accept" });

    fireEvent.change(screen.getByLabelText("Review note (optional)"), { target: { value: "still broken" } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Reject" }));
      await Promise.resolve();
    });
    expect(submit).toHaveBeenCalledTimes(2);
    expect(submit.mock.calls[1][1]).toEqual({ capture: current.capture_id, decision: "reject", note: "still broken" });
    expect(screen.getByText("Review sent — accepted by NEXUS")).toBeTruthy();
  });

  it("renders the annotated feedback image and its message id", async () => {
    const current = makeCapture("V-20261205T120000-aaaa", {
      window_title: "Current",
      feedback: [makeFeedback(1, { annotated: "V-20261205T120000-aaaa.fb1.png", message_id: "message-abc", note: "hello" })],
    });
    const images = imageMap(current.capture_id);
    images[`${PROJECT}:V-20261205T120000-aaaa.fb1.png`] = makeImage(current.capture_id, "V-20261205T120000-aaaa.fb1.png");
    renderView(makeBridge([current], images));
    await screen.findByText("Current");
    fireEvent.click(screen.getAllByTestId("vv-capture-card")[0]);

    const annotated = await screen.findByAltText("Annotated feedback 1 for V-20261205T120000-aaaa");
    expect((annotated as HTMLImageElement).src).toBe(IMG);
    expect(screen.getByText(/message message-abc/)).toBeTruthy();
    expect(screen.getByText("hello")).toBeTruthy();
  });

  it("explains the native lane in the empty state and asks for a project", async () => {
    renderView(makeBridge([]));
    await screen.findByText("No captures yet");
    expect(screen.getAllByText(/native lane/).length).toBeGreaterThan(0);

    cleanup();
    render(<VisualView bridge={makeBridge([])} projectId={null} snapshot={null} submit={makeSubmit()} />);
    expect(screen.getByText("Select a project")).toBeTruthy();
  });
});

describe("VisualView polling", () => {
  it("re-fetches every 5 s while mounted and stops after unmount", async () => {
    vi.useFakeTimers();
    const bridge = makeBridge([]);
    const spy = vi.spyOn(bridge, "visualCaptures");
    const { unmount } = render(
      <VisualView bridge={bridge} projectId={PROJECT} snapshot={snapshot} submit={makeSubmit()} />,
    );

    await act(async () => { await Promise.resolve(); });
    expect(spy).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(5000);
      await Promise.resolve();
    });
    expect(spy).toHaveBeenCalledTimes(2);

    unmount();
    await act(async () => {
      vi.advanceTimersByTime(5000);
      await Promise.resolve();
    });
    expect(spy).toHaveBeenCalledTimes(2);
  });
});

describe("VisualView App integration", () => {
  it("shows Visual feedback in the Engineer group and opens the workspace", async () => {
    const bridge = new FakeBridge({ projects: [project], snapshots: { [PROJECT]: snapshot }, events: { [PROJECT]: [] } });
    render(<App bridge={bridge} />);
    await screen.findByText("Needs attention");

    const nav = screen.getByRole("navigation", { name: "Sections" });
    const button = within(nav).getByRole("button", { name: "Visual feedback" });
    const group = button.closest(".sb-group");
    expect(group?.querySelector(".sb-group-label")?.textContent).toBe("Engineer");

    fireEvent.click(button);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Visual feedback");
    expect(await screen.findByText("No captures yet")).toBeTruthy();
  });
});
