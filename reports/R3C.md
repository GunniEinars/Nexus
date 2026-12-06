# R3C — Goal fields in the desktop (GL3 completion, display side)

## Scope delivered

- `apps/desktop/src/goals/model.ts`
  - `MANDATE_RE = /^[A-Z][A-Z0-9-]{0,31}$/` (exactly the backend pattern from
    `src/command_center/commands.py`).
  - `isValidMandate(value)` and `MANDATE_ERROR`; `GoalDraft.mandate?: string`; `validateGoalDraft` now refuses an
    invalid mandate and accepts an absent one.
  - `specFields(goal)` plus `MAX_SPEC_VALUE = 300`: the linked `spec.mandate` first as label `Mandate`, then every
    other spec key in sorted order as `key -> value`. Non-string values become bounded JSON text; string values stay
    plain text. An absent, empty, non-object or array spec returns `[]`.
- `apps/desktop/src/goals/GoalInspector.tsx` + `GoalInspector.css`
  - Renders the spec as a `<dl className="gi-spec">` under the goal meta. The mandate value uses the existing
    monospace class; all values are React text only (no HTML, no links). Nothing extra is rendered for an empty spec.
  - New CSS uses Signal 2 tokens only (`--s-1`, `--s-3`, `--t-micro`, `--t-small`, `--fg`, `--fg-faint`, `--rose`).
- `apps/desktop/src/goals/GoalForm.tsx`
  - Optional “Mandate (optional)” input (`aria-label="Mandate"`), validated client-side with `isValidMandate`.
  - An invalid value shows an inline error beside the field and blocks submit through `validateGoalDraft`.
  - Empty means “not linked”: `buildDraft` omits the `mandate` key entirely. A valid value is placed in the draft as
    `mandate`. Existing `parent` handling and all other fields are unchanged.
  - Success reset also clears the mandate input.

Tests added in `model.test.ts`, `GoalInspector.test.tsx`, and `GoalForm.test.tsx` (see below).

## Decisions made alone

1. **No trimming of the mandate value.** The requirement says “validated client-side with exactly
   `^[A-Z][A-Z0-9-]{0,31}$`” and lists “spaces” as invalid. I therefore validate the raw input, not a trimmed
   one: ` PERSIST` / `PERSIST ` are refused; only the empty string means “not linked”.
2. **Mandate first, other keys sorted.** `specFields` puts `mandate` first (label `Mandate`) and sorts the remaining
   keys alphabetically so repeated renders are deterministic regardless of object insertion order.
3. **Bound non-string JSON only.** String values render unchanged as plain text; non-string values are
   `JSON.stringify`-ed (falling back to `String`) and truncated to 300 code points, as the requirement asks.
4. **One inline mandate error, not two.** The mandate message is rendered beside the input and filtered out of the
   general error list; `errors.length` still disables submit, so the check is not weakened.

## Integration limitation / follow-up (outside write scope)

`GoalForm` now carries `mandate` in the `GoalDraft` it passes to `onSubmit`. The current caller
`apps/desktop/src/views/PrincipalWorkspace.tsx` (`createGoal`) builds `goal_create` args field by field and does not
yet copy `draft.mandate`; that file is outside this task's write scope, so I did not edit it. Until that one-line
forward (`if (draft.mandate !== undefined) args.mandate = draft.mandate;`) is made, the form validates and reports the
mandate correctly but the live `goal_create` command will not include it. This is recorded here as the required
follow-up for integration.

## Commands run (final content)

From `apps/desktop`:

- `npx tsc --noEmit` — exit 0, no output.
- `npx vitest run` — whole suite: 56 test files passed; 688 tests passed, 1 skipped (689 total); no failures.
- Intermediate check while developing (before the final CSS-token tweak): `npx vitest run src/goals` — 5 files,
  86 tests passed.

Python was not changed, so `pytest` was not run and is not required for this task.

## Limitations

- The end-to-end `goal_create` forwarding described above is not in this worktree's write scope.
- No backend/API/gateway files were touched; the desktop consumes `Goal.spec` (already typed as
  `Record<string, unknown>`) from the existing `Bridge`.
