<!-- Delegated mission W3 (principal-authored, NOT an owner mandate; implements owner mandate DEC2 section 4 and roadmap item W3), recorded verbatim from the stored message M-20261205T073748259 (DCC command inbox, received 2026-12-05T07:37:48Z, delivered to the headless principal of dcc-auto). Never edit; interpretations go to docs/DECISIONS.md. -->

Delegated mission W3 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements owner mandate DEC2 §4 and roadmap item W3): the visual feedback workspace in the desktop app.

Context: NEXUS desktop, `apps/desktop` (React 19 + TypeScript + Vite; tests `npx vitest run`, types `npx tsc --noEmit -p .`,
both from `apps/desktop`; `node_modules` is linked into every worktree, never run npm install). Read `AGENTS.md`,
`docs/design/SIGNAL_2.md`, and `docs/DECISIONS.md` D58 first. Desktop only: no Python, no Rust, no new npm dependency.

Goal: the owner captures the running native build NEXUS launched, draws boxes/arrows/numbered notes on the screenshot,
links it to a task, optionally compares with an earlier capture (before/after), and sends it as ONE structured visual
feedback command to the principal; later accepts or rejects the result visually.

Fixed contract (already implemented and merged; do NOT change it):
- Types in `apps/desktop/src/api/types.ts`: `VisualAnnotation` (box `{x,y,w,h}`, arrow `{x,y,x2,y2}`, note `{x,y}`,
  each with optional `text` ≤ 1000 chars; ALL coordinates are fractions 0..1 of the image, origin top-left; a box
  must stay inside the image), `VisualCapture`, `VisualFeedbackRecord`, `VisualImage`.
- Bridge (`apps/desktop/src/api/bridge.ts`): `visualCaptures(projectId)` (newest first) and
  `visualImage(projectId, captureId, file?)` → `{data_url, width, height, file}` or null. `FakeBridge` takes
  `data.visual[projectId]` and `data.images["<project>:<file>"]` (file = `<capture>.png` or an annotated
  `<capture>.fbN.png`).
- Commands via the App's `submit(kind, args)`:
  `visual_capture {instance?, task?, label?}`;
  `visual_feedback {capture, annotations (1..30), note? (≤ 4000), task?, compare_to?}`;
  `visual_review {capture, decision: "accept"|"reject", note?}`.
  The supervisor executes them; a submit means "accepted", never "done".
- `window_title` is UNTRUSTED text from another application: render as plain text only. `source_revision: null`
  means unknown — show "revision unknown", never guess.

Plan it as three worker tasks with these exact, non-overlapping write scopes, in this dependency order:

W3A (no dependencies) — annotation model.
  Scope: `apps/desktop/src/visual/annotations.ts`, `apps/desktop/src/visual/annotations.test.ts`.
  - Pure functions only: `clamp01`; `normalizeBox(start, end)` from two drag points (any direction) to `{x,y,w,h}`,
    clamped inside the image; `fromClient(clientX, clientY, rect)` → fractions; `toPixels(a, width, height)`, which
    must match the backend: `round(v * size)`, clamped to `size - 1`; `validateAnnotations(list)` → error strings,
    mirroring the backend contract (kinds, 0..1, box inside the image, text ≤ 1000, 1..30 items, no extra keys);
    `minSize` filtering, so a click without a drag never makes a zero box; `describe(a, n, width, height)` → the
    one-line text the backend writes, e.g. "1. box (100,75)–(300,225): text".
  - Tests: drag in all four directions; clamping; the zero-size guard; round-trip pixels; every validation error; a
    `<img onerror>` text stays a plain string.

W3B (depends on W3A) — annotation canvas component.
  Scope: `apps/desktop/src/visual/AnnotationCanvas.tsx`, `apps/desktop/src/visual/AnnotationCanvas.css`,
  `apps/desktop/src/visual/AnnotationCanvas.test.tsx`.
  - Props: `{src: string (data URL), width, height, annotations, onChange(list), tool: "box"|"arrow"|"note"|"select",
    readOnly?}`.
  - Renders the image scaled to fit (keeping the aspect ratio), with an absolutely positioned SVG overlay in the
    same coordinate space (viewBox 0..1 × 0..1, preserveAspectRatio none).
  - Drawing with pointer events: drag for box and arrow; click for note.
  - Numbered markers in drawing order. Selecting an annotation shows a text field to edit its text. Delete with the
    Delete key or a button.
  - Keyboard accessible: the annotation list is focusable, and Delete and Escape work.
  - Colours only from Signal 2 tokens. Add a dedicated `--annotate` token ONLY inside AnnotationCanvas.css as a
    local custom property set from an existing accent/rose token; no colour literals (test V01 must pass).
  - Tests: drawing a box via pointer events produces normalized coordinates; a note via click; editing text;
    deleting; readOnly blocks edits.

W3C (depends on W3A and W3B) — the Visual workspace view and integration.
  Scope: `apps/desktop/src/views/VisualView.tsx`, `apps/desktop/src/views/VisualView.css`,
  `apps/desktop/src/views/VisualView.test.tsx`. In `apps/desktop/src/App.tsx`, ONLY:
  - one new SECTIONS entry `{ id: "visual", label: "Visual feedback", icon: <an existing lucide-react icon such as
    ScanEye or Image>, group: "Engineer", subtitle: "Capture the running build, annotate, send to the principal" }`
    placed after "runs";
  - one `{section === "visual" && <VisualView bridge={bridge} projectId={selected} snapshot={snap} submit={submit} />}`
    line.
  Nothing else in App.tsx.
  - **Gallery.** Captures newest first: thumbnail (loaded lazily via `visualImage`), time, package, task, revision or
    "revision unknown", a feedback count, and a review badge (accepted / rejected / not reviewed). There is a
    Refresh button and polling every 5 s while the view is open.
  - **"Capture running build".**
    - Submits `visual_capture` with an optional task (a select over `snapshot.tasks`) and a label.
    - Explains in the empty state that only builds launched by NEXUS's native lane can be captured (D58).
    - Shows the command outcome when the gallery refreshes.
  - **Detail.**
    - AnnotationCanvas with a tool bar (Box, Arrow, Note, Select) and a task link select.
    - "Compare with…": choose an earlier capture, shown side by side with a draggable split slider over the two
      images, read-only.
    - An owner note field.
    - "Send to the principal (N annotations)", disabled when `validateAnnotations` reports errors. It calls
      `submit("visual_feedback", …)` exactly once, then clears the draft and shows "Sent — accepted by NEXUS, the
      principal will answer in the Principal workspace".
    - Past feedback for the capture is listed: its annotated image (via `visualImage(file)`), note and message id.
    - Accept and Reject buttons submit `visual_review`.
  - **States:** loading, error, no project, no captures.
  - **Tests (FakeBridge):**
    - the gallery renders;
    - the capture button submits `visual_capture`;
    - drawing then sending produces exactly one `visual_feedback` with normalized annotations and the `task` and
      `compare_to` args;
    - review submits `visual_review`;
    - an untrusted window title renders as text (no HTML);
    - "revision unknown" for null.

Acceptance for the whole mission: `npx tsc --noEmit -p .` clean and `npx vitest run` fully passing (including V01
colour and contrast tests) on the integrated main; each task merged by the normal review lifecycle.
