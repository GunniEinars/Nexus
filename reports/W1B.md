# W1B — Review-note model and the principal message

Mission W1, task W1-B. A pure model for the owner's line-level review notes and one deterministic Markdown
message that carries all of them to the principal as a single `owner_message`. Desktop only; no UI in this task
(the view is W1-C).

## Files changed

- `apps/desktop/src/review/notes.ts` (new) — `ReviewNote`, `OWNER_MESSAGE_LIMIT` (20000, matching
  `MAX_TEXT` in `src/command_center/commands.py`) and `composeNotesMessage(task, branch, head, notes)`.
- `apps/desktop/src/review/notes.test.ts` (new) — 10 tests covering the contract and its edge cases.
- `reports/W1B.md` (this file).

No Python, Rust, `package.json`/`package-lock.json`, `App.tsx` or other file was touched, and no dependency was
added.

## What the message looks like

```
## Owner review notes for task <task> (branch <branch>, head <head|unknown>)

### <path>

`<path>:<line>` (<new|old> side)

```<fence longer than any backtick run in the code line>
<code line>
```

<owner text>

...

Please decide the correction (continue the task, or explain why not).
```

Blocks are joined with a blank line. Files are ordered by path; notes within a file by line, then side (`old`
before `new`), then id. A marker `… N more notes not included (message limit 20000 characters).` is inserted before
the closing line when notes are omitted, and a note that cannot fit by itself is cut with `[truncated]`.

## Decisions made alone

1. **Ordering is a total order.** The comparator is path → line → side (`old` first) → id, with `code` and `text`
   as final tie-breakers. The last two are not in the contract's visible order but make the order total even when
   two notes share id/path/line/side, so the output never depends on the input array's order. Path/id comparisons
   use code-unit `<`/`>` (not `localeCompare`) so the result does not depend on the host locale/ICU. The input is
   copied with `slice()` and never mutated.
2. **Fences.** `codeFence` uses `` ` `` repeated `max(3, longestBacktickRun(code) + 1)` times, so a line containing
   a run of 3 or 4 backticks gets a 4- or 5-backtick fence and survives verbatim. `inlineCode` uses a delimiter of
   `max(1, longestBacktickRun(value) + 1)`; when the value contains a backtick it pads the content with one space
   at each end (CommonMark strips one padding space at each end), so `` `path:line` `` stays intact for paths such
   as `src/a`b.ts`.
3. **Validation.** Empty `notes` throws; `text` that trims to empty throws; `line` must be `Number.isInteger` and
   `> 0`. Every error names the offending note by id (and path/line), so a UI can point at it.
4. **Length cap algorithm.** If the full message fits, it is returned. Otherwise notes are included whole in order
   while `header + included sections + marker(remaining) + closing` still fits; the marker count is the number of
   notes after the last included one. When not even one whole note fits, the first note is the "single note too
   long by itself", so its rendered block is cut to the exact available budget and `[truncated]` appended, then the
   marker covers the rest. Budgeting subtracts the marker and the closing line before cutting, so both are always
   inside `OWNER_MESSAGE_LIMIT`; a pathological oversized header is itself shortened with `[truncated]` to keep
   that guarantee.
5. **Marker wording** is exactly the contract's example, always plural (`… N more notes …`), and the number 20000
   comes from `OWNER_MESSAGE_LIMIT`, not a literal in the message logic.
6. **Plain text.** Task, branch, paths, code and owner text are copied verbatim; the message is for the principal
   to read, so no HTML escaping or Markdown sanitising is applied here.

## Commands run and results

All from `apps/desktop` on the committed head, one-shot (no watch mode, no dev server):

- `npx tsc --noEmit -p .` — no output, exit 0 (typecheck clean).
- `npx vitest run` — `Test Files 24 passed (24)`, `Tests 233 passed (233)`, exit 0.
- Focused run of the new file: `npx vitest run src/review/notes.test.ts --reporter=verbose` — `Test Files 1 passed
  (1)`, `Tests 10 passed (10)`, exit 0 (all 10 cases listed and green).

The full suite includes W1-A's parser tests and the existing 24 test files; nothing was skipped or failed.

## Limitations

- Truncating a single oversized note cuts the rendered block at a character boundary, which can leave a fence
  unterminated. The result is still plain text, bounded, carries `[truncated]` and keeps the closing line; this is
  a deliberate simplicity choice for a pathological case.
- The pathological "header alone overflows" path shortens the heading with `[truncated]`; the normal case keeps the
  exact required heading text.
- This task is the model only: no component calls `composeNotesMessage` yet (W1-C wires the view and the
  `owner_message` submit).

## Open questions

None. The contract was unambiguous enough to implement directly.
