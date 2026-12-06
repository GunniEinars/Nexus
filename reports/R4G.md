# R4G — Visual feedback remainder: external screenshots, before/after, task linking (WS2)

Worktree: `C:/Users/goe/.dcc/projects/dcc-auto/worktrees/wt-r4g-visual-remainder` (branch `r4g-visual-remainder`).
Mission R4, task G; owner mandate APPR4; goal G-R4-engineering; D90. No new API, no new command fields, no new
dependencies.

## What changed

### 1. External screenshot import as an annotation base

- New `apps/desktop/src/visual/importImage.ts`:
  - `validateImageHeader` requires the declared MIME (`image/png` / `image/jpeg`) and the magic bytes to identify
    the same type. PNG and JPEG signatures are accepted; other types, non-image bytes, a type/magic mismatch, and
    files over 10 MiB are refused with distinct messages.
  - `prepareImportedImage(file)` reads the header, creates one object URL, decodes through
    `createImageBitmap(file)` (with an `<img>` object-URL fallback when that API is unavailable), and returns the
    natural dimensions. Every rejection revokes the URL before returning; a decode failure has its own message.
  - `releaseImportedImage` revokes an object URL (best effort, null-safe).
- `apps/desktop/src/views/VisualView.tsx` gains an `ImportPanel`:
  - file input (`accept="image/png,image/jpeg"`), busy state, clear `role="alert"` refusals;
  - the accepted image is the base of the existing `AnnotationCanvas` (new optional `alt` prop on the canvas, default
    unchanged);
  - an imported image has no server capture id, so it is **never** sent as `visual_feedback`. The hand-off is the
    existing `submit("owner_message", { text, mode: "message" })` path: the text lists each annotation through the
    shared `describe()` (pixel coordinates, matching `capture.py` feedback text) plus the owner note. The image bytes
    are not uploaded, and the UI says so;
  - object URLs are revoked on replace, on "Remove imported screenshot", and on unmount; a stale decode result is
    discarded and its URL revoked. No image data is written to `localStorage`/`sessionStorage`.
  - an imported image can be compared with a server capture in the same comparison component.

### 2. Before/after comparison

- `CompareBlock` is now a small reusable component with two modes:
  - **slider overlay** (the existing split, before clipped over after) with a native range input that exposes
    `aria-valuenow`/`aria-valuemin`/`aria-valuemax` and handles ArrowLeft/ArrowRight/ArrowDown/ArrowUp (±1),
    PageUp/PageDown (±10), Home (0) and End (100);
  - **side by side**, two labelled figures.
- The capture detail compares the selected capture with another capture as before; sending feedback sets
  `compare_to` only when a comparison capture is selected (existing `visual_feedback.compare_to`).
- The import panel compares a server capture (before) with the imported image (after).

### 3. Task linking

- The capture-detail picker only lists tasks from the snapshot. The previous fallback option that re-offered the
  capture's historical task id when it was absent from the snapshot was removed, and `sendFeedback` includes `task`
  only when the chosen id is currently in the snapshot. A capture whose historical task is absent shows an
  explanatory line instead of allowing an invalid id.

### Tests

- `apps/desktop/src/visual/importImage.test.ts` (new): PNG/JPEG signature detection; declared MIME + magic agreement
  (legitimate path, D26); wrong MIME, bad magic, mismatch, and > 10 MB refusals.
- `apps/desktop/src/views/VisualView.test.tsx` additions:
  - PNG import accepted (mocked `createImageBitmap` and object URLs), annotated, and sent as `owner_message` with
    the note and annotation text; the call list never contains `visual_feedback`;
  - JPEG accepted (legitimate path, D26);
  - wrong MIME, bad magic, > 10 MB refusal without decoding;
  - decode failure refused and its object URL revoked;
  - object URLs revoked on replace and on unmount;
  - imported image compared with a server capture in slider and side-by-side modes;
  - comparison slider keyboard control (`aria-valuenow`, ArrowRight, Home) and mode switching;
  - feedback send includes `task` + `compare_to` when chosen (existing test) and omits both when not chosen;
  - an unknown historical task cannot be chosen or sent.

## Decisions made alone

1. **Hand-off path.** `owner_message` already exists and is used by the review and principal workspaces, so it is the
   existing path that needs no server capture. The imported path therefore sends text only and never calls
   `visual_feedback`; no new command and no new API were added.
2. **Validation strictness.** Both the declared MIME and the magic bytes must say PNG/JPEG and must agree. This
   refuses renamed files rather than trusting the extension/type alone.
3. **Decoding.** `createImageBitmap(file)` is used when the runtime provides it; otherwise the already-created
   object URL is loaded into an `Image`. Both are the "decoded Image/ImageBitmap" the task requires.
4. **Object URLs.** They are used exactly because the task requires their lifecycle. Pre-decode refusals create no
   URL; decode failures revoke immediately; accepted images are revoked on replace/remove/unmount and stale results
   are revoked.
5. **Comparison mode is local state** in `CompareBlock` (default slider), so switching captures/selection reopens the
   slider without persisting a preference.
6. **Task validity.** "Invalid" means not in the snapshot's `tasks` (the picker's source). Historical capture tasks
   are displayed as facts but are not selectable or sendable.
7. **Import message size.** The composed owner message is checked against `commands.py` `MAX_TEXT` (20 000); the send
   button is disabled with an explicit count if 30 annotations plus a note would exceed it. The note itself stays at
   the 4 000-character `MAX_NOTE` limit.

## Wiring request (protected file; not changed)

The packaged Tauri window's CSP is
`img-src 'self' data:` (`apps/desktop/src-tauri/tauri.conf.json`). Chromium refuses `blob:` object URLs under that
directive, so the imported-image `<img>` needs `blob:` to render in the native desktop. Request: change only that
directive to `img-src 'self' data: blob:`. The view code and tests are complete; jsdom does not enforce CSP, so this
is not covered by the Vitest evidence. No other protected file needs a change.

## Commands and results (final content)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` → exit 0, no diagnostics.
- `node node_modules/vitest/vitest.mjs run src/views/VisualView.test.tsx src/visual` → exit 0;
  `Test Files 4 passed (4)`, `Tests 64 passed (64)`.
- `node node_modules/vitest/vitest.mjs run` (whole desktop suite) → exit 0;
  `Test Files 61 passed (61)`, `Tests 755 passed | 1 skipped (756)`; the final run took 37.72 s (an earlier identical
  run took 33.42 s).
- `node node_modules/vite/bin/vite.js build` → exit 0, built in 19.31 s (only the pre-existing >500 kB chunk warning).

No Python files changed, so no `pytest` run was required or performed.

The shared heavy-lane acquire command was attempted as instructed and refused by the privacy guard (content-free
guard: recursive enumeration of the user profile root inside a script). Per `AGENTS.md` it was not retried or worked
around. The full suite then completed in under 40 s (37.72 s on the final head), below the > 5 min heavy-lane
threshold, so no lane contention was introduced.

## Limitations

- Native rendering of imported object URLs is not verified here; the CSP wiring request above is required for the
  packaged desktop. All import/revocation behaviour is verified with mocked `createImageBitmap` and object URLs in
  jsdom.
- No native/visual end-to-end run was in this task's scope; the principal's visual acceptance should check the import
  panel in the built desktop once the CSP is wired.
- An imported screenshot cannot produce a `VisualFeedbackRecord` (by design): the principal receives the annotation
  list and note as an owner message, and the UI states that the image itself was not uploaded.
- The full suite reports one pre-existing skipped test; R4G adds no skips.
