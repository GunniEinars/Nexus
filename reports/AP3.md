# AP3 — Last Autopilot run card

## What changed and why

- Added `apps/desktop/src/autopilot/LastRunCard.tsx`: exports `LastRunCard({ run }: { run: AutopilotRun | null | undefined })`
  built only against the existing `AutopilotRun` contract in `bridge.ts`.
  - Renders nothing when `run` is null/undefined or `run.active` is true (the app shows active runs itself).
  - For an ended run shows a small read-only card: "Last Autopilot run", "Started <local date and time>",
    "Ended <local date and time>, <end_reason>", "Run limit: <limit>", and
    "The Handback report is on the Handback page."
  - Times are formatted with `toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })`;
    missing, empty or unparseable times show "not recorded".
- Added `apps/desktop/src/autopilot/LastRunCard.test.tsx`: 5 vitest + Testing Library tests covering nothing for
  null/undefined, nothing for an active run, every line for an ended run, "not recorded" for missing times, and no raw
  ISO strings.
- Added `reports/AP3.md`.

## Decisions made alone

- A missing/blank `end_reason` or `limit` is shown as "not recorded", matching the rule for missing times rather than
  rendering an empty fragment or "null".
- An unparseable timestamp string is treated like a missing one ("not recorded") so a raw ISO string can never leak
  into the card.
- No new CSS file was added because the task limits commits to the component, its test and this report; the card uses
  the existing `autopilot-last-run` class name for future styling and plain `<section>`/`<p>` markup.
- The card uses an `<h3>` heading under the Autopilot screen's `<h2>`, with `aria-label="Last Autopilot run"` on the
  section.

## Commands and results

Run in `apps/desktop` on the final head:

- `npx tsc --noEmit` — exit 0, no output (passed).
- `npm test -- src/autopilot` — failed at startup: `EPERM: operation not permitted, rmdir
  ...\node_modules\.vitest-cache`. The worktree's `node_modules/.vitest-cache` is a junction into the main checkout's
  read-only `node_modules`; Vitest 5 tries to clear it at startup. This is an environment limitation, not a test
  failure (same as reported in AP2).
- `$env:NEXUS_VITE_CACHE_DIR="<worktree>\apps\desktop\.tmp-vite-cache"; npm test -- src/autopilot
  --fsModuleCache=false` — 2 test files passed, 15 tests passed, 0 failed, 0 skipped (exit 0). The temporary cache
  directory was removed afterwards. `--fsModuleCache=false` avoids the read-only cache junction;
  `NEXUS_VITE_CACHE_DIR` is the existing config hook (D138) keeping Vite's cache out of `node_modules`.

## Limitations and open questions

- The plain `npm test -- src/autopilot` command fails in this Low-integrity worktree due to the read-only Vitest
  cache junction; it should pass in a checkout with writable `node_modules` or with `--fsModuleCache=false`.
- The card is not mounted on the Autopilot screen (out of scope, the principal wires it).
- `end_reason` is displayed verbatim as the task requires; its wording comes from the server.
