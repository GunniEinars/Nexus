import { createRef } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import { AttachImages, MAX_ATTACHMENT_BYTES, type AttachImagesHandle } from "./AttachImages";

function imageFile(name: string, type: string, size?: number, content = "IMAGEDATA"): File {
  const file = new File([content], name, { type });
  if (size !== undefined) Object.defineProperty(file, "size", { value: size });
  return file;
}

function setup() {
  const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
  const onChange = vi.fn();
  const ref = createRef<AttachImagesHandle>();
  const utils = render(<AttachImages ref={ref} bridge={bridge} projectId="p1" onChange={onChange} />);
  const input = screen.getByLabelText("Choose image files") as HTMLInputElement;
  return { ...utils, bridge, onChange, ref, input };
}

function pick(input: HTMLInputElement, ...files: File[]) {
  fireEvent.change(input, { target: { files } });
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("AttachImages", () => {
  it("adds a PNG through the file input: upload recorded, preview shown and id exposed", async () => {
    const { bridge, onChange, input } = setup();
    pick(input, imageFile("shot.png", "image/png"));
    expect(await screen.findByRole("img", { name: "Attached image preview" })).toBeTruthy();
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(1));
    const upload = bridge.data.uploads![0];
    expect(upload.projectId).toBe("p1");
    expect(upload.image.mediaType).toBe("image/png");
    expect(upload.image.dataB64.startsWith("data:")).toBe(false);
    expect(upload.image.dataB64.length).toBeGreaterThan(0);
    const expectedId = `${String(0).padStart(32, "0")}.png`;
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith([expectedId]));
    expect(screen.getByRole("button", { name: "Remove" })).toBeTruthy();
  });

  it("accepts a JPEG and a file of exactly 5 MB", async () => {
    const { bridge, input } = setup();
    pick(input, imageFile("big.jpg", "image/jpeg", MAX_ATTACHMENT_BYTES));
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(1));
    expect(bridge.data.uploads![0].image.mediaType).toBe("image/jpeg");
  });

  it("refuses a 6 MB file and a GIF with a one-line message and no upload", async () => {
    const { bridge, input } = setup();
    pick(input, imageFile("huge.png", "image/png", 6 * 1024 * 1024));
    expect((await screen.findByRole("alert")).textContent).toBe("An image is larger than 5 MB and was not added.");
    pick(input, imageFile("anim.gif", "image/gif"));
    expect((await screen.findByRole("alert")).textContent).toBe("Only PNG and JPEG images can be attached.");
    expect(bridge.data.uploads ?? []).toHaveLength(0);
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("refuses a fifth image with a one-line message", async () => {
    const { bridge, input } = setup();
    for (let i = 0; i < 4; i++) pick(input, imageFile(`shot${i}.png`, "image/png"));
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(4));
    expect(screen.getAllByRole("button", { name: "Remove" })).toHaveLength(4);
    pick(input, imageFile("fifth.png", "image/png"));
    expect((await screen.findByRole("alert")).textContent).toBe("You can attach up to 4 images.");
    expect(bridge.data.uploads ?? []).toHaveLength(4);
    expect(screen.getAllByRole("button", { name: "Remove" })).toHaveLength(4);
  });

  it("Remove drops the image and updates the exposed ids", async () => {
    const { bridge, onChange, input } = setup();
    pick(input, imageFile("one.png", "image/png"));
    pick(input, imageFile("two.png", "image/png"));
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(2));
    const expected = [`${String(0).padStart(32, "0")}.png`, `${String(1).padStart(32, "0")}.png`];
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith(expected));
    expect(screen.getAllByRole("img")).toHaveLength(2);
    fireEvent.click(screen.getAllByRole("button", { name: "Remove" })[0]);
    expect(screen.getAllByRole("img")).toHaveLength(1);
    expect(onChange).toHaveBeenLastCalledWith([expected[1]]);
  });

  it("pasting an image file uploads it", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    const onChange = vi.fn();
    const ref = createRef<AttachImagesHandle>();
    render(
      <div>
        <AttachImages ref={ref} bridge={bridge} projectId="p1" onChange={onChange} />
        <textarea aria-label="Paste here" onPaste={(e) => ref.current?.onPaste(e)} />
      </div>,
    );
    const ta = screen.getByLabelText("Paste here");
    fireEvent.paste(ta, { clipboardData: { files: [imageFile("clip.png", "image/png")] } });
    expect(await screen.findByRole("img", { name: "Attached image preview" })).toBeTruthy();
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(1));
    expect(bridge.data.uploads![0].image.mediaType).toBe("image/png");
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith([`${String(0).padStart(32, "0")}.png`]));
  });

  it("shows the upload error in one line and keeps nothing", async () => {
    const { bridge, onChange, input } = setup();
    const spy = vi.spyOn(bridge, "uploadAttachment").mockRejectedValueOnce(new Error("network down"));
    pick(input, imageFile("shot.png", "image/png"));
    expect((await screen.findByRole("alert")).textContent).toBe("Upload failed: network down");
    expect(spy).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove" })).toBeNull();
    expect(onChange).not.toHaveBeenCalledWith(expect.arrayContaining([expect.any(String)]));
  });

  it("can be cleared by the parent", async () => {
    const { bridge, onChange, ref, input } = setup();
    pick(input, imageFile("shot.png", "image/png"));
    await waitFor(() => expect(bridge.data.uploads ?? []).toHaveLength(1));
    expect(screen.getAllByRole("img")).toHaveLength(1);
    await act(async () => { ref.current?.clear(); });
    expect(screen.queryByRole("img")).toBeNull();
    expect(onChange).toHaveBeenLastCalledWith([]);
  });
});
