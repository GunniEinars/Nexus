// Visual annotation model (W3, D58). Dependency-free pure functions: no React, no DOM.
// Geometry is normalized to the image (0..1 fractions, origin top-left), exactly as the backend accepts and
// describes it: src/command_center/commands.py `_validate_annotations` and capture.py `to_pixels` / `feedback_text`.
// Annotation text is untrusted display data: this model never interprets or sanitises it; the UI renders it as text.
import type { VisualAnnotation } from "../api/types";

/** A position on the displayed image as 0..1 fractions of its width/height (origin top-left). */
export type Point = { x: number; y: number };

/** Integer pixel coordinates the backend renders/describes an annotation at. */
export type AnnotationPixels =
  | { kind: "box"; x: number; y: number; x2: number; y2: number }
  | { kind: "arrow"; x: number; y: number; x2: number; y2: number }
  | { kind: "note"; x: number; y: number };

/** Minimum accepted drag length per axis (box) / arrow length, as a fraction of the image. */
export const MIN_SIZE = 0.005;
/** Backend limit: `visual_feedback` accepts 1..MAX_ANNOTATIONS annotations (commands.py). */
export const MAX_ANNOTATIONS = 30;
/** Backend limit: annotation text is at most MAX_TEXT code points (commands.py). */
export const MAX_TEXT = 1000;
/** Backend limit: the free-form owner note is at most MAX_NOTE characters (commands.py). */
export const MAX_NOTE = 4000;

/** Clamp to [0, 1]; NaN becomes 0 so a bad rectangle can never leak NaN into geometry. */
export function clamp01(v: number): number {
  if (Number.isNaN(v)) return 0;
  if (v < 0) return 0;
  if (v > 1) return 1;
  return v;
}

/** Convert a client (event) position over the displayed image to a clamped 0..1 point. */
export function fromClient(
  clientX: number,
  clientY: number,
  rect: { left: number; top: number; width: number; height: number },
): Point {
  // A zero (or otherwise non-positive/NaN) rect has no area to divide by.
  if (!(rect.width > 0) || !(rect.height > 0)) return { x: 0, y: 0 };
  return {
    x: clamp01((clientX - rect.left) / rect.width),
    y: clamp01((clientY - rect.top) / rect.height),
  };
}

/** Normalize a drag between two points (in any direction) to a box clamped inside the image. */
export function normalizeBox(start: Point, end: Point): { x: number; y: number; w: number; h: number } {
  const x = clamp01(Math.min(start.x, end.x));
  const y = clamp01(Math.min(start.y, end.y));
  const x2 = clamp01(Math.max(start.x, end.x));
  const y2 = clamp01(Math.max(start.y, end.y));
  return { x, y, w: x2 - x, h: y2 - y };
}

/** True when an annotation is big enough to keep; a click without a drag must fail for boxes and arrows. */
export function minSize(a: VisualAnnotation, min = MIN_SIZE): boolean {
  switch (a.kind) {
    case "box":
      return a.w >= min && a.h >= min;
    case "arrow": {
      const dx = a.x2 - a.x;
      const dy = a.y2 - a.y;
      return Math.hypot(dx, dy) >= min;
    }
    case "note":
      return true;
  }
}

/** Python's `round`: halves go to the nearest even integer (round(0.5) == 0, round(2.5) == 2). */
function roundHalfToEven(v: number): number {
  const floor = Math.floor(v);
  const diff = v - floor;
  if (diff < 0.5) return floor;
  if (diff > 0.5) return floor + 1;
  return floor % 2 === 0 ? floor : floor + 1;
}

/** capture.py `to_pixels`: px(v, size) = max(0, min(size - 1, round(v * size))). */
function px(v: number, size: number): number {
  return Math.max(0, Math.min(size - 1, roundHalfToEven(v * size)));
}

/** Normalized annotation geometry -> integer pixel coordinates of a width x height image. */
export function toPixels(a: VisualAnnotation, width: number, height: number): AnnotationPixels {
  const x = px(a.x, width);
  const y = px(a.y, height);
  if (a.kind === "box") {
    return { kind: "box", x, y, x2: px(a.x + a.w, width), y2: px(a.y + a.h, height) };
  }
  if (a.kind === "arrow") {
    return { kind: "arrow", x, y, x2: px(a.x2, width), y2: px(a.y2, height) };
  }
  return { kind: "note", x, y };
}

const GEOMETRY: Record<VisualAnnotation["kind"], readonly string[]> = {
  box: ["x", "y", "w", "h"],
  arrow: ["x", "y", "x2", "y2"],
  note: ["x", "y"],
};

function isKind(v: unknown): v is VisualAnnotation["kind"] {
  return v === "box" || v === "arrow" || v === "note";
}

/**
 * Validate an untrusted annotations list, mirroring commands.py `_validate_annotations` messages (1-based index).
 * The box-bounds check is run per annotation (stricter than the backend's skip-on-earlier-error quirk, which the
 * mission explicitly allows).
 */
export function validateAnnotations(list: unknown): string[] {
  if (!Array.isArray(list) || list.length < 1 || list.length > MAX_ANNOTATIONS) {
    return [`1..${MAX_ANNOTATIONS} annotations`];
  }
  const errs: string[] = [];
  list.forEach((raw, idx) => {
    const i = idx + 1;
    if (typeof raw !== "object" || raw === null || Array.isArray(raw)) {
      errs.push(`annotation ${i}: kind must be box, arrow or note`);
      return;
    }
    const a = raw as Record<string, unknown>;
    if (!isKind(a.kind)) {
      errs.push(`annotation ${i}: kind must be box, arrow or note`);
      return;
    }
    const geometry = GEOMETRY[a.kind];
    const allowed = new Set<string>(["kind", "text", ...geometry]);
    const extra = Object.keys(a).filter((k) => !allowed.has(k)).sort();
    if (extra.length > 0) {
      errs.push(`annotation ${i}: unexpected [${extra.map((k) => `'${k}'`).join(", ")}]`);
    }
    for (const k of geometry) {
      const v = a[k];
      if (typeof v !== "number" || !Number.isFinite(v) || v < 0 || v > 1) {
        errs.push(`annotation ${i}: ${k} must be a number 0..1 (fraction of the image)`);
      }
    }
    if (a.kind === "box") {
      const { x, y, w, h } = a;
      if (
        typeof x === "number" && typeof y === "number" && typeof w === "number" && typeof h === "number" &&
        (x + w > 1.0001 || y + h > 1.0001)
      ) {
        errs.push(`annotation ${i}: box extends outside the image`);
      }
    }
    const text = "text" in a ? a.text : "";
    // Python len() counts code points, so count Unicode code points rather than UTF-16 code units.
    if (typeof text !== "string" || [...text].length > MAX_TEXT) {
      errs.push(`annotation ${i}: text must be a string of at most ${MAX_TEXT} characters`);
    }
  });
  return errs;
}

/** The exact numbered line capture.py `feedback_text` writes for one annotation. */
export function describe(a: VisualAnnotation, n: number, width: number, height: number): string {
  const p = toPixels(a, width, height);
  const text = (a.text ?? "").trim() || "(no text)";
  if (p.kind === "box") {
    return `${n}. box (${p.x},${p.y})\u2013(${p.x2},${p.y2}): ${text}`;
  }
  if (p.kind === "arrow") {
    return `${n}. arrow from (${p.x},${p.y}) to (${p.x2},${p.y2}): ${text}`;
  }
  return `${n}. point (${p.x},${p.y}): ${text}`;
}
