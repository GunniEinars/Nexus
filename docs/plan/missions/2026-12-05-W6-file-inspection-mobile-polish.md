Delegated mission W6 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements roadmap WS5 / owner mandate LQC priority 8 and fixes two defects found in the 2026-12-05 visual checkpoint): file and worktree inspection in the desktop, and mobile polish.

Context: NEXUS desktop and mobile web app, `apps/desktop` (React 19 + TypeScript + Vite; tests `npx vitest run`, types
`npx tsc --noEmit -p .`, both from `apps/desktop`; `node_modules` is linked into every worktree, never run npm install).
Read `AGENTS.md`, `docs/design/SIGNAL_2.md` and `docs/DECISIONS.md` D41, D55, D70 first. TypeScript only: no Python,
no Rust, no new npm dependency.

## Fixed contract (already merged; do NOT change)

- `Bridge.taskTree(projectId, taskId, path?, ref?)` returns `TaskTree | null`, and
  `Bridge.taskFile(projectId, taskId, path, ref?)` returns `TaskFile | null` (types in `api/types.ts`).
  - `ref` is `"branch"` (the task's committed work, the default) or `"base"` (before the task).
  - null means a missing task, ref or path.
  - `TaskFile.text` is UNTRUSTED repository content: render as plain text only, never as HTML.
  - Binary files have `text` null; files over 256 KiB have `truncated` true.
  - `TaskTree.note` states that only committed content is shown: display it.
- `FakeBridge` reads `data.trees["<project>:<task>:<ref>:<path>"]` and `data.files[...]` (path "" for the root).

## Plan

Two worker tasks with these exact, non-overlapping write scopes.

### W6A (no dependencies) — Files tab in the run inspector

Scope: `apps/desktop/src/review/FileBrowser.tsx`, `apps/desktop/src/review/FileBrowser.css`,
`apps/desktop/src/review/FileBrowser.test.tsx`, `apps/desktop/src/views/RunInspector.tsx`,
`apps/desktop/src/views/RunInspector.test.tsx`.

- **`FileBrowser {bridge, projectId, taskId}`**:
  - Breadcrumb navigation from the root; directories first.
  - Clicking a file shows it with line numbers in monospace, as text only.
  - Binary: "binary file, N bytes — not shown".
  - Truncated: a banner.
  - A **Before / After** toggle switches `ref` between base and branch. When the file does not exist on the other
    ref (null), say "not present before this task" or "removed by this task".
  - Loading, error and empty states; the `note` is shown.
  - Colours only from Signal 2 tokens (test V01 must pass).
- **RunInspector:** add a "Files" tab next to "Changes" for runs with a `task_id`. Keep all existing tabs and tests
  passing.
- **Tests (FakeBridge):** navigation, file view with correct line numbers, binary, truncated, the before/after
  toggle including the missing-on-base case, and that `<img onerror>` content stays plain text.

### W6B (no dependencies) — mobile polish from the visual checkpoint

Scope: `apps/desktop/src/mobile/ProjectHome.tsx`, `apps/desktop/src/mobile/ProjectHome.test.tsx`,
`apps/desktop/src/mobile/mobile.css`.

1. In the "Workers now" list the task id and branch run together ("Worker PH1ph1-plan-hold-model"). Show the branch
   on its own line (or separated with " · "), muted and monospace.
2. The Goals card's link row renders as raw underlined monospace ("inspect · pause · resume · review"). Make it a
   proper card row matching the other ProjectHome cards: a title, a one-line muted description, and a chevron. The
   whole card is the link to `/app/p/<id>/goals`.

Test both changes. The Signal 2 tokens and V01 test apply.

## Acceptance for the whole mission

- `npx tsc --noEmit -p .` is clean.
- `npx vitest run` passes fully on the integrated main.
- Each task is merged by the normal review lifecycle.
