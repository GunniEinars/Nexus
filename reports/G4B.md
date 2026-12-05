# G4B — Goal inspector and goal creation form

Task: mission G4, task 2 of 4 (DECISIONS D53, D60). Worktree `wt-g4b-goal-inspector`, branch
`g4b-goal-inspector`, based on `main` after G4A (97b5388).

## Files changed

- `apps/desktop/src/goals/GoalInspector.tsx` (new) — named export `GoalInspector`.
- `apps/desktop/src/goals/GoalInspector.css` (new) — `gi-` inspector styles and `gf-` form styles, imported by
  both components.
- `apps/desktop/src/goals/GoalInspector.test.tsx` (new).
- `apps/desktop/src/goals/GoalForm.tsx` (new) — named export `GoalForm`.
- `apps/desktop/src/goals/GoalForm.test.tsx` (new).
- `reports/G4B.md` (this report).

No other file was edited. G4A's `model.ts`, the contract (`api/types.ts`, `api/bridge.ts`), Python, Rust,
`package.json` and the test/token infrastructure are untouched.

## What the components do

`GoalInspector` loads `bridge.goals(projectId)` and polls every 5 s (interval cleared on unmount and project
change). It covers no project, loading, error (`role="alert"` + Retry), `schema === "pre-v4"` (the exact message and
no actionable element), empty, and the goal tree from `goalTree`. Each goal shows its title, id, level, a
`stateTone`-based badge, `progressText`, priority, blocked reason (when blocked), `depends_on`, and collapsible
children. Criteria show kind, plain-words spec, state badge, `evaluated_utc`, and supervisor evidence; evidence for
each known kind lists the required fields, extra keys fall back to a plain key/value list, and `verify_command`
`output_tail` is inside a collapsed `<details>` labelled "Output (untrusted output)" and rendered as `<pre>` text.
`evidence: null` says "No evidence yet". Everything is React text; no HTML injection path exists.

`owner_review` criteria that are not satisfied on a non-terminal goal offer Accept/Reject with an optional note.
Non-terminal goals offer Pause (optional reason), Resume for paused/blocked goals, Cancel through a
`role="dialog"` confirmation (only Confirm cancel sends), and an Edit toggle. Edit is prefilled with title, outcome
and integer priority and sends `goal_edit` with the goal's `version` and only changed, valid fields. Every submit
shows the per-goal line "Accepted by NEXUS — waiting for the supervisor" until the next poll shows a change to
version/state/updated_utc or 30 s pass. A rejected submit shows its message in a `role="alert"` and keeps the
inputs. A synchronous ref guard makes a click burst produce exactly one command. There is no complete/mark-done
control.

`GoalForm` is a pure form: title, outcome, level (default `mission`), optional priority, and an add/remove criteria
builder for `task_merged` (task select), `artifact` (path + optional sha256), `verify_command` (name with the
allow-list hint) and `owner_review` (question). `validateGoalDraft` errors are listed, Submit ("Create goal") is
disabled while errors exist or `busy`, and it calls `onSubmit(draft)` once with a clean `GoalDraft` (optional
`priority`/`sha256` omitted when blank). It resets after a successful submit and keeps its input when the callback
throws. It generates no id and sends no command.

## Decisions made alone (and why)

- **Pause reason is an always-visible optional field next to Pause.** The spec requires a dialog only for Cancel;
  a second confirm step for Pause would be extra friction. The reason is trimmed and omitted when empty.
- **One global in-flight guard.** `GoalInspector` serialises all goal commands with a ref, so a burst (even on
  different buttons) cannot produce two submissions. This satisfies the one-call requirement and keeps the pending
  bookkeeping unambiguous.
- **Pending marks are snapshots.** Each successful submit records the goal's `version`/`state`/`updated_utc`; the
  next successful poll clears the line when any differ, and a 30 s timeout clears it otherwise.
- **`tasks` is used for `task_merged` context.** The inspector shows the current snapshot state (or "unknown") of
  the task named by a `task_merged` criterion. This gives G4C's `tasks` prop a truthful purpose without changing
  the criterion contract.
- **Missing data reads "unknown".** `evaluated_utc` null/empty, unknown task state, absent evidence keys and a
  missing blocked reason all render "unknown" rather than a guess; `evidence: null` stays "No evidence yet".
- **The form starts with zero criteria rows.** The builder is explicit about adding evidence; an empty form is
  therefore correctly disabled by `validateGoalDraft`. New rows default to `task_merged`, and every per-row input
  has a numbered accessible name (`Criterion 1 path`, …) so multiple rows remain distinguishable.
- **Defensive arrays.** `info.goals` and `goal.criteria` are guarded with `Array.isArray`, so malformed store data
  degrades to empty instead of crashing the inspector.

## Commands and results (all run in this session, from `apps/desktop`)

1. `node node_modules/typescript/bin/tsc --noEmit -p .` — clean, no output, exit 0.
2. `node node_modules/vitest/vitest.mjs run src/goals/GoalInspector.test.tsx src/goals/GoalForm.test.tsx` —
   `Test Files 2 passed (2)`, `Tests 25 passed (25)`, exit 0.
3. `node node_modules/vitest/vitest.mjs run` — `Test Files 42 passed (42)`,
   `Tests 440 passed | 1 skipped (441)`, exit 0.

Honest note on flakiness: an intermediate full-suite run had two pre-existing performance tests
(`ActivityView` "10 000 events", `RunInspector` "pages until all events") hit the 5 s per-test timeout under
parallel jsdom load; both files passed alone (`34 passed`). The final full-suite runs above were green with the
same source, and the new goal tests were not involved.

## Limitations / open questions

- G4C's embedding and its exact call sites were not exercised here; the props are kept exactly as specified and
  the components are tested directly.
- Confirmation tiers (`confirmed: true` for remote standard commands, 403 for restricted ones) belong to the
  caller/gateway, not this desktop view; `submit` is treated as the caller's command path.
- No real backend was used; the tests use `FakeBridge` and stubbed `submit`, as required.
- The whole-suite timing flake above is pre-existing and outside this task's write scope.
