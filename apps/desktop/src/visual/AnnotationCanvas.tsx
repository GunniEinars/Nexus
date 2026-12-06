// Annotation canvas for visual feedback (W3B, D58). Controlled by the caller: the only local state is the
// in-progress drag preview and the selected index. Geometry is normalized 0..1 fractions (origin top-left), so the
// numbers go to the backend unchanged; rendering/shape/description rules live in ./annotations (W3A).
// Annotation text is untrusted display data: it is always rendered as React text, never as HTML.
import { useEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent, KeyboardEvent as ReactKeyboardEvent } from "react";
import type { VisualAnnotation } from "../api/types";
import { fromClient, MAX_ANNOTATIONS, MAX_TEXT, minSize, normalizeBox } from "./annotations";
import type { Point } from "./annotations";
import "./AnnotationCanvas.css";

export type AnnotationTool = "box" | "arrow" | "note" | "select";

export interface AnnotationCanvasProps {
  /** Data URL from Bridge.visualImage. */
  src: string;
  /** Natural image size in pixels (from VisualImage). */
  width: number;
  height: number;
  /** Controlled annotation list, in drawing order. */
  annotations: VisualAnnotation[];
  onChange: (list: VisualAnnotation[]) => void;
  tool: AnnotationTool;
  readOnly?: boolean;
  /** Accessible description of the base image; a captured window by default, an imported file when overridden. */
  alt?: string;
}

type Drag = { start: Point; current: Point };

/** A normalized-space arrow head (two short lines) so the arrow reads as a direction without a scaling stroke. */
function arrowHeadPoints(a: { x: number; y: number; x2: number; y2: number }): string {
  const dx = a.x2 - a.x;
  const dy = a.y2 - a.y;
  const len = Math.hypot(dx, dy);
  if (!(len > 0)) return "";
  const ux = dx / len;
  const uy = dy / len;
  const size = 0.025;
  const back = 0.6;
  const left = { x: a.x2 - size * (ux + uy * back), y: a.y2 - size * (uy - ux * back) };
  const right = { x: a.x2 - size * (ux - uy * back), y: a.y2 - size * (uy + ux * back) };
  return `${left.x},${left.y} ${a.x2},${a.y2} ${right.x},${right.y}`;
}

function MarkerPosition(a: VisualAnnotation): Point {
  return { x: a.x, y: a.y };
}

function removeAt(list: VisualAnnotation[], idx: number): VisualAnnotation[] {
  return list.filter((_, i) => i !== idx);
}

function withText(a: VisualAnnotation, text: string): VisualAnnotation {
  return { ...a, text };
}

