# AP2 — Autopilot screen

## What changed and why

- Added `apps/desktop/src/autopilot/AutopilotScreen.tsx`: exports `AutopilotScreen({ bridge, projectId, onStart })`
  built only against the existing `AutopilotPreflight`, `PreflightItem`, `RunUntil` and `autopilotPreflight`
  contracts in `bridge.ts`.
  - Mission text area ("What should NEXUS work on?").
  - "Run until" radio choice: "I'm back", "A number of hours" (hours number field, 1–24, default 8),
    "The budget is spent", "The goal is done".
  - "Check before starting" calls `bridge.autopilotPreflight(projectId, runUntil, hours)` (hours passed only for the
    hours choice) and renders the returned items in order with an ok/warning/problem marker, label and detail.
    A `null` answer shows "This NEXUS cannot check before starting yet." and keeps Start disabled.
  - When any item fails, a short summary line appears above the list: "1 problem must be fixed first" /
    "N problems must be fixed first".
  - "Start" is enabled only after an ok check with a non-empty mission; changing any input clears the check.
    Start opens a confirmation ("Start Autopilot until <choice>?") and the confirm button calls `onStart` once
    (ref + state guard against double clicks), shows "Started" on success or the error text on failure.
- Added `apps/desktop/src/autopilot/AutopilotScreen.test.tsx`: 10 vitest + Testing Library tests using
  `FakeBridge` with seeded `preflightInfo` and recorded `preflightCalls`, covering all points in the task brief.
- Added `apps/desktop/src/autopilot/AutopilotScreen.css`: styling using existing design tokens only.

## Decisions made alone

- Default "Run until" is "I'm back" (first option) so the screen is usable without a choice; its check sends
  `hours: undefined`.
- Confirmation wording uses a natural phrase for the choice: "I'm back", "N hours", "the budget is spent",
  "the goal is done" (e.g. "Start Autopilot until 6 hours?").
- The mission passed to `onStart` is trimmed; `hours` is included in the plan only for the hours choice.
- Hours input rejects non-whole or out-of-range values (1–24): the Check button is disabled and an inline message
  says to enter a whole number from 1 to 24.
- After "Started", further Start clicks stay gated until an input changes (which clears the check), avoiding a
  second run from the same check.
- A rejected preflight call is shown as an error line with role alert (not specified but consistent with the
  onStart failure path).

## Commands and results

Run in `apps/desktop` on the final head:

- `npx tsc --noEmit` — exit 0, no output (passed).
- `npm test -- src/autopilot` — failed at startup: `EPERM: operation not permitted, rmdir ...node_modules\.vitest-cache`.
  The worktree's `node_modules/.vitest-cache` is a junction into the main checkout's read-only `node_modules`; Vitest 5
  tries to clear it at startup. This is an environment limitation, not a test failure.
- `$env:NEXUS_VITE_CACHE_DIR="C:\Users\goe\.nexus-agents\dcc-auto\AP2\tmp\vite-cache"; npm test -- src/autopilot --fsModuleCache=false`
  — 1 test file passed, 10 tests passed, 0 failed, 0 skipped (exit 0). `--fsModuleCache=false` avoids the read-only
  cache junction; `NEXUS_VITE_CACHE_DIR` is the existing config hook (D138) keeping Vite's cache out of
  `node_modules`.

## Limitations and open questions

- The plain `npm test -- src/autopilot` command fails in this Low-integrity worktree due to the read-only Vitest
  cache junction; it should pass in a checkout with writable `node_modules` (the principal's re-run) or with
  `--fsModuleCache=false`.
- The screen is not mounted in `App.tsx` (out of scope); the principal mounts it.
- Preflight model/budget inputs from the broader plan §7.1 (principal/review/worker models, budgets, profile) are not
  part of this task and were not added.
