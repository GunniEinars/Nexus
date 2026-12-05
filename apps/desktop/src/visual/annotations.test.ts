import { describe, expect, it } from "vitest";
import type { VisualAnnotation } from "../api/types";
import {
  MAX_ANNOTATIONS, MAX_NOTE, MAX_TEXT, MIN_SIZE, clamp01, describe as describeAnnotation, fromClient, minSize, normalizeBox,
  toPixels, validateAnnotations,
} from "./annotations";

const box = (x: number, y: number, w: number, h: number, text?: string): VisualAnnotation =>
  ({ kind: "box", x, y, w, h, ...(text === undefined ? {} : { text }) });
const arrow = (x: number, y: number, x2: number, y2: number, text?: string): VisualAnnotation =>
  ({ kind: "arrow", x, y, x2, y2, ...(text === undefined ? {} : { text }) });
const note = (x: number, y: number, text?: string): VisualAnnotation =>
  ({ kind: "note", x, y, ...(text === undefined ? {} : { text }) });

describe("normalizeBox", () => {
  it("gives the same box for a drag in all four directions", () => {
    const expected = { x: 0.25, y: 0.25, w: 0.5, h: 0.5 };
    // down-right, down-left, up-right, up-left
    expect(normalizeBox({ x: 0.25, y: 0.25 }, { x: 0.75, y: 0.75 })).toEqual(expected);
    expect(normalizeBox({ x: 0.75, y: 0.25 }, { x: 0.25, y: 0.75 })).toEqual(expected);
    expect(normalizeBox({ x: 0.25, y: 0.75 }, { x: 0.75, y: 0.25 })).toEqual(expected);
    expect(normalizeBox({ x: 0.75, y: 0.75 }, { x: 0.25, y: 0.25 })).toEqual(expected);
  });

  it("clamps points outside the image so the box stays inside", () => {
    const r = normalizeBox({ x: -0.5, y: -0.2 }, { x: 1.5, y: 2 });
    expect(r).toEqual({ x: 0, y: 0, w: 1, h: 1 });
    const r2 = normalizeBox({ x: 0.9, y: 0.9 }, { x: 1.4, y: 1.7 });
    expect(r2.x + r2.w).toBeLessThanOrEqual(1);
    expect(r2.y + r2.h).toBeLessThanOrEqual(1);
    expect(r2.w).toBeGreaterThanOrEqual(0);
    expect(r2.h).toBeGreaterThanOrEqual(0);
  });
});

describe("clamp01 and fromClient", () => {
  it("clamps to [0, 1] and turns NaN into 0", () => {
    expect(clamp01(-1)).toBe(0);
    expect(clamp01(0)).toBe(0);
    expect(clamp01(0.4)).toBe(0.4);
    expect(clamp01(1)).toBe(1);
    expect(clamp01(2)).toBe(1);
    expect(clamp01(Number.NaN)).toBe(0);
  });

  it("converts client positions to clamped fractions over the displayed rect", () => {
    const rect = { left: 100, top: 50, width: 200, height: 100 };
    expect(fromClient(150, 75, rect)).toEqual({ x: 0.25, y: 0.25 });
    expect(fromClient(0, 0, rect)).toEqual({ x: 0, y: 0 });          // outside, clamped low
    expect(fromClient(400, 400, rect)).toEqual({ x: 1, y: 1 });     // outside, clamped high
  });

  it("returns zero for a zero-size rect without producing NaN", () => {
    const p = fromClient(500, 500, { left: 0, top: 0, width: 0, height: 0 });
    expect(p).toEqual({ x: 0, y: 0 });
    expect(Number.isNaN(p.x)).toBe(false);
    expect(Number.isNaN(p.y)).toBe(false);
  });
});

