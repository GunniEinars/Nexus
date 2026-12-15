# CC1 — Console controls for the principal

## What changed
- `apps/desktop/src/principal/ConsoleControls.tsx` (new): exports `ConsoleControls({ status, submit })` built
  against the existing `HonestStatus`, `CommandKind` and `Bridge` contracts (no wiring or edits outside scope).
  - Shows **Pause the principal** unless `status.resume?.target === "principal_paused"`, submitting
    `set_activation_allowance { paused: true, reason: "owner paused from the console" }`.
  - Shows **Resume the principal** only when `status.resume?.target === "principal_paused"`, submitting
    `set_activation_allowance { paused: false, reason: "owner resumed from the console" }`.
  - Shows **Stop the current activation** always, enabled only when `status.who.principal` is present and
    `status.state === "working"`, submitting `cancel_principal { reason: "owner stopped it from the console" }`.
    Its confirmation is the required sentence: "The principal stops what it is doing now; nothing is lost and it
    can be woken again."
  - Every action asks for a one-line confirmation (`role="alertdialog"`, Confirm/Cancel) before submitting once;
    cancelling sends nothing. After submit it shows `Done` (or the rejection text flattened to one line) for 5 s.
    A busy ref plus disabled buttons guard against double clicks, and pending timers/feedback are cleaned up on
    unmount.
  - A null `status` shows "This NEXUS cannot show the principal's controls yet." and no buttons.
- `apps/desktop/src/principal/ConsoleControls.test.tsx` (new): 9 vitest + Testing Library tests covering the null
  status notice, pause/resume visibility rules, stop enablement, each confirmation and exact command/args sent
  exactly once, cancel sending nothing, one-line error display, 5 s `Done` lifetime, and the double-click guard.
- `reports/CC1.md` (this report).

## Decisions made alone
- Pause and resume are mutually exclusive views of the same allowance switch (per the visibility rules), so the
  control renders one of them plus Stop rather than all three at once.
- Wording for the Pause/Resume confirmations was not specified; used short plain-English one-liners in the same
  style as the existing panels, and kept all visible text free of raw ids, hashes, state names and decision numbers.
- Confirm button label is "Confirm" inside a dialog whose accessible name names the action.

## Commands and results
- `npx tsc --noEmit` (in `apps/desktop`): no output, exit code 0.
- `npm test -- src/principal` (in `apps/desktop`): failed at startup before running tests with
  `EPERM: operation not permitted, rmdir ...\node_modules\.vitest-cache`. The worktree's
  `node_modules/.vitest-cache` is a read-only junction into the main checkout; Vitest 5 tries to clear it at
  startup. This is an environment limitation (same as reported in AP2/AP3), not a test failure.
- `$env:NEXUS_VITE_CACHE_DIR = "$PWD\.tmp-vite-cache"; npm test -- src/principal --fsModuleCache=false`
  (in `apps/desktop`): `Test Files 7 passed (7)`, `Tests 49 passed (49)`, exit code 0. The temporary cache
  directory under `apps/desktop` was removed afterwards.
- A first attempt to point the Vite cache at the run's separate temp folder was refused by the NEXUS path guard
  (protected location); I did not retry that path or work around it.

## Limitations
- Plain `npm test -- src/principal` still fails in this Low-integrity worktree because of the read-only Vitest
  module cache junction; it should pass in a checkout with writable `node_modules` or with `--fsModuleCache=false`.
- The component is not mounted in `App.tsx` or wired to a bridge by design (the principal mounts and wires).
