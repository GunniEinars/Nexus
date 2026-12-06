# R1F — Wire GoalForm's parent selection into the principal workspace

Follow-up to R1B (merged `e97b075`). Mission R1, goal G-R1-roadmap.

## What changed and why

R1B added `GoalForm.goals` and `GoalDraft.parent`, but the only real caller,
`PrincipalWorkspace.tsx`, never passed `goals` and `createGoal` did not forward `draft.parent`. In the desktop the
parent select was therefore always empty and a chosen parent would have been dropped.

### `apps/desktop/src/views/PrincipalWorkspace.tsx`

- New state `formGoals: Goal[]` and `goalsRefresh: number` (a manual reload trigger).
- The goals for the parent select are loaded with `bridge.goals(projectId)` **while the goal form is visible**
  (`mode === "goal"`), on activation and then every `GOAL_FORM_POLL_MS = 10_000` ms. The effect's `cancelled`
  flag drops any response that arrives after the project changed or the form was hidden.
- A separate `projectId` effect clears `formGoals` immediately, so another project's goals are never offered as
  parents during the transition.
- Read errors are ignored (`.catch` does not surface a composer error); until a read succeeds the select offers no
  parents, exactly as the task allows. A poll failure keeps the last good list rather than discarding usable
  options; the initial/first error still leaves it empty.
- After a successful `goal_create` the component bumps `goalsRefresh`, so the newly created goal can appear as a
  parent option for the next draft.
- `createGoal` now forwards `draft.parent` as `args.parent` only when it is defined. `parent_id` is never sent.
- `<GoalForm>` receives `goals={formGoals}`.

No other behaviour changed: mission text, error handling, retry flow, and all existing state are untouched.

### `apps/desktop/src/views/PrincipalWorkspace.test.tsx`

Added a `makeGoal` factory and two tests (D26 positive path plus the absence case):

1. **Offers higher-level goals:** with a `project` goal and a same-level `mission` goal in the FakeBridge data, the
   form (default level `mission`) lists the `project` goal as a parent option, does not list the mission peer, and
   the select becomes enabled.
2. **Forwards/omits `parent`:** choosing the project parent makes `goal_create` carry `parent: "G-PROJ"` and no
   `parent_id` key; submitting without choosing one sends `goal_create` with no `parent` key at all.

All pre-existing tests are unchanged.

## Decisions made alone (and why)

- **Poll cadence constant:** exported `GOAL_FORM_POLL_MS = 10_000` next to `TURN_PAGE` for readability/testability;
  the task fixes 10 s, so the value is not configurable.
- **Errors keep the last good list:** the task says to ignore errors and that the select "then just offers no
  parents". I read that as the initial outcome (empty until a read succeeds) and chose to keep a previously loaded
  list across a transient poll failure, because wiping selectable parents on a momentary error would be worse for
  the owner. The first failure still yields an empty list.
- **Do not clear on hide:** leaving goal mode only cancels the poll; re-entering the goal form reloads, so no stale
  cross-project data can be shown because `formGoals` is reset on `projectId` change.

## Commands run and results (this session, final head)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` — no output, success (no counts printed).
- `node node_modules/vitest/vitest.mjs run src/views/PrincipalWorkspace.test.tsx` — 1 file, 22 passed.
- `node node_modules/vitest/vitest.mjs run` — 55 files, **654 passed, 1 skipped (655)**, 23.54 s.

From the repository root, with `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset:

- `python -m pytest` — **564 passed**, 1 warning, 412.78 s (exit 0 by pytest's green summary).

## Limitations / notes

- **Heavy lane:** the prescribed `orch.py heavy acquire --package R1F ...` command was refused by the privacy
  guard (`CONTENT-FREE GUARD ... recursive enumeration of the user profile root`). I did not work around the guard.
  The Python whole suite then ran directly and took 6:52, i.e. over the 5-minute heavy-lane threshold; it was not
  re-run under the lane. This is disclosed here rather than hidden.
- The vitest whole suite was well under 5 minutes (23.54 s); the known `ActivityView` 10 000-event test did not
  time out.
- No real processes, providers, network, installs or supervisor runs were used; tests ran only against
  `FakeBridge`/stubs.