describe("minSize", () => {
  it("rejects a click without a drag for box and arrow, and always keeps a note", () => {
    const p = { x: 0.5, y: 0.5 };
    const b = normalizeBox(p, p);
    expect(b.w).toBe(0);
    expect(b.h).toBe(0);
    expect(minSize(box(b.x, b.y, b.w, b.h))).toBe(false);
    expect(minSize(arrow(0.5, 0.5, 0.5, 0.5))).toBe(false);
    expect(minSize(note(0.5, 0.5))).toBe(true);
  });

  it("keeps geometry exactly at the minimum and drops anything smaller", () => {
    expect(minSize(box(0.1, 0.1, MIN_SIZE, MIN_SIZE))).toBe(true);
    expect(minSize(box(0.1, 0.1, MIN_SIZE / 2, MIN_SIZE))).toBe(false);
    expect(minSize(arrow(0.1, 0.1, 0.1 + MIN_SIZE, 0.1))).toBe(true);
    expect(minSize(arrow(0.1, 0.1, 0.1 + MIN_SIZE / 2, 0.1))).toBe(false);
  });
});

describe("toPixels", () => {
  it("matches the backend formula for boxes, arrows and notes", () => {
    // px(v, size) = max(0, min(size - 1, round(v * size)))
    expect(toPixels(box(0.125, 0.125, 0.25, 0.25), 800, 600)).toEqual({ kind: "box", x: 100, y: 75, x2: 300, y2: 225 });
    expect(toPixels(arrow(0.25, 0.25, 0.75, 0.75), 800, 600)).toEqual({ kind: "arrow", x: 200, y: 150, x2: 600, y2: 450 });
    expect(toPixels(note(0.5, 0.5), 800, 600)).toEqual({ kind: "note", x: 400, y: 300 });
  });

  it("clamps 1.0 to size - 1 instead of size", () => {
    expect(toPixels(note(1, 1), 800, 600)).toEqual({ kind: "note", x: 799, y: 599 });
    expect(toPixels(arrow(1, 1, 1, 1), 10, 10)).toEqual({ kind: "arrow", x: 9, y: 9, x2: 9, y2: 9 });
  });

  it("uses banker's rounding (round halves to even), unlike Math.round", () => {
    // 0.5 * 5 = 2.5 -> 2, not 3
    expect(toPixels(note(0.5, 0.5), 5, 5)).toEqual({ kind: "note", x: 2, y: 2 });
    // 0.5 * 1 = 0.5 -> 0
    expect(toPixels(note(0.5, 0.5), 1, 1)).toEqual({ kind: "note", x: 0, y: 0 });
    // 0.5 * 7 = 3.5 -> 4
    expect(toPixels(note(0.5, 0.5), 7, 7)).toEqual({ kind: "note", x: 4, y: 4 });
    // control: Math.round would give 3 for 2.5; the backend (and this module) gives 2
    expect(Math.round(2.5)).toBe(3);
  });
});

describe("describe", () => {
  it("reproduces the feedback_text example line for a box", () => {
    expect(describeAnnotation(box(0.125, 0.125, 0.25, 0.25, "text"), 1, 800, 600))
      .toBe("1. box (100,75)\u2013(300,225): text");
  });

  it("renders the arrow and point forms", () => {
    expect(describeAnnotation(arrow(0.25, 0.25, 0.75, 0.75, "look"), 2, 800, 600))
      .toBe("2. arrow from (200,150) to (600,450): look");
    expect(describeAnnotation(note(0.5, 0.5, "here"), 3, 800, 600)).toBe("3. point (400,300): here");
  });

  it("trims text and falls back to (no text)", () => {
    expect(describeAnnotation(note(0.5, 0.5, "  spaced  "), 1, 800, 600)).toBe("1. point (400,300): spaced");
    expect(describeAnnotation(note(0.5, 0.5), 1, 800, 600)).toBe("1. point (400,300): (no text)");
    expect(describeAnnotation(note(0.5, 0.5, "   "), 1, 800, 600)).toBe("1. point (400,300): (no text)");
  });
});

