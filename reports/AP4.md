# AP4 — budget for an Autopilot run

## What changed

- `apps/desktop/src/autopilot/AutopilotScreen.tsx`
  - Extended `AutopilotPlan` with optional `budgetUsd?: number` and `maxActivations?: number`; both are filled only
    when "The budget is spent" is chosen.
  - When the budget choice is selected, two number fields are shown:
    - **DeepSeek budget (USD)**: min 0.50, max 15.00, step 0.50, default 2.00.
    - **Principal wake-ups**: min 1, max 100, step 1, default 20.
  - Out-of-range or non-numeric values keep "Check before starting" and "Start" disabled and show one plain-English
    reason line. Changing either field clears the preflight check like every other input.
  - The confirmation question for that choice reads:
    `Start Autopilot until $2.00 of DeepSeek or 20 principal wake-ups are used?` (using the entered values, formatted
    to two decimals and as a whole number).
  - The preflight bridge call is unchanged (its existing signature only takes `runUntil` and `hours`; `bridge.ts`
    was not edited).
- `apps/desktop/src/autopilot/AutopilotScreen.test.tsx`
  - Added tests that the two fields appear only for the budget choice with the required defaults/bounds/step, that
    out-of-range values disable Start with a one-line reason, that the confirmation text is correct and `onStart`
    receives both values, and that other choices carry neither budget field.

## Decisions made alone

- Validated the budget by numeric range (0.50–15.00) and the wake-ups as a whole number (1–100); the 0.50 step is
  exposed on the input as specified but values between steps are not rejected because the requirement only asks to
  reject out-of-range values.
- Only one validation reason line is rendered at a time (budget first, then wake-ups) so the reason stays one line.
- The budget block was placed after the existing hours block using existing `autopilot-*` styling conventions; no CSS
  file change was in scope.

## Commands and results (final head)

- `npm test -- src/autopilot --no-fsModuleCache` (in `apps/desktop`): 2 test files passed, 19 tests passed, 0 failed,
  0 skipped, exit code 0.
- `npx tsc --noEmit` (in `apps/desktop`): no output, exit code 0.

## Limitations / notes

- The exact command `npm test -- src/autopilot` failed at Vitest startup before running tests with
  `EPERM: operation not permitted, rmdir .../node_modules/.vitest-cache` (the restricted run cannot clear the
  shared/read-only module cache). Re-running with `--no-fsModuleCache` worked and ran the same tests. No attempt was
  made to modify `node_modules`.
- An attempt to point the Vite cache environment variable at a temporary folder was refused by the NEXUS path guard;
  that line of work was abandoned and no protected location was accessed or worked around.
