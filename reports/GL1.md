# GL1 — "Known limits" in the in-app guide

## Changed

- `apps/desktop/src/guide/GettingStarted.tsx`: added the panel **"Known limits (Dec 2026)"** after the existing panels (at the end of the guide), with the eight requested items in plain words, keeping the specified wording.
- `apps/desktop/src/guide/GettingStarted.test.tsx`: added the new heading to `SECTION_HEADINGS` and added a test that checks every known-limits item is shown.

No other files were changed. No contracts, bridge/types, App wiring or existing styles were touched; the panel uses the existing `Panel` primitive like the other panels.

## Decisions made alone

- Placed the new panel after the last existing panel ("If something looks wrong"), since the assignment says "after the existing panels".
- Kept the item wording verbatim (quotes, punctuation) so the plain-English intent and the requested wording are preserved. The existing plain-words test still passes (no ids, hashes, snake_case or decision numbers).

## Commands and results

Run in `apps/desktop`:

1. `npx tsc --noEmit` — exit code 0, no output (pass).
2. `npm test -- src/guide` — failed at vitest startup with `EPERM: operation not permitted, rmdir ...apps\desktop\node_modules\.vitest-cache`. In this worktree `apps/desktop/node_modules` is a junction to the main checkout's `node_modules`, and its `.vitest-cache` cannot be removed/created from the worktree. No test ran.
3. `npm test -- src/guide --fsModuleCache=false` — passed: 1 test file, 15 tests passed (0 failed, 0 skipped), duration 2.81s.

## Limitations / notes

- The plain command `npm test -- src/guide` currently hits the shared `node_modules/.vitest-cache` junction permission error in this restricted worktree; disabling the fs module cache (`--fsModuleCache=false`) runs the same suite and passes 15/15. This is an environment/junction issue, not a code issue.
