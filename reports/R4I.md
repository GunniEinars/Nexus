# R4I — Forward goal limits in `goal_create` (R4H wiring follow-up)

## What changed and why

R4H gave `GoalForm` an optional, validated `limits` object on `GoalDraft` (`apps/desktop/src/goals/model.ts`), but
`PrincipalWorkspace.createGoal` copies draft fields one by one and did not copy `draft.limits`, so limits entered in
the form were silently dropped before `goal_create`. This task wires the caller, the same pattern as R3E for
`mandate` and R1F for `parent`.

- `apps/desktop/src/views/PrincipalWorkspace.tsx` — in `createGoal`, next to the existing `parent` and `mandate`
  forwarding: `if (draft.limits !== undefined) args.limits = draft.limits;`. Nothing else in the function changed.
  `GoalForm.buildDraft` only sets `draft.limits` when at least one limit field is non-empty, so an all-empty form
  never sends `limits` at all.
- `apps/desktop/src/views/PrincipalWorkspace.test.tsx` — two tests in the style of the existing parent/mandate ones
  (D26):
  1. Entering Max continuations `5` and the future deadline `2999-12-31T23:59:59Z` sends `goal_create` with
     `limits` exactly `{max_continuations: 5, deadline_utc: "2999-12-31T23:59:59Z"}` and still sends the follow-up
     mission; with no limit entered, `goal_create` has no `limits` key (never `{}`). Legitimate paths.
  2. Entering the invalid limit `0` keeps `Create goal` disabled and sends no command. Refused path.

No Python change, no API route, no command kind, no dependency. `package.json`, lock files and `models.ts` are
untouched; the backend remains the validation/enforcement authority.

## Decisions made alone

- **Exact guard** required by the assignment (`!== undefined`) rather than additionally checking emptiness: the
  form's `buildLimits` already returns `undefined` for an all-empty form and `validateGoalDraft` blocks invalid
  limits, so the caller contract is "present only when the owner entered a valid limit". This mirrors `parent` and
  `mandate` and keeps `createGoal` uniform.
- **One combined test for forwarded limits and the omitted-key case** (mirroring the existing
  "sends the chosen parent…" / "forwards the entered mandate…" tests), with the refused path as its own test.
- **Fixed far-future deadline** (`2999-12-31T23:59:59Z`) so the "future" validation rule cannot flake as the clock
  advances; the assertion compares the exact string sent, not a parsed instant.
- **No `docs/DECISIONS.md` entry**: this is a caller-wiring fix that changes no behaviour of a documented gate
  (R4H already documented the limits contract), and the write scope for R4I is limited to the two TypeScript files
  and this report. Recorded here instead, following the R3E precedent.

## Commands run and results (on this head)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` → exit 0 (no diagnostics).
- `node node_modules/vitest/vitest.mjs run src/views/PrincipalWorkspace.test.tsx` → exit 0; **Test Files 1 passed
  (1)**, **Tests 26 passed (26)**.
- `node node_modules/vitest/vitest.mjs run` (whole suite) → exit 0; **Test Files 61 passed (61)**, **Tests 788
  passed | 1 skipped (789)**.

`pytest` was not run: this task changes desktop TypeScript only (no Python file changed).

## Limitations / open questions

- The desktop tests assert the `goal_create` argument contract; they do not exercise a live supervisor round-trip.
  The supervisor's handling of `limits` (unknown-key refusal, enforcement) is covered by its own Python tests,
  which were not touched or re-run here (out of scope).
- No new UI; the form and its limit inputs are R4H's. Untrusted text handling and Signal 2 tokens are unchanged.

## Wiring request

None. This task completes the wiring R4H described in its "Wiring request" section.
