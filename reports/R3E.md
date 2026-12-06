# R3E — Forward the goal mandate in `goal_create`

## What changed and why

R3C gave `GoalForm` an optional, validated `mandate` on `GoalDraft` (`apps/desktop/src/goals/model.ts`), but
`PrincipalWorkspace.createGoal` builds the `goal_create` args field by field and did not copy it, so a mandate typed
into the form was silently dropped. This follow-up wires the caller; it is the same pattern as R1B → R1F.

- `apps/desktop/src/views/PrincipalWorkspace.tsx` — in `createGoal`, next to the existing `parent` forwarding:
  `if (draft.mandate !== undefined) args.mandate = draft.mandate;`. Nothing else in the function changed. An
  unlinked goal (empty input) yields no `mandate` key at all, because `GoalForm.buildDraft` only sets
  `draft.mandate` when the input is non-empty.
- `apps/desktop/src/views/PrincipalWorkspace.test.tsx` — two tests in the style of the existing parent test:
  1. Entering `PERSIST` sends `goal_create` with `mandate: "PERSIST"` and still sends the follow-up mission;
     leaving the input empty sends `goal_create` without a `mandate` key (D26 legitimate paths).
  2. Entering the invalid `persist` keeps `Create goal` disabled and sends no command (D26 refused path).

No Python change, no new API route, no new command kind, no new dependency; `package.json` and lock files are
untouched. No UI/markup change, so no Signal 2 token work was needed. Untrusted text handling is unchanged.

## Decisions made alone

- Kept the exact guard required by the assignment (`!== undefined`) rather than additionally filtering empty
  strings: `GoalForm.buildDraft` never emits an empty `mandate` and `validateGoalDraft` blocks the empty case, so
  the caller contract is "present only when linked". This keeps `createGoal` behaviour identical to `parent`.
- Put both the legitimate and the empty/omitted assertions in one test (mirroring the existing
  "sends the chosen parent…" test) and kept the refused path as its own test.

## Commands run and results (on this head)

From `apps/desktop`:

- `npx tsc --noEmit` — exit 0.
- `npx vitest run` — exit 0; Test Files 57 passed (57); Tests 699 passed | 1 skipped (700).

`pytest` was not run: this task changes desktop TypeScript only (no Python).

## Limitations / open questions

- The desktop tests assert the command-argument contract; they do not exercise a live supervisor round-trip. The
  supervisor's handling of `mandate` in `goal_create` is covered by its own Python tests, which were not touched or
  re-run here (out of this task's scope).