export function AnnotationCanvas({ src, width, height, annotations, onChange, tool, readOnly = false, alt = "Captured screenshot" }: AnnotationCanvasProps) {
  const overlayRef = useRef<SVGSVGElement | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);

  // Derive the selection so an externally shortened list can never point at a missing annotation.
  const selected = selectedIndex !== null && selectedIndex < annotations.length ? selectedIndex : null;
  const full = annotations.length >= MAX_ANNOTATIONS;
  const canDraw = !readOnly && tool !== "select" && !full;

  const pointFrom = (e: { clientX: number; clientY: number }): Point | null => {
    const el = overlayRef.current;
    if (!el) return null;
    return fromClient(e.clientX, e.clientY, el.getBoundingClientRect());
  };

  const select = (idx: number) => {
    if (readOnly && tool !== "select") return;
    setSelectedIndex(idx);
  };

  const startDrag = (e: ReactPointerEvent<SVGSVGElement>) => {
    // With the select tool a click on empty image space clears the selection; shapes/markers stop propagation.
    if (tool === "select") {
      if (!readOnly) setSelectedIndex(null);
      return;
    }
    if (!canDraw) return;
    const p = pointFrom(e);
    if (!p) return;
    e.preventDefault();
    setDrag({ start: p, current: p });
    try {
      e.currentTarget.setPointerCapture?.(e.pointerId);
    } catch {
      // jsdom (and some embedded webviews) do not implement pointer capture; drawing still works.
    }
  };

  const moveDrag = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    const p = pointFrom(e);
    if (!p) return;
    setDrag({ start: drag.start, current: p });
  };

  const finishDrag = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    const { start } = drag;
    // Prefer the pointerup coordinates; fall back to the last preview if the event carries no position (jsdom).
    const p =
      e.clientX === 0 && e.clientY === 0 && (drag.current.x !== 0 || drag.current.y !== 0)
        ? drag.current
        : pointFrom(e);
    setDrag(null);
    try {
      e.currentTarget.releasePointerCapture?.(e.pointerId);
    } catch {
      // ignored: matching guard for setPointerCapture
    }
    if (!p || !canDraw) return;

    let next: VisualAnnotation;
    if (tool === "box") {
      const b = normalizeBox(start, p);
      next = { kind: "box", x: b.x, y: b.y, w: b.w, h: b.h };
    } else if (tool === "arrow") {
      next = { kind: "arrow", x: start.x, y: start.y, x2: p.x, y2: p.y };
    } else {
      next = { kind: "note", x: p.x, y: p.y };
    }
    if (!minSize(next)) return; // a click with the box/arrow tool adds nothing
    onChange([...annotations, next]);
    setSelectedIndex(annotations.length);
  };

  const cancelDrag = () => setDrag(null);

  const remove = (idx: number) => {
    if (readOnly) return;
    onChange(removeAt(annotations, idx));
    setSelectedIndex(null);
  };

  const changeText = (idx: number, text: string) => {
    if (readOnly) return;
    // The backend counts text in Unicode code points (commands.py), so clamp by code points, not UTF-16 units.
    const clamped = [...text].slice(0, MAX_TEXT).join("");
    onChange(annotations.map((a, i) => (i === idx ? withText(a, clamped) : a)));
  };

  // Document-level keys: Delete/Backspace remove the selection (unless a text field has focus), Escape cancels a
  // drag or clears the selection. List items handle their own Delete/Backspace and stop propagation.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (drag) {
          setDrag(null);
          e.preventDefault();
        } else if (selected !== null) {
          setSelectedIndex(null);
          e.preventDefault();
        }
        return;
      }
      if (readOnly || selected === null) return;
      if (e.key !== "Delete" && e.key !== "Backspace") return;
      const active = document.activeElement;
      if (active && (active.tagName === "TEXTAREA" || active.tagName === "INPUT")) return;
      e.preventDefault();
      onChange(annotations.filter((_, i) => i !== selected));
      setSelectedIndex(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [annotations, drag, onChange, readOnly, selected]);

  const onItemKeyDown = (idx: number) => (e: ReactKeyboardEvent<HTMLLIElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setSelectedIndex(idx);
      return;
    }
    if (readOnly) return;
    if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      e.stopPropagation();
      remove(idx);
    }
  };

  const marker = (a: VisualAnnotation, idx: number) => {
    const p = MarkerPosition(a);
    const n = idx + 1;
    return (
      <span
        key={`m-${idx}`}
        className={`ac-marker${tool === "select" ? " ac-marker-clickable" : ""}${selected === idx ? " ac-selected" : ""}`}
        style={{ left: `${p.x * 100}%`, top: `${p.y * 100}%` }}
        data-testid={`ac-marker-${n}`}
        onPointerDown={(e) => {
          if (tool !== "select") return;
          e.stopPropagation();
          select(idx);
        }}
        onClick={() => select(idx)}
      >
        {n}
      </span>
    );
  };

  const shape = (a: VisualAnnotation, idx: number) => {
    const onPointerDown = (e: ReactPointerEvent<SVGElement>) => {
      if (tool !== "select") return;
      e.stopPropagation();
      select(idx);
    };
    const cls = `ac-shape${tool === "select" ? " ac-selectable" : ""}${selected === idx ? " ac-selected" : ""}`;
    if (a.kind === "box") {
      return (
        <rect
          key={`s-${idx}`}
          className={cls}
          x={a.x}
          y={a.y}
          width={a.w}
          height={a.h}
          onPointerDown={onPointerDown}
        />
      );
    }
    if (a.kind === "arrow") {
      return (
        <g key={`s-${idx}`}>
          <line className={cls} x1={a.x} y1={a.y} x2={a.x2} y2={a.y2} onPointerDown={onPointerDown} />
          <polyline className={cls} points={arrowHeadPoints(a)} onPointerDown={onPointerDown} />
        </g>
      );
    }
    return (
      <circle
        key={`s-${idx}`}
        className={`ac-note-fill${tool === "select" ? " ac-selectable" : ""}${selected === idx ? " ac-selected" : ""}`}
        cx={a.x}
        cy={a.y}
        r={0.012}
        onPointerDown={onPointerDown}
      />
    );
  };

  const preview = (() => {
    if (!drag) return null;
    if (tool === "box") {
      const b = normalizeBox(drag.start, drag.current);
      return <rect className="ac-shape ac-preview" x={b.x} y={b.y} width={b.w} height={b.h} />;
    }
    if (tool === "arrow") {
      const a = { x: drag.start.x, y: drag.start.y, x2: drag.current.x, y2: drag.current.y };
      return (
        <g>
          <line className="ac-shape ac-preview" x1={a.x} y1={a.y} x2={a.x2} y2={a.y2} />
          <polyline className="ac-shape ac-preview" points={arrowHeadPoints(a)} />
        </g>
      );
    }
    return null;
  })();

  return (
    <section className="ac-root" aria-label="Annotation canvas">
      <div className="ac-frame" style={{ aspectRatio: `${width} / ${height}` }}>
        <img className="ac-image" src={src} alt={alt} width={width} height={height} draggable={false} />
        <svg
          ref={overlayRef}
          className={`ac-overlay${tool === "select" ? " ac-selecting" : ""}${canDraw ? " ac-drawing" : ""}${
            readOnly ? " ac-readonly" : ""
          }`}
          viewBox="0 0 1 1"
          preserveAspectRatio="none"
          data-testid="ac-overlay"
          aria-hidden="true"
          onPointerDown={startDrag}
          onPointerMove={moveDrag}
          onPointerUp={finishDrag}
          onPointerCancel={cancelDrag}
        >
          {annotations.map(shape)}
          {preview}
        </svg>
        <div className="ac-marker-layer">{annotations.map(marker)}</div>
      </div>

      {!readOnly && selected !== null && annotations[selected] && (
        <div className="ac-editor">
          <textarea
            className="ac-text"
            aria-label={`Text for annotation ${selected + 1}`}
            maxLength={MAX_TEXT}
            value={annotations[selected].text ?? ""}
            onChange={(e) => changeText(selected, e.target.value)}
          />
          <button
            type="button"
            className="ac-delete btn danger"
            aria-label={`Delete annotation ${selected + 1}`}
            onClick={() => remove(selected)}
          >
            Delete
          </button>
        </div>
      )}

      {!readOnly && full && (
        <p className="ac-status" role="status" aria-live="polite">
          Maximum of {MAX_ANNOTATIONS} annotations reached. Remove one to add another.
        </p>
      )}

      <ul className="ac-list" role="list" aria-label="Annotations">
        {annotations.map((a, idx) => (
          <li
            key={`l-${idx}`}
            className={`ac-item${selected === idx ? " ac-selected" : ""}`}
            tabIndex={0}
            role="listitem"
            onClick={() => select(idx)}
            onKeyDown={onItemKeyDown(idx)}
          >
            <span className="ac-item-num">{idx + 1}</span>
            <span className="ac-item-kind">{a.kind}</span>
            <span className="ac-item-text">{a.text ?? ""}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
