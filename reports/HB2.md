# HB2 report — Handback page: Autopilot run and owner's problem reports (D198)

## Changed

- `apps/desktop/src/morning/MorningReportPanel.tsx`
  - Added exported constants `AUTOPILOT_LABEL` ("Autopilot") and `PROBLEM_REPORTS_TITLE` ("Your problem reports")
    and a local time formatter `localReportTime` (local `weekday HH:MM` via `toLocaleString`, same options as
    `LastRunCard.tsx`; unusable dates render as "time not recorded", never the raw ISO string).
  - `ReportBody`: when `report.autopilot` is present (non-null/undefined), renders a line at the top:
    **Autopilot** followed by `autopilot.summary`. Absent or null renders nothing.
  - `ReportBody`: when `report.problems` has entries, renders a "Your problem reports" section listing each
    `text` with its local weekday/time as muted suffix. Absent, null or empty renders nothing.
  - All other sections, states and ordering of existing lists are unchanged. No files outside the allowed scope
    were edited.
- `apps/desktop/src/morning/MorningReportPanel.test.tsx`
  - Added 4 tests under `MorningReportPanel Autopilot run and problem reports`: autopilot line shown at the top
    and before the unattended-time line; absent and null autopilot render nothing; problems listed with local time
    and no raw ISO text or ids; absent/empty problems render no section.

## Decisions made alone

- Used `toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })` for problem times,
  matching the existing `LastRunCard.tsx` convention for local weekday/time labels; locale is the machine default
  as elsewhere in the app.
- Placed the problem reports section after "Sent back or rejected" and before "Usage for this period"; the
  Autopilot line is the first line of the report body, above the unattended-time line as requested.

## Commands and results

Run in `apps/desktop`:

- `npm test -- src/morning` — failed at Vitest startup before any test ran with
  `EPERM: operation not permitted, rmdir ...\apps\desktop\node_modules\.vitest-cache` (the worktree's
  `node_modules` is a junction to the main checkout's read-only directory). Not a code failure.
- `npm test -- src/morning --no-fsModuleCache` — 1 test file passed, 11 tests passed, 0 failed, exit code 0.
  (The harness already sets `NEXUS_VITE_CACHE_DIR` outside `node_modules`.)
- `npx tsc --noEmit` — no errors, exit code 0.

## Limitations

- The literal plain command `npm test -- src/morning` cannot run in this Low-integrity worktree because Vitest
  tries to clear the shared junction `node_modules/.vitest-cache`; it should work on a normally writable checkout.
  The same suite and config ran with `--no-fsModuleCache`.
- No GUI or end-to-end check was run; only unit/component tests and the typecheck.
