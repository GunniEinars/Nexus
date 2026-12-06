# T9B — Phone: pairing guidance after redeem

## Files changed

- `apps/desktop/src/mobile/PairScreen.tsx`
- `apps/desktop/src/mobile/PairScreen.test.tsx`
- `reports/T9B.md` (this report)

No other files were touched. No Python, `src-tauri`, `client.ts`, `docs/security/` or CSS changes.

## What changed and why

Mission T9 (delegated mission text `docs/plan/missions/2026-12-06-T9-pairing-confirmation-ui.md`,
commit `6b50405`; DECISIONS D84). After a successful redeem the phone shows the device-bound confirmation
code and tells the owner how to compare and confirm it.

In the pending branch of `PairScreen`, directly under the large `.mt-pair-code` code block, I added a
`.mt-note` paragraph with the exact required guidance (only the command is a `<code>` element):

> Ask the workstation owner to confirm this code in NEXUS (Connections → Mobile devices) or with
> `dcc remote pending`. The code belongs to this phone only.

The code stays in the existing prominent `.mt-pair-code` element (`aria-label="Confirmation code"`).
The waiting spinner, the 3 s `checkConfirmed()` polling, `onPaired`, error handling, the persistence
warning and `client.ts` are unchanged.

### Decision made alone: kept the existing "Confirm this code on your workstation:" line

The task allowed replacing or keeping the existing line as long as two contradictory instructions are not
shown. I kept it for two reasons:

1. The existing `PairScreen.test.tsx` asserts `getByText(/Confirm this code on your workstation/i)` inside
   the polling/`onPaired` test. The task requires existing tests to stay unchanged, so removing the line
   would have forced editing an existing assertion.
2. It is not contradictory with the new guidance: both say the owner confirms on the workstation; the new
   paragraph adds the concrete places (NEXUS → Connections → Mobile devices, or `dcc remote pending`) and
   the device-binding reminder. They reinforce each other rather than give conflicting instructions.

## Tests added (`apps/desktop/src/mobile/PairScreen.test.tsx`)

- `shows the confirmation code and the pairing guidance after a successful redeem` — redeems, then asserts
  the code is shown, that `dcc remote pending` is inside a `CODE` element, and that the paragraph containing
  it has the exact full guidance string. This is the D26 legitimate-path test for the new content.
- `does not show the pairing guidance before pairing` — asserts neither `dcc remote pending` nor the
  "code belongs to this phone only" sentence is rendered before a redeem.

All pre-existing tests remain unchanged and pass (polling, `onPaired` exactly once, errors, prefill,
persistence warning, touch target).

## Commands run and results (this session, final head)

Working directory for the desktop commands: `apps/desktop`.

1. `node node_modules/typescript/bin/tsc --noEmit -p .`
   - Result: exit code 0, no output (no type errors).
2. `node node_modules/vitest/vitest.mjs run`
   - Result: exit code 0.
   - `Test Files  53 passed (53)`
   - `Tests  618 passed | 1 skipped (619)`
   - `Duration  63.29s` (measured wall time 70 s, well under 5 minutes).
3. `node node_modules/vitest/vitest.mjs run src/mobile/PairScreen.test.tsx`
   - Result: exit code 0.
   - `Test Files  1 passed (1)`
   - `Tests  9 passed (9)`
   - `Duration  1.46s`

The known `ActivityView` 10 000-event timeout mentioned in the brief did not occur; the whole suite passed
in one run, so no re-run of that test alone was needed.

## Heavy lane note

I attempted to acquire the shared heavy lane before the full suite with the prescribed
`orch.py heavy acquire --package T9B ...` command, but the privacy guard refused the call ("recursive
enumeration of the user profile root"). Per the rules I did not work around the guard. The heavy lane is
only required for suites over 5 minutes; the full suite completed in ~63 s, so the lane was not needed.

## Limitations

- No CSS work: the guidance reuses the existing `.mt-note` class and a `var(--s-3)` inline margin, both in
  line with the existing screen. Visual layout of the new paragraph was not exercised in this session
  (mobile CSS is out of scope).
- Verification is at the unit level (jsdom/Vitest) and type level (tsc); no on-device or Tauri run was made.
