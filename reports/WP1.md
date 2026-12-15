# WP1 — "While I'm working" switch

## What changed
- `apps/desktop/src/shell/status/WorkProfileSwitch.tsx`: new `WorkProfileSwitch({ status, submit })` component
  built against the existing `HonestStatus.work_profile` contract (`api/bridge.ts`) and `CommandKind`
  (`api/types.ts`). Nothing outside the assignment's files was touched.
  - Off (`status.work_profile` absent or null): "Hours" selector (1–12, default 8) and an **"I'm working"**
    button. Confirmation shows the exact explanation: "For the next N hours: one worker at a time, and the
    principal stops at 70% of your weekly allowance. It switches back by itself." Confirm submits
    `set_work_profile` with `{ profile: "working", hours: N }`.
  - On: "While you work, until <local time of until_utc>" with `work_profile.describe`, and an
    **"I'm done working"** button. Confirmation submits `set_work_profile` with `{ profile: "away" }`.
  - After submit: "Done" for 5 s or the rejection message flattened to one line for 5 s; timer is cleared on
    unmount. Status `null` shows "This NEXUS cannot switch the work profile yet." with no buttons.
  - Confirmation flows and busy/pending guards follow `principal/ConsoleControls.tsx` (same props signature,
    `alertdialog` pattern, `busyRef` + disabled controls against double clicks, `oneLine` error formatting).
- `apps/desktop/src/shell/status/WorkProfileSwitch.test.tsx`: vitest + Testing Library tests covering off and
  on views, hours choice, both confirmations, exact command/args sent once, cancel sends nothing, error line,
  null status, 5 s feedback window, and double-click guard.

## Decisions made alone
- Used a labelled `<select>` ("Hours", options "1 hour", "2 hours", …, "12 hours") for the 1–12 choice so the
  value is constrained by the control, defaulting to "8 hours".
- Confirmation for "I'm done working" uses plain English: "Switch back to your normal worker limit and allowance
  now?". The assignment specified the confirmation exists but not its exact sentence.
- The working confirmation always says "N hours" (matching the quoted sentence literally, including for N = 1).
- Treated a resolved `submit` promise as success and a rejected promise as error, matching the existing
  `ConsoleControls` convention with the same `submit(kind, args): Promise<unknown>` signature.
- Rendered the local end time with `toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })`; falls back
  to the raw value only if it is not a valid date.

## Commands and results (final head)
- `npm test -- src/shell/status --fsModuleCache=false` (from `apps/desktop`, with
  `NEXUS_VITE_CACHE_DIR` set to a worktree-local temp dir removed afterwards): **2 test files passed, 21 tests
  passed, 0 failed, 0 skipped, 0 errors; exit 0.**
- `npm test -- src/shell --fsModuleCache=false` (same setup): **14 test files passed, 88 tests passed, 0 failed,
  0 skipped, 0 errors; exit 0.**
- `npx tsc --noEmit` (from `apps/desktop`): no output, exit 0.

## Limitations / notes
- A plain `npm test -- src/shell/status` first failed at Vitest startup with
  `EPERM: operation not permitted, rmdir ...\apps\desktop\node_modules\.vitest-cache`: this Low worktree's
  `node_modules` is a junction to the read-only main checkout. I used the repository's existing
  `--fsModuleCache=false` Vitest flag (same workaround documented in other reports and `targeted_gate.py`), which
  changed no source or config. The test command itself otherwise needed no adjustment.
- The component is not mounted anywhere in `App.tsx`; per the assignment the principal does the wiring.
- No source files outside the two component/test files and this report were modified. An existing untracked
  `research-sources/` directory was already present and was left untouched/uncommitted.
