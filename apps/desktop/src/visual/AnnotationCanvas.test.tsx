import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { VisualAnnotation } from "../api/types";
import { AnnotationCanvas } from "./AnnotationCanvas";
import type { AnnotationCanvasProps } from "./AnnotationCanvas";
import { MAX_ANNOTATIONS } from "./annotations";

afterEach(cleanup);

const HOSTILE = "<img src=x onerror=alert(1)>";
const note = (x: number, y: number, text?: string): VisualAnnotation =>
  ({ kind: "note", x, y, ...(text === undefined ? {} : { text }) });

const RECT = {
  left: 0, top: 0, width: 400, height: 300, right: 400, bottom: 300, x: 0, y: 0,
  toJSON: () => ({}),
} as DOMRect;

function setup(overrides: Partial<AnnotationCanvasProps> = {}) {
  const onChange = vi.fn();
  const props: AnnotationCanvasProps = {
    src: "data:image/png;base64,AAAA",
    width: 400,
    height: 300,
    annotations: [],
    onChange,
    tool: "box",
    ...overrides,
  };
  const view = render(<AnnotationCanvas {...props} />);
  const overlay = screen.getByTestId("ac-overlay");
  vi.spyOn(overlay, "getBoundingClientRect").mockReturnValue(RECT);
  return { onChange, overlay, view };
}

function drag(
  target: Element,
  from: [number, number],
  to: [number, number],
  { move = true } = {},
) {
  fireEvent.pointerDown(target, { clientX: from[0], clientY: from[1], pointerId: 1, button: 0 });
  if (move) fireEvent.pointerMove(target, { clientX: to[0], clientY: to[1], pointerId: 1 });
  fireEvent.pointerUp(target, { clientX: to[0], clientY: to[1], pointerId: 1 });
}

describe("AnnotationCanvas drawing", () => {
  it("draws a box from pointerdown -> move -> up as normalized fractions", () => {
    const { overlay, onChange } = setup();
    drag(overlay, [100, 75], [300, 225]);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toEqual([{ kind: "box", x: 0.25, y: 0.25, w: 0.5, h: 0.5 }]);
  });

  it("normalizes a box dragged up-left to the same rectangle", () => {
    const { overlay, onChange } = setup();
    drag(overlay, [300, 225], [100, 75]);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toEqual([{ kind: "box", x: 0.25, y: 0.25, w: 0.5, h: 0.5 }]);
  });

  it("adds nothing for a click without a drag with the box tool", () => {
    const { overlay, onChange } = setup();
    drag(overlay, [200, 150], [200, 150]);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("places a note at the clicked fractions with the note tool", () => {
    const { overlay, onChange } = setup({ tool: "note" });
    drag(overlay, [200, 150], [200, 150], { move: false });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toEqual([{ kind: "note", x: 0.5, y: 0.5 }]);
  });

  it("produces an arrow with start and end fractions", () => {
    const { overlay, onChange } = setup({ tool: "arrow" });
    drag(overlay, [100, 75], [300, 225]);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toEqual([{ kind: "arrow", x: 0.25, y: 0.25, x2: 0.75, y2: 0.75 }]);
  });

  it("stops adding once the 30-annotation limit is reached and says so politely", () => {
    const annotations = Array.from({ length: MAX_ANNOTATIONS }, (_, i) =>
      note(((i % 10) + 1) / 12, (Math.floor(i / 10) + 1) / 4),
    );
    const { overlay, onChange } = setup({ tool: "note", annotations });
    drag(overlay, [200, 150], [200, 150], { move: false });
    expect(onChange).not.toHaveBeenCalled();
    expect(screen.getByRole("status").textContent).toContain(`Maximum of ${MAX_ANNOTATIONS}`);
  });
});

describe("AnnotationCanvas selection and editing", () => {
  it("edits the selected annotation's text through onChange", () => {
    const onChange = vi.fn();
    render(
      <AnnotationCanvas
        src="data:image/png;base64,AAAA"
        width={400}
        height={300}
        annotations={[note(0.5, 0.5)]}
        onChange={onChange}
        tool="select"
      />,
    );
    fireEvent.click(screen.getByRole("listitem"));
    const field = screen.getByLabelText("Text for annotation 1");
    fireEvent.change(field, { target: { value: "hello" } });
    expect(onChange).toHaveBeenCalledWith([{ kind: "note", x: 0.5, y: 0.5, text: "hello" }]);
  });

  it("deletes the selected annotation with the Delete button", () => {
    const onChange = vi.fn();
    render(
      <AnnotationCanvas
        src="data:image/png;base64,AAAA"
        width={400}
        height={300}
        annotations={[note(0.5, 0.5)]}
        onChange={onChange}
        tool="select"
      />,
    );
    fireEvent.click(screen.getByRole("listitem"));
    fireEvent.click(screen.getByRole("button", { name: "Delete annotation 1" }));
    expect(onChange).toHaveBeenCalledWith([]);
  });

  it("deletes the annotation when Delete is pressed on its focused list item", () => {
    const onChange = vi.fn();
    render(
      <AnnotationCanvas
        src="data:image/png;base64,AAAA"
        width={400}
        height={300}
        annotations={[note(0.5, 0.5)]}
        onChange={onChange}
        tool="select"
      />,
    );
    fireEvent.keyDown(screen.getByRole("listitem"), { key: "Delete" });
    expect(onChange).toHaveBeenCalledWith([]);
  });

  it("clears the selection on Escape", () => {
    render(
      <AnnotationCanvas
        src="data:image/png;base64,AAAA"
        width={400}
        height={300}
        annotations={[note(0.5, 0.5)]}
        onChange={vi.fn()}
        tool="select"
      />,
    );
    fireEvent.click(screen.getByRole("listitem"));
    expect(screen.getByLabelText("Text for annotation 1")).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByLabelText("Text for annotation 1")).toBeNull();
  });
});

describe("AnnotationCanvas readOnly", () => {
  it("blocks drawing, editing and deleting but still renders the markers", () => {
    const { overlay, onChange } = setup({ annotations: [note(0.5, 0.5)], readOnly: true, tool: "box" });
    drag(overlay, [100, 75], [300, 225]);
    expect(onChange).not.toHaveBeenCalled();

    expect(screen.getByTestId("ac-marker-1").textContent).toBe("1");
    fireEvent.click(screen.getByRole("listitem"));
    expect(screen.queryByLabelText("Text for annotation 1")).toBeNull();
    expect(screen.queryByRole("button", { name: "Delete annotation 1" })).toBeNull();

    fireEvent.keyDown(screen.getByRole("listitem"), { key: "Delete" });
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe("AnnotationCanvas untrusted text and accessibility", () => {
  it("renders hostile annotation text as text, never creating an element from it", () => {
    const { view } = setup({ annotations: [note(0.5, 0.5, HOSTILE)], tool: "select" });
    expect(screen.getByText(HOSTILE)).toBeTruthy();
    expect(view.container.querySelector('img[src="x"]')).toBeNull();
    expect(screen.getByAltText("Captured screenshot")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Annotation canvas" })).toBeTruthy();
  });
});
