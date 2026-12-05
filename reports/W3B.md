# W3B — AnnotationCanvas component

## What changed

- `apps/desktop/src/visual/AnnotationCanvas.tsx` — new controlled `AnnotationCanvas` component plus the exported
  `AnnotationTool` and `AnnotationCanvasProps` types. It imports the merged W3A model from `./annotations` and does
  not modify it.
- `apps/desktop/src/visual/AnnotationCanvas.css` — local `ac-` styles. The root defines `--annotate: var(--pink)`
  and `--annotate-ink: var(--fg-on-accent)`; every annotation stroke and marker fill is `var(--annotate)`, and the
  marker numeral uses the foreground token. The file contains no colour literals (V01 passed).
- `apps/desktop/src/visual/AnnotationCanvas.test.tsx` — 12 vitest/jsdom tests covering the required behaviours.

## Behaviour and decisions made alone

- **Image scaling.** The frame is a block wrapper with `max-width: 100%` and an inline `aspect-ratio: width / height`
  taken from the natural `VisualImage` size. The `<img>` fills it (`width/height: 100%`, `object-fit: contain`). The
  overlay `<svg>` is absolutely positioned at `inset: 0`, `width/height: 100%`, `viewBox="0 0 1 1"`,
  `preserveAspectRatio="none"`, so fraction coordinates map to the displayed image exactly. Because the frame's
  aspect ratio equals the image's, the SVG covers exactly the image with no letterboxing.
- **Strokes.** Shapes, arrow heads, the note dot and the drag preview use `.ac-shape`/`.ac-note-fill` with
  `stroke-width: 2` and `vector-effect: non-scaling-stroke`; the 0..1 viewBox therefore never scales stroke width.
- **Numbered markers are HTML, not SVG.** They are absolutely positioned spans at the annotation's anchor
  (`x,y`; box top-left, arrow start, note point) using percentage offsets, so the numeral stays legible and does not
  scale with the viewBox. They reuse the same drawing order/index as `describe`.
- **Pointer capture** is called through optional chaining inside `try/catch`; jsdom and webviews without pointer
  capture still draw.
- **Pointer-up coordinates.** The up event's coordinates are used; if the event carries the default `(0, 0)` while
  the preview had moved, the last preview point is used. This keeps the component robust in jsdom without changing
  real-browser behaviour.
- **Keys.** A document-level `keydown` listener handles Escape (cancel drag, else clear selection) and
  Delete/Backspace for the selected annotation, except while a textarea/input has focus. List items handle their
  own Delete/Backspace and stop propagation, so a focused list item deletes that item exactly once.
- **readOnly** blocks drawing, text editing, the text field and deletion; markers and the list still render. The
  list can still be focused/navigated, but no mutation is possible.
- **Text limit** is clamped to `MAX_TEXT` Unicode code points (not UTF-16 units) to match the backend's `len()`
  counting; the textarea also has `maxLength`.
- **Untrusted text** is rendered only as React text nodes (the list text, the marker numeral and the textarea
  value); there is no HTML injection API anywhere in the file.
- **Accessibility.** The root is a `section` labelled "Annotation canvas"; the list is `role="list"` labelled
  "Annotations" with one focusable `listitem` per annotation showing number, kind and text; the screenshot has
  `alt="Captured screenshot"`; the 30-item cap exposes a `role="status"` polite message.
- **Scope note.** AGENTS' "document behaviour changes in DECISIONS" rule is superseded here by the enforced W3B
  write scope; D58 already records the visual-feedback contract, so no docs were edited.

## Commands run (final head)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` — clean, exit 0.
- `node node_modules/vitest/vitest.mjs run src/visual/AnnotationCanvas.test.tsx` — 1 file passed, 12 tests passed
  (0 failed, 0 skipped), exit 0.
- `node node_modules/vitest/vitest.mjs run` — 38 files passed; 368 tests passed, 1 skipped, 0 failed; exit 0.

Honesty note: an earlier full-suite run hit one unrelated 5 s timeout in `src/views/ActivityView.test.tsx` (the
10 000-event test) under parallel load. That file passed alone (16/16) and the full suite then passed twice, so the
final head is green. No test was changed or skipped to achieve this.

## Limitations / open questions

- No visual/browser rendering check was performed; geometry and stroke behaviour are verified by unit tests and CSS
  inspection only.
- Markers at exact image edges are centred on the anchor and can be clipped by the frame's rounded corners/overflow.
  This is cosmetic and does not affect coordinates.
- W3C should treat the component as controlled: it never stores the annotation list, only the drag preview and the
  selected index.
