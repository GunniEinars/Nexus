# W3A — Visual annotation model (pure functions)

## What changed and why

Added a dependency-free TypeScript module that models the owner's visual annotations exactly as the backend accepts
and describes them (D58). No React, no DOM beyond the caller-supplied `rect`, type-only import from `../api/types`.

Files:

- `apps/desktop/src/visual/annotations.ts` — the model.
- `apps/desktop/src/visual/annotations.test.ts` — vitest coverage for the required behaviours.
- `reports/W3A.md` — this report.

## Exported API

Types:

- `Point = { x: number; y: number }`
- `AnnotationPixels` (extra helper type): `{kind, x, y}` plus `x2, y2` for box/arrow.

Constants:

- `MIN_SIZE = 0.005`
- `MAX_ANNOTATIONS = 30`
- `MAX_TEXT = 1000`
- `MAX_NOTE = 4000`

Functions:

- `clamp01(v: number): number` — clamps to `[0, 1]`; `NaN` → `0`.
- `fromClient(clientX, clientY, rect): Point` — client position → clamped fraction; a zero/non-positive rect gives
  `{x: 0, y: 0}` without NaN.
- `normalizeBox(start, end): {x, y, w, h}` — direction-independent drag box, clamped inside the image (`x+w <= 1`,
  `y+h <= 1`, `w,h >= 0`).
- `minSize(a: VisualAnnotation, min = MIN_SIZE): boolean` — box needs both sides `>= min`, arrow needs Euclidean
  length `>= min`, note is always true.
- `toPixels(a, width, height): AnnotationPixels` — mirrors `capture.py to_pixels`, including banker's rounding.
- `validateAnnotations(list: unknown): string[]` — mirrors `commands.py _validate_annotations` messages.
- `describe(a, n, width, height): string` — the exact numbered `feedback_text` line.

## Decisions made alone

- **Banker's rounding implementation.** `Math.round` rounds `.5` up, but the backend uses Python `round`. I implemented
  half-to-even via `floor` + fractional comparison, which reproduces `round(0.5) == 0`, `round(2.5) == 2`,
  `round(3.5) == 4` on the non-negative geometry domain.
- **Arrow length.** Interpreted "length" as Euclidean distance (`Math.hypot`) in fraction space; this is the natural
  notion of a drawn arrow's size and matches the requirement that a click without a drag be rejected.
- **`fromClient` degenerate rect.** Guards on `!(width > 0) || !(height > 0)` so zero, negative or `NaN` dimensions
  all take the safe `{0, 0}` path instead of dividing and leaking `NaN`. `clamp01` additionally turns a `NaN`
  numerator into `0`, so `NaN`/`±Infinity` in `rect.left/top` cannot escape either.
- **`clamp01` infinity.** Only `NaN` was specified; `±Infinity` falls through the ordinary `< 0` / `> 1` comparisons
  and clamps to `0`/`1`, which is the obviously correct extension.
- **Text length by code point.** `MAX_TEXT` is counted with `[...text].length` (Unicode code points) so the check
  matches Python's `len()` for characters outside the BMP; `.length` would count UTF-16 code units.
- **`text: null` is rejected.** The backend reads `a.get("text", "")` and rejects any non-string, including JSON
  `null`; I check whether the key is present rather than coalescing `null` to `""`. Still accepts a missing key.
- **Box-bounds check per annotation.** Per the task, `box extends outside the image` is evaluated for each annotation
  independently of earlier errors (stricter than the backend's `if not errs` quirk), and is skipped when the box
  geometry is not numeric (that key already gets its own message).
- **Unexpected-key rendering.** Emits `['a', 'z']` (sorted, single-quoted) to match the Python `sorted(set)` repr for
  the ordinary ASCII keys the backend produces.
- **Test-only name alias.** The model's `describe` collides with vitest's global `describe` in the test file, so the
  test imports it as `describeAnnotation`. Public API name is unchanged (`describe`).
- **`AnnotationPixels`** is exported as a small extra type (the brief allows extra helpers) so W3B/W3C can consume the
  pixel shape without duplicating it.

## Commands and results (run in `apps/desktop` on the final head)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no diagnostics.
- `node node_modules/vitest/vitest.mjs run` — exit 0; **37 test files passed (37)**; **356 tests passed, 1 skipped
  (357 total)**; duration 54.72 s.

No `npm install`/`npm ci` was run; `node_modules` was already linked into the worktree. Tests use no network and no
real worker.

## Limitations / open questions

- `toPixels` trusts validated input. It does not itself clamp geometry into `0..1` before scaling (the backend does
  not either); callers are expected to feed `validateAnnotations`-clean or normalized data. The `max(0, ...)` lower
  clamp still matches the backend formula.
- Arrow `minSize` is Euclidean; if W3B/W3C want a different metric they can pass their own `min` or extend locally.
  Keeping it here matches the stated "length" contract.
- `validateAnnotations` mirrors message text, not the backend's control flow: it reports all applicable errors for an
  annotation rather than stopping at the first, which the task explicitly permits ("being stricter is fine").
