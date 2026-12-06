# R4H — Goal budgets and limits in the desktop (GL6 remainder)

## What changed and why

Mission R4 task H: surface a goal's budget/limits and any reported consumption in the desktop inspector, and let the
goal-creation form submit optional validated limits through `GoalDraft.limits`. The backend remains the authority;
nothing here enforces a limit or completes a goal.

### `apps/desktop/src/goals/model.ts`
- Added `LIMIT_KEYS`, mirroring `src/command_center/commands.py` exactly: `max_continuations`, `max_activations`,
  `max_worker_runs`, `max_tokens`, `max_wall_hours`, `deadline_utc`, `max_correction_cycles`; plus `LimitKey`,
  `LIMIT_LABELS`, `GoalLimits`, `MAX_LIMIT_INTEGER = 1_000_000` and `MAX_WALL_HOURS = 8760`.
- Added `GoalDraft.limits?: GoalLimits`; the form sets it only when at least one limit field is non-empty.
- Added `validateLimits(limits, now = new Date())`:
  - absent/empty is valid;
  - unknown keys are refused (`unknown limit '<key>'`), matching the server's refusal;
  - integer limits must be positive integers `<= 1,000,000`;
  - `max_wall_hours` must be a positive finite number `<= 8760` (fractions allowed);
  - `deadline_utc` must be an exact ISO-8601 UTC timestamp (`...Z`, optional fractional second) that denotes a real
    calendar instant and is strictly in the future. A component-level check rejects impossible dates such as
    `2026-02-30` that `Date.parse` would silently roll over.
  - `validateGoalDraft` now appends these errors, so the form blocks submission on the same rules.
- Added `GoalUsage` / `GoalWithUsage` local optional types for fields the API does not currently send
  (`continuations_used`, `continuation_cooldown_s`, `no_progress_limit`, `no_progress_streak`,
  `next_eligible_utc`). `api/types.ts` is untouched.
- Added display helpers: `limitFields(goal)` (present limits as labelled text in canonical order; unknown stored keys
  follow sorted, defensively) and `usageFields(goal)` (all five consumption rows with `null` when not reported).
  Both bound every value to `MAX_SPEC_VALUE` (300 code points), including strings; `0` and `false` are present
  values. Values are display text only and never parsed into numbers.

### `apps/desktop/src/goals/GoalInspector.tsx` / `.css`
- Added a `Budget` section inside each goal: heading "Budget and limits", each present limit as `<dt>label</dt>` /
  `<dd>value</dd>` rows (`data-limit-key` hook), "No limits set" when empty, then a consumption list
  (`data-usage-key` hook) where a missing value reads exactly "not reported by the API".
- All values are React text, no HTML/links; Signal 2 tokens only in the new CSS.

### `apps/desktop/src/goals/GoalForm.tsx` / `.css`
- Added optional "Budget and limits" fields for all seven `LIMIT_KEYS`: six numeric inputs plus a UTC deadline text
  input with an ISO hint. Empty fields are trimmed and omitted; an all-empty form omits the `limits` key entirely.
- Invalid limits disable "Create goal" and appear in the existing error list; the pristine-form suppression now also
  considers the limit inputs, so typing only a limit still shows the other required-field errors.
- Successful submit resets every limit field.
- Native input bounds (`min`/`max`/`step`) are hints only; `validateLimits` is the authority. `max_wall_hours` has no
  lower `min` attribute so fractional positive hours are not blocked natively.

### Tests
- `model.test.ts`: exact `LIMIT_KEYS` mirror, every valid limit, absent/empty limits, each invalid integer class,
  wall-hours bounds, bad/local/impossible/past deadlines, unknown key and non-object refusal, draft integration,
  display ordering/labels, unknown stored keys, bounded/untrusted text, usage present/absent/zero/false.
- `GoalInspector.test.tsx`: limits shown, consumption shown when present, "not reported by the API" when absent, no
  limits text, and untrusted values as bounded text with no HTML.
- `GoalForm.test.tsx`: each numeric field valid and invalid (non-integer, zero, negative, too large), wall-hours
  valid/invalid, deadline valid/bad/local/impossible/past, exactly-entered keys, empty omission, all-empty no
  `limits` key, blocked submit, reset after success.

## Decisions made alone
- **Canonical order** for `LIMIT_KEYS` follows the order given in the assignment facts; the backend uses a set, so
  order has no contract meaning. Display uses this order.
- **Deadline strictness**: require uppercase `Z` and a real calendar timestamp, because a "UTC timestamp" with a local
  time or a rolled-over date is not an unambiguous future instant. Strictly future means equal to `now` is refused.
- **Consumption display**: show all five labelled rows and state "not reported by the API" per missing field. This
  is more informative than hiding the block and still never invents a number. `0` is displayed, not treated as
  absent.
- **Unknown stored limit keys**: displayed after known keys rather than hidden, labelled with the raw key, since the
  inspector is read-only; the server still refuses unknown keys on create.
- **Bounding**: budget strings are truncated to `MAX_SPEC_VALUE` (300 code points), unlike `specFields` which leaves
  strings whole, because the requirement explicitly says untrusted values are bounded.
- **Validation messages** are desktop-authored human text; exact backend wording is not part of the API contract.

## Commands and results (final head)
From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` → exit 0 (no diagnostics).
- `node node_modules/vitest/vitest.mjs run` → exit 0; **Test Files 60 passed (60)**, **Tests 769 passed | 1 skipped
  (770)**.

An earlier targeted run of the three goals test files reported 3 files / 107 tests passed; the whole-suite run above
is the final-head receipt.

## Wiring request (principal, outside this task's scope)
`apps/desktop/src/views/PrincipalWorkspace.tsx` `createGoal` forwards draft fields one by one and does not forward
limits. It needs, next to the existing `mandate` line:

```ts
if (draft.limits !== undefined) args.limits = draft.limits;
```

Without that line the form validates and returns `GoalDraft.limits`, but `goal_create` never receives it. This file
was not edited (outside the write scope).

## Limitations / open questions
- The API currently reports neither limits consumption nor the cooldown/no-progress configuration. The inspector
  therefore shows "not reported by the API" for all five consumption rows until the supervisor/API adds those
  optional fields; no client-side derivation is attempted.
- No server-side changes were made, so unknown-key refusal and limit enforcement remain those of
  `commands.py`/the supervisor. The desktop validation is intentionally stricter (bounded values, strict deadline).
- No Python tests were run because no Python file changed. No dependencies were added or changed.
