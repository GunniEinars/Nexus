# R6A — The terminal follows emergency stop (D90)

Worktree `wt-r6a-terminal-estop`, branch `r6a-terminal-estop`, from `main`. Desktop only; no Python, Rust, API,
dependency or protected-file changes.

## What changed

- `apps/desktop/src/terminal/bridge.ts`
  - `TerminalBridge` gains `closeProject(projectId, profile): Promise<number>`.
  - `TauriTerminalBridge.closeProject` invokes `terminal_close_project` with exactly `{ projectId, profile }`.
  - `FakeTerminalBridge.closeProject` records the call in `closeProjectCalls`, ends only the fake sessions whose
    `project_id` and `profile` match, emits one `closed` event per ended session (the same event the Rust side emits
    when it closes a session), and returns the number of matching sessions. Owner sessions and other projects are
    untouched.
- `apps/desktop/src/components/OwnerControls.tsx`
  - `useCommands.submit` now resolves with `CommandState | "error" | null` (`null` when no project, `"error"` when
    `bridge.command` throws) while still updating the tracked list exactly as before.
  - `OwnerControls` accepts an optional `terminal?: TerminalBridge`. On Confirm, `submit` is awaited. Only an
    **accepted** `emergency_stop` (`accepted`, `executing`, `succeeded` — anything not `rejected`/`failed`/`error`/
    `null`/not submitted) calls `terminal.closeProject(projectId, "task-low")`. Plain Stop never closes terminals;
    `owner` sessions are never closed.
  - `N > 0` renders `1 task sandbox terminal closed` / `N task sandbox terminals closed` as a `role="status"` notice
    (`muted small`) in the controls area, expiring after 6 s. `N = 0` renders nothing.
  - A close failure renders `Could not close task sandbox terminals: <message>` as a separate `role="alert"`
    (`error small`) and does not touch the tracked stop command.
- `apps/desktop/src/App.tsx` — exactly one change: `<OwnerControls … terminal={terminalBridge} />`.
- Tests: new `apps/desktop/src/components/OwnerControls.test.tsx` (8 tests), new
  `apps/desktop/src/terminal/bridge.test.ts` (3 tests), one new test in
  `apps/desktop/src/terminal/TerminalView.test.tsx`, plus a timing hardening of the existing survivor-list test
  (see decisions).

## Decisions made alone

1. **Fake close semantics mirror Rust.** `close_where` in `terminal.rs` filters by project/profile and `close()` emits
   `exit`/`closed`; the fake ends matching sessions, counts them and emits `closed`. `TerminalView` therefore shows
   ended sessions through its existing event handler; no view change or polling was added (requirement 6).
2. **`submit` typing without touching out-of-scope callers.** Existing components (`TeamBuilder`, `RunInspector`,
   `PrincipalWorkspace`, `VisualView`, `ContextPanel`, `ExecutionControl`, `GoalInspector`, `DiffView`) type `submit`
   as `Promise<void> | void`, and they are outside this task's write scope. A plain `Promise<CommandOutcome>` return
   is not assignable to them, so `useCommands` exposes `SubmitCommand` — two call signatures, `void` first and
   `Promise<CommandOutcome>` second. Fire-and-forget callers keep compiling, and `OwnerControls` declares its prop as
   `void | Promise<CommandOutcome>` so it can await the receipt state. `tsc` confirms both directions.
3. **Accepted-state predicate is positive-string based.** `stopAccepted` accepts any string state except `rejected`,
   `failed`, `error`; `null`/`void` (never submitted) rejects. `CommandState` has no `running`; `executing` and
   `succeeded` are covered and `succeeded` has its own test.
4. **Notices reuse existing classes.** `role="status"` uses `muted small`, the error uses `error small`; both are
   existing token-based classes, so no raw colour/font size and no CSS file change (which is out of scope).
5. **Hardened one pre-existing flaky assertion.** The first whole-suite run failed once at
   `TerminalView.test.tsx:341` (`getAllByRole("tab")` checked immediately after `listCalls === 1`, before the list
   promise's state update). It passed alone and on every later whole-suite run. I changed that assertion to
   `await waitFor(...)`, which only removes the race in the test; no production behaviour changed. This is in the
   allowed `terminal/**` test scope and is disclosed here.

## Commands and results (this session, final head)

Run from `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` → `exit=0`.
- `node node_modules/vitest/vitest.mjs run src/components/OwnerControls.test.tsx src/terminal/bridge.test.ts
  src/terminal/TerminalView.test.tsx` → `Test Files 3 passed (3)`, `Tests 30 passed (30)`, exit 0.
- `node node_modules/vitest/vitest.mjs run` → `Test Files 64 passed (64)`, `Tests 828 passed | 1 skipped (829)`,
  exit 0.

Earlier in the session the first whole-suite run reported `1 failed | 63 passed`, `1 failed | 827 passed | 1 skipped`
at the line described in decision 5; after the test-only hardening the final run above is green.

### New tests

`apps/desktop/src/components/OwnerControls.test.tsx`
1. emergency stop closes task-low sessions of the project once; owner and other-project sessions remain running;
   notice "1 task sandbox terminal closed".
2. two matching sessions show "2 task sandbox terminals closed".
3. zero matching sessions closeProject is still called once but no status notice is shown.
4. `succeeded` receipt is accepted and closes.
5. API `rejected` → closeProject not called.
6. submitting throws → closeProject not called.
7. plain Stop → closeProject not called.
8. closeProject throws → `role="alert"` shows the message and the stop is still tracked as accepted.

`apps/desktop/src/terminal/bridge.test.ts`
1. `TauriTerminalBridge.closeProject` invokes `terminal_close_project` with exactly `{ projectId, profile }` and
   returns the count.
2. `FakeTerminalBridge.closeProject` ends only project+profile matches, leaves owner/other-project sessions running,
   counts and emits `closed`.
3. no match returns 0 and records the call.

`apps/desktop/src/terminal/TerminalView.test.tsx`
1. a task-low session shows as ended after `closeProject`, via the delivered `closed` event (no polling).

## Limitations / handed back

- Verified with mocks only: the real ConPTY/Tauri command and the native qualification (D90 "qualification is
  native") were not run here; the backend command was verified by the principal to exist and was read only.
- No visual acceptance screenshot was produced for the new notice/alert (desktop review is the principal's).
- The flaky survivor-list assertion was pre-existing; I hardened only the one observed line, not the whole file.
