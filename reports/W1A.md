# W1A — Diff contract, bridge method and unified-diff parser

Mission W1, task W1-A. Desktop only: typed access to a task's diff (D41) and a pure parser from unified patch
text to files, hunks and numbered lines. No UI in this task.

## Files changed

- `apps/desktop/src/api/types.ts` — added `TaskDiff`, matching the JSON served by
  `src/command_center/api.py::task_diff` (task, base, branch, numstat files with nullable additions/deletions,
  commits, patch ≤ 400 kB, truncated, `trust: "untrusted"`).
- `apps/desktop/src/api/bridge.ts`
  - `Bridge.taskDiff(projectId, taskId): Promise<TaskDiff | null>`.
  - `TauriBridge.taskDiff`: validates the task id against `/^[A-Za-z0-9_.-]{1,64}$/` **before any call**
    (throws `Error("invalid task id: <id>")`), validates the project id with the existing `assertProjectId`,
    then calls the private `get` at `/v1/projects/<pid>/tasks/<encodeURIComponent(tid)>/diff`.
  - `FakeBridge`: optional `diffs?: Record<string, TaskDiff>` in its data and
    `this.data.diffs?.[\`${projectId}:${taskId}\`] ?? null`.
- `apps/desktop/src/review/diff.ts` (new) — `DiffLineKind`, `DiffLine`, `DiffHunk`, `DiffFileStatus`, `DiffFile`
  and `parseUnifiedDiff(patch): DiffFile[]`, pure and never throwing.
- `apps/desktop/src/review/diff.test.ts` (new) — parser and bridge tests.
- `reports/W1A.md` (this file).

No Python, Rust, `package.json`/`package-lock.json` or new npm dependency was touched.

## Decisions made alone

1. **404 mapping.** `api_get` (`src-tauri/src/main.rs`) rejects with the plain string `HTTP <code>: <body>`, so
   `TauriBridge.taskDiff` extracts a message from a string, `Error`, or any value and resolves `null` only when it
   starts with `HTTP 404:`. Every other rejection is rethrown unchanged. The colon makes the match exact enough
   that `HTTP 4040:` cannot be mistaken for a missing task.
2. **Validation order.** The task id is checked first, then the project id, so an invalid task id never reaches
   `invoke`. `Bridge`'s existing members and their tests are untouched.
3. **No-newline marker text.** `\ No newline at end of file` becomes `{ kind: "meta", oldNo: null, newNo: null }`
   with text `No newline at end of file` (the `\ ` marker is removed). It does not advance either counter.
4. **Hunk body length.** The header's old/new counts are tracked per side (`oldRemaining`/`newRemaining`); a
   context line decrements both, an add only new, a del only old. One shared counter would have over-counted
   context lines. A truncated hunk simply ends when input ends (or at the next `@@`/`diff --git`), returning what
   was parsed.
5. **Status precedence.** `binary` > `added` (new-file mode or `oldPath === null`) > `deleted` (deleted-file mode
   or `newPath === null`) > `renamed` > `modified`. A mode-only change falls through to `modified`. `copy from/to`
   is treated as `renamed`; binary new/deleted files are detected from `/dev/null` in the
   `Binary files ... and ... differ` line because binary patches carry no `---`/`+++` lines.
6. **CRLF.** Each input line drops exactly one trailing `\r`; carriage returns elsewhere in the line are kept, and
   line text is never `HTML`-escaped because the view renders strings as React text.
7. **Garbage tolerance.** Non-string/empty input and text before the first file return `[]`; a `@@` header that
   does not match the grammar yields an empty best-effort hunk rather than a throw. Base85 payload lines after
   `GIT binary patch` are skipped until the next `diff --git`, so a data line that happens to begin with `---`
   cannot open a phantom file.

## Commands and results (run from `apps/desktop` on the final head)

- `npx tsc --noEmit -p .` — passed (no diagnostics, exit code 0).
- `npx vitest run` — `23` test files passed, `223` tests passed, `0` failed, `0` skipped, `0` errors,
  exit code 0 (duration 46.83 s).

The `223` includes the new parser and bridge cases: multiple files, rename with and without content, new,
deleted, binary (`Binary files` and `GIT binary patch`), mode-only, no-newline marker, CRLF with embedded `\r`,
truncated hunk, empty input, header without counts, exact old/new numbering across two hunks, verbatim malicious
text, plus FakeBridge configured/missing diffs, invalid task ids (`../x`, `a b`, 65 chars) without `invoke`, the
exact path for a valid id, 404 → null, other errors rethrown and an invalid project id.

## Limitations / follow-ups

- No UI consumes the parser yet; that belongs to later W1 tasks.
- The parser is deliberately best-effort for malformed input (e.g. `--- ` inside a truncated hunk can only be
  distinguished by the per-side counts, which a truncated patch may not satisfy). It never throws or loops.
- `git diff` may emit quoted paths with escapes beyond the simple `\\(.)` unquoting used here; paths that git
  quotes for unusual characters are handled best-effort.
