<!-- Delegated mission W1 (principal-authored, NOT an owner mandate; its first line says "owner" in error — corrected by the principal 2026-12-05), recorded verbatim from the stored owner message M-20261205T004353309 (DCC command inbox, received 2026-12-05T00:43:53Z, delivered to the headless principal). Never edit; interpretations go to docs/DECISIONS.md. -->

Mission W1 (owner, via the NEXUS principal session): diff inspector with line-level review notes in the desktop app.

Context: NEXUS desktop, `apps/desktop` (React 19 + TypeScript + Vite; tests `npx vitest run`, types `npx tsc --noEmit -p .`,
both from `apps/desktop`; `node_modules` is linked into every worktree, never run npm install). Read `AGENTS.md`,
`docs/design/SIGNAL_2.md`, `docs/DECISIONS.md` D41 and D50 first. Desktop only: no Python, no Rust, no new npm dependency.

Owner goal: when a worker hands back a task, the owner opens its changes, reads a coloured line-numbered diff, clicks
lines to attach notes, and sends all notes as ONE structured message to the principal, who decides the correction.

Fixed contract (already served by the local API, D41) — `GET /v1/projects/{id}/tasks/{task}/diff` returns JSON
`{task, base, branch, files: [{path, additions: number|null, deletions: number|null}], commits: [{sha, subject}],
patch: string (unified diff, <= 400 kB, untrusted text), truncated: boolean, trust: "untrusted"}`; 404 when the task
has no branch. All patch text is untrusted: render as text only, never as HTML.

Plan it as three worker tasks with these exact write scopes (non-overlapping), in this dependency order:

W1-A (no dependencies) — contract and parser.
  Scope: `apps/desktop/src/review/diff.ts`, `apps/desktop/src/review/diff.test.ts`, `apps/desktop/src/api/types.ts`,
  `apps/desktop/src/api/bridge.ts`.
  - types.ts: add `TaskDiff` matching the JSON above exactly.
  - bridge.ts: `taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null>` on the Bridge interface;
    TauriBridge via the existing private `get` (task id must match /^[A-Za-z0-9_.-]{1,64}$/, else throw; a 404 resolves
    to null); FakeBridge reads `data.diffs?.[`${projectId}:${taskId}`] ?? null`.
  - diff.ts: pure `parseUnifiedDiff(patch: string): DiffFile[]` → files with `oldPath, newPath, status
    (added|deleted|modified|renamed|binary), hunks[{header, oldStart, newStart, lines[{kind: "add"|"del"|"ctx"|"meta",
    text, oldNo: number|null, newNo: number|null}]}]`. Handles multiple files, renames, new/deleted files, binary
    files, "\ No newline at end of file", CRLF, and a truncated final hunk (never throws).
  - Tests: each case above, line-number correctness, and malicious text (e.g. `<img onerror>`) kept as plain strings.

W1-B (depends on W1-A) — notes model.
  Scope: `apps/desktop/src/review/notes.ts`, `apps/desktop/src/review/notes.test.ts`.
  - `ReviewNote = {id, path, side: "new"|"old", line: number, code: string, text: string}`.
  - `composeNotesMessage(task: string, branch: string, head: string|null, notes: ReviewNote[]): string` — Markdown for
    the principal: heading "Owner review notes for task <task> (branch <branch>, head <head|unknown>)", then per file a
    section with each note as "`path:line` (new|old side)", the quoted code line in a fenced block, and the owner's
    text; ends with "Please decide the correction (continue the task, or explain why not)." Deterministic order (path,
    then line). Rejects empty note text. Caps total length at 20000 characters (the owner_message limit) with a clear
    truncation marker.
  - Tests: ordering, escaping of backticks inside code lines (use a fence longer than any backtick run in the line),
    length cap, empty-text rejection.

W1-C (depends on W1-A and W1-B) — the view and integration.
  Scope: `apps/desktop/src/review/DiffView.tsx`, `apps/desktop/src/review/DiffView.css`,
  `apps/desktop/src/review/DiffView.test.tsx`, `apps/desktop/src/views/RunInspector.tsx`,
  `apps/desktop/src/views/RunInspector.test.tsx`, and in `apps/desktop/src/App.tsx` ONLY the single `<RunInspector ... />`
  element (add `submit={submit}`).
  - DiffView props `{bridge, projectId, taskId, submit}` (submit = the App's command submit,
    `(kind, args) => Promise<void>|void`). Loads `taskDiff`; shows branch/base, commits, a file list with +/- counts
    (click to jump), each file collapsible, hunks with old/new line numbers, add/del/ctx colouring via Signal 2 tokens
    (`--emerald-soft`, `--rose-soft`, etc.; no colour literals — test V01 must pass), monospace for code only.
  - Clicking a line number opens an inline note editor under that line; saved notes show inline and in a notes panel
    (edit, delete). "Send N notes to the principal" calls `submit("owner_message", {text: composeNotesMessage(...),
    mode: "message"})` once, then clears the drafts and shows "Sent to the principal — accepted, not yet answered".
  - States: loading, error, "no branch yet" (null), empty diff ("no changes against base"), truncated banner.
  - RunInspector: add a "Changes" tab (keep existing tabs and all existing tests passing) that renders DiffView for the
    run's task_id when present; RunInspector gains an optional `submit` prop that App now passes (no other App.tsx edit).
  - Tests: renders hunks with correct line numbers from a FakeBridge diff; add/edit/delete a note; send produces
    exactly one owner_message with the composed text; untrusted patch text never becomes HTML.

Every task: `npx tsc --noEmit -p .` and `npx vitest run` pass in its worktree; report the exact commands and counts
in the done file `tests` field. Principal: review each diff yourself, run both commands on main after each merge, and
reply to me with the merged commits and final test counts when done.
