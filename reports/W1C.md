# W1C — Diff inspector view with inline review notes; RunInspector "Changes" tab

Mission W1, task W1-C (owner mandate `docs/product/mandates/2026-12-05-W1-diff-inspector-review-notes.md`).
The owner opens a handed-back task's changes, reads a coloured, line-numbered diff, attaches notes to lines and
sends every draft as one structured `owner_message` to the principal. Desktop only: no Python, Rust, new npm
dependency, `package.json`/`package-lock.json` change or `node_modules` install.

## Files changed

- `apps/desktop/src/review/DiffView.tsx` (new) — the inspector: load `bridge.taskDiff`, header (branch, base,
  commits, head), file list with jump, collapsible sections, hunks with old/new numbers and add/del/ctx/meta
  markers, inline note editors, a notes panel (edit/delete) and the single-message send.
- `apps/desktop/src/review/DiffView.css` (new) — Signal 2 layout and tones (`var(--...)` only; no colour literals).
- `apps/desktop/src/review/DiffView.test.tsx` (new) — 13 tests for the contract, the states and the untrusted-text
  guarantee.
- `apps/desktop/src/views/RunInspector.tsx` — `Changes` tab appended after the existing four; optional `submit`
  prop; renders `DiffView` for `run.task_id` (or "This run has no task").
- `apps/desktop/src/views/RunInspector.test.tsx` — existing tests unchanged; three tests added for the tab,
  submit pass-through and the no-task case.
- `apps/desktop/src/App.tsx` — exactly the single `<RunInspector ... />` element gained `submit={submit}`
  (`git diff` shows one line, +1/−1).
- `reports/W1C.md` (this file).

## Behaviour

- **Load.** `bridge.taskDiff(projectId, taskId)` is called on mount and whenever either id changes. A cancelled
  effect ignores a response from a previous id. `undefined` renders loading, a thrown error renders the message as
  text, and `null` renders "No branch yet — this task has no changes to review".
- **Header.** Branch and base in monospace; commits as short sha (7 chars) plus the subject as plain text (newest
  first, as served). The message head is `commits[0].sha`, or `null` when there are no commits.
- **Files.** The file list comes from the served numstat `files`, with `+additions`/`−deletions`; if either count is
  `null` the list shows "binary" (parsed status `binary`) or "unknown", never `+0`. Each entry jumps to its section
  (expand, `scrollIntoView` when available, then focus). Each section is a real `<button aria-expanded>`.
- **Hunks.** Header line, then rows with an old-number gutter, a new-number gutter, a `+`/`−` marker and the code.
  add/del rows use `--emerald-soft`/`--rose-soft` with `--emerald`/`--rose` markers; meta rows use `--amber-soft`;
  code is monospace. Binary files show "Binary file — no text diff"; mode-only files say no line changes.
- **Notes.** Every applicable line number is a button whose accessible name is
  `Add note to <path> line <N> (<new|old> side)`: `del` → old side/old number, `add`/`ctx` → new side/new number,
  `meta` → no button. Clicking opens one inline textarea (Save disabled while the text is blank) under that line.
  Saved notes appear inline and in a "Review notes" panel with Edit and Delete. Empty text cannot be saved.
- **Send.** `Send <N> note(s) to the principal` is disabled at N = 0 and while sending. One click calls
  `submit("owner_message", { text: composeNotesMessage(diff.task, diff.branch, head, notes), mode: "message" })`
  once (a synchronous ref guard plus the disabled state defeats double clicks), then clears the drafts and shows
  "Sent to the principal — accepted, not yet answered". A throw/rejection keeps the drafts and shows the error.
- **States.** Truncated shows "The diff was truncated at 400 kB; some files or lines are missing"; no files and an
  empty patch show "No changes against base".
- **Untrusted text.** Patch text, paths, commit subjects and the branch are React text only. There is no
  `dangerouslySetInnerHTML`, `innerHTML`, markdown rendering or `eval` in the view.
- **RunInspector.** Tabs are Timeline, Tool calls, Usage, Raw events, Changes. The Changes panel mounts `DiffView`
  only when selected. Without `submit`, the diff is still shown, the send button is disabled and the panel says
  "Sending is unavailable here."

## Decisions made alone

1. **Wiring the unavailable case without changing the DiffView contract.** `DiffView` keeps the required
   `submit` prop from the task contract and gains one optional `sendingUnavailable?: boolean`. `RunInspector`
   passes a no-op submit plus `sendingUnavailable={submit === undefined}` when it has no command channel, so the
   button is genuinely disabled and the note is shown. This is the smallest way to satisfy both the fixed
   DiffView signature and the RunInspector "disabled without submit" requirement without a second component.
2. **Keyboard wrap for the appended tab.** The existing test expects ArrowLeft on Timeline to select Raw events
   (the old last tab). Since Changes is appended after Raw events, ArrowLeft on Timeline now selects the
   second-to-last tab (Raw events) and ArrowRight from Raw events reaches Changes; every other direction uses the
   normal cycle. This preserves the established keyboard contract and every existing test while making Changes
   reachable by the arrow keys.
3. **Message task name.** The message uses `diff.task` (the server's task value), not the `taskId` prop, so the
   principal sees the task identity the API reported. `branch` and `head` also come from the served diff.
4. **`ctx` note target.** Context rows show the old number as a static gutter and the new number as the note
   button, because the contract maps `ctx` to the new side/new number. `add`/`ctx`/`del` therefore have exactly one
   note button per row with a unique accessible name; `meta` has none.
5. **File/section matching.** Sections are built from the served numstat `files` and matched to parsed files by
   newPath then oldPath. A parsed file the numstat list did not name is appended (counts "unknown") rather than
   hidden; a numstat file the parser did not produce shows "No textual changes for this file."
6. **Wording.** The send label pluralises ("1 note" / "N notes"); the sent and truncation notices use the exact
   text from the task. Drafts are component state only — the task did not ask for persistence.
7. **Narrow API use.** `parseUnifiedDiff` (W1-A) and `composeNotesMessage` (W1-B) are imported as-is; parsing,
   ordering, escaping and the 20 000-character cap are not reimplemented.

## Commands run and results (final head)

From `apps/desktop`:

- `npx tsc --noEmit -p .` — exit 0, no diagnostics.
- `npx vitest run src/review/DiffView.test.tsx src/views/RunInspector.test.tsx` — 2 files passed,
  31 tests passed (31), 0 failed.
- `npx vitest run` — 25 files passed (25), 249 tests passed (249), 0 failed, duration 9.80 s.

The full suite is well under five minutes, so the heavy lane was neither needed nor acquired.

## Limitations / follow-ups (not in scope)

- Drafts live in component state: leaving the run or reloading loses unsent notes. Persisting them would need a
  product decision and a storage contract.
- No row virtualisation; a maximal 400 kB patch renders every parsed row and could be heavy in a real browser.
  This is a rendering optimisation, not part of W1-C.
- Only one inline editor is open at a time (the line and the panel share it).
- Verification is jsdom + TypeScript only; no native Tauri/browser run was performed here.
