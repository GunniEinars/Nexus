# RPB1 — "Report a problem" (FINISH_PLAN item 9, CP9 friction channel, D190)

## Changed

- `apps/desktop/src/shell/ReportProblem.tsx` — new `ReportProblem({ submit })` component.
  - Ghost button "Report a problem" opens a dialog (`role="dialog"`, `aria-modal="true"`, `aria-label="Report a problem"`).
  - Text area labelled "What went wrong, and what did you expect?" with a live character counter (`N / 4000`) and a 4000-character limit.
  - **Send** is disabled when the trimmed text is empty or longer than 4000 characters, and while a send is in flight (also guarded by a ref so double clicks send once).
  - **Send** calls `submit("report_problem", { text })` once with the trimmed text. The dialog's Send is the confirmation.
  - Success shows: "Thank you. The principal will look at it, and it will be in the Handback report." and closes the dialog after 3 s.
  - Failure shows the error on one line (`role="alert"`) and keeps the typed text.
  - **Cancel** closes and resets the dialog. Uses existing `btn ghost` / `btn primary` classes and design tokens (inline styles, since only the two scoped source files could be changed).
- `apps/desktop/src/shell/ReportProblem.test.tsx` — 5 vitest/Testing Library tests: open/close, Send disabled for empty/whitespace and >4000, exact command sent once with trimmed text (double click ignored), success message and 3 s close, failure one-line error with text kept.

## Decisions made alone

- Validation is applied to the trimmed text (1–4000 characters), matching the server rule in `src/command_center/commands.py` (`1 <= len(args["text"].strip()) <= 4000`) and because the trimmed text is what gets sent. The visible counter shows the raw textarea length.
- The `submit` prop type accepts `(kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void`, matching the existing `submit` convention used by other views; a thrown error/rejection is treated as failure and the first non-empty line of the error message is shown.
- Error line extraction strips surrounding whitespace and falls back to "Could not send the report. Please try again." when the error has no text.
- No extra CSS file was added (out of scope); styles use existing classes and design tokens inline.

## Commands and results

All run in `apps/desktop` on the final head.

- `$env:NEXUS_VITE_CACHE_DIR=".vite-cache-rpb1"; npm test -- src/shell/ReportProblem.test.tsx --no-fsModuleCache` (first run)
  - 1 test file passed, 5 tests passed, 0 failed/skipped, exit 0.
- `$env:NEXUS_VITE_CACHE_DIR=".vite-cache-rpb1"; npm test -- src/shell --no-fsModuleCache` (final head)
  - 14 test files passed, 83 tests passed, 0 failed/skipped, exit 0.
- `npx tsc --noEmit` (final head)
  - exit 0, no output.
- Plain `npm test -- src/shell` without the env/flag failed at startup with `EPERM: operation not permitted, rmdir ...\apps\desktop\node_modules\.vitest-cache` because this Low-integrity worker's `node_modules` is read-only. The repository's `vite.config.ts` (D138) supports `NEXUS_VITE_CACHE_DIR` for this case; the cache was written to a temporary folder inside the worktree and removed afterwards, and vitest's fs module cache was disabled with `--no-fsModuleCache`. On a normally writable checkout plain `npm test -- src/shell` should use the default path.
- One shell command setting `NEXUS_VITE_CACHE_DIR` to the out-of-worktree tmp path was refused by the privacy boundary; the refusal was not worked around, and the cache directory was instead placed inside the worktree temporarily.

## Limitations / open questions

- The principal wires the component into `App.tsx` and passes the real `submit` (mapping to `bridge.command(projectId, kind, args)` or the app's existing submit helper). Not mounted here.
- No separate confirmation step beyond the dialog's Send, as specified.
- Auto-close on success uses a 3 s timer that is cleared on unmount/close.