describe("validateAnnotations", () => {
  it("accepts a fully valid list and returns no errors", () => {
    expect(validateAnnotations([
      box(0.1, 0.1, 0.2, 0.2, "one"),
      arrow(0.1, 0.1, 0.9, 0.9),
      note(0.5, 0.5, "three"),
    ])).toEqual([]);
  });

  it("requires an array of 1..MAX_ANNOTATIONS items", () => {
    const message = [`1..${MAX_ANNOTATIONS} annotations`];
    expect(validateAnnotations(null)).toEqual(message);
    expect(validateAnnotations("nope")).toEqual(message);
    expect(validateAnnotations([])).toEqual(message);
    expect(validateAnnotations(Array.from({ length: MAX_ANNOTATIONS + 1 }, () => note(0.5, 0.5)))).toEqual(message);
  });

  it("reports an invalid kind", () => {
    expect(validateAnnotations([{ kind: "circle", x: 0.1, y: 0.1 }]))
      .toEqual(["annotation 1: kind must be box, arrow or note"]);
    expect(validateAnnotations([42])).toEqual(["annotation 1: kind must be box, arrow or note"]);
  });

  it("reports unexpected keys, sorted", () => {
    expect(validateAnnotations([{ kind: "note", x: 0.1, y: 0.1, wrong: true }]))
      .toEqual(["annotation 1: unexpected ['wrong']"]);
    expect(validateAnnotations([{ kind: "note", x: 0.1, y: 0.1, zebra: 1, alpha: 2 }]))
      .toEqual(["annotation 1: unexpected ['alpha', 'zebra']"]);
  });

  it("rejects non-numeric, boolean, non-finite and out-of-range geometry", () => {
    const msg = (k: string) => `annotation 1: ${k} must be a number 0..1 (fraction of the image)`;
    // arrow isolates the geometry error from the box-bounds check
    expect(validateAnnotations([{ kind: "arrow", x: 0.1, y: 0.1, x2: 2, y2: 0.1 }])).toEqual([msg("x2")]);
    expect(validateAnnotations([{ kind: "arrow", x: true, y: 0.1, x2: 0.5, y2: 0.1 }])).toEqual([msg("x")]);
    expect(validateAnnotations([{ kind: "arrow", x: 0.1, y: 0.1, x2: Number.NaN, y2: 0.1 }])).toEqual([msg("x2")]);
    expect(validateAnnotations([{ kind: "arrow", x: 0.1, y: 0.1, x2: 0.5, y2: Number.POSITIVE_INFINITY }]))
      .toEqual([msg("y2")]);
    expect(validateAnnotations([{ kind: "box", x: 0.1, y: 0.1, h: 0.1 }])).toEqual([msg("w")]);
  });

  it("reports a box that extends outside the image", () => {
    expect(validateAnnotations([box(0.8, 0.1, 0.3, 0.1)]))
      .toEqual(["annotation 1: box extends outside the image"]);
    expect(validateAnnotations([box(0.1, 0.8, 0.1, 0.3)]))
      .toEqual(["annotation 1: box extends outside the image"]);
  });

  it("requires text to be a string of at most MAX_TEXT characters", () => {
    const message = [`annotation 1: text must be a string of at most ${MAX_TEXT} characters`];
    expect(validateAnnotations([{ kind: "note", x: 0.5, y: 0.5, text: 7 }])).toEqual(message);
    expect(validateAnnotations([{ kind: "note", x: 0.5, y: 0.5, text: "x".repeat(MAX_TEXT + 1) }])).toEqual(message);
    expect(validateAnnotations([{ kind: "note", x: 0.5, y: 0.5, text: "x".repeat(MAX_TEXT) }])).toEqual([]);
  });
});

describe("untrusted annotation text", () => {
  const hostile = "<img src=x onerror=alert(1)>";

  it("is returned unchanged by describe and accepted by validation", () => {
    expect(describeAnnotation(note(0.5, 0.5, hostile), 1, 800, 600)).toBe(`1. point (400,300): ${hostile}`);
    expect(validateAnnotations([note(0.5, 0.5, hostile)])).toEqual([]);
  });

  it("exports the backend limits", () => {
    expect(MAX_ANNOTATIONS).toBe(30);
    expect(MAX_TEXT).toBe(1000);
    expect(MAX_NOTE).toBe(4000);
  });
});
