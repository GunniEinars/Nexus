# G4A — Goal model helpers (pure functions)

Mission G4, task 1 of 4. TypeScript only; no Python, Rust, npm dependency, or changes outside the write scope.

## Files changed

- `apps/desktop/src/goals/model.ts` (new) — pure goal helpers.
- `apps/desktop/src/goals/model.test.ts` (new) — unit tests for every export.

No other file was touched. `reports/G4A.md` is this report.

## Exported API

Constants: `GOAL_ID_RE`, `TASK_ID_RE`, `MAX_GOAL_TEXT`, `MAX_CRITERIA`.

Types: `GoalDraft`, `GoalProgress`, `GoalNode`, `GoalTone`, `GoalNotification`.

Functions:

- `newGoalId(now: Date, random: () => number): string`
- `validateGoalDraft(draft: GoalDraft): string[]`
- `goalProgress(goal: Goal): GoalProgress`
- `progressText(goal: Goal): string`
- `goalTree(goals: Goal[]): GoalNode[]`
- `stateTone(state: GoalState | CriterionState): GoalTone`
- `goalEventsToNotifications(events: DccEvent[]): GoalNotification[]`
- `missionTextForGoal(goal: { goal_id; title; outcome; criteria }): string`
- `planApprovalText(messageId: string): string`

Imports are type-only from `../api/types` (`CriterionSpec`, `CriterionState`, `DccEvent`, `Goal`, `GoalLevel`,
`GoalState`). No React, DOM, or I/O.

## Behaviour notes and decisions made alone

1. **Code-point length.** `validateGoalDraft` counts title/outcome length with `Array.from(...).length`, matching
   Python `len` for astral characters (a 4000-emoji title is valid; 4001 is not). The test pins this.
2. **Verification and artifact strictness.** `verify_command` requires a non-blank `spec.name` (the backend only
   requires a string); artifact paths reject empty/blank paths and drive-letter paths (`C:\x`, `C:/x`) in addition
   to `..` and leading `/` or `\`, as the contract allows ("stricter is fine").
3. **sh256 casing.** `sha256` accepts `[0-9a-fA-F]{64}` (both cases), since "hex characters" does not require
   lowercase; it is checked only on `artifact`, where the type places it.
4. **Criteria count early-out.** An empty criteria array yields only the "at least one criterion" message and more
   than 50 yields only "at most 50 criteria", mirroring `_validate_criteria`'s early returns; title/outcome/level/
   priority/depends_on errors are still collected.
5. **Tree order.** Roots and every children list are sorted by priority descending, then `created_utc` ascending
   (ISO strings sort chronologically), then `goal_id` ascending. `created_utc` was not specified as descending, so
   the default ascending was chosen.
6. **Cycle handling.** `goalTree` cuts one edge per detected cycle at the lexicographically smallest goal id in that
   cycle (deterministic), so each goal appears exactly once and a self-parent is a root. A test asserts an
   `a→b→a` cycle produces exactly two nodes.
7. **Notifications.** Only `kind === "goal.state"` with payload `state`/`goal_id` as specified produce output.
   Ordering is by `seq` ascending. A blocked reason is truncated to 200 code points; a missing/empty/non-string
   reason omits the `": <reason>"` suffix, so text is `"Goal <id> blocked"`.
8. **Mission text budget.** The 20000-code-point cap is enforced by truncating the outcome first and, when the
   criteria text alone is too large, keeping a quarter of the space for a shortened outcome and truncating the
   criteria list. The goal id, criteria heading and the evidence-gate sentence are always preserved. The phrase
   used is exactly "Completion is decided by NEXUS's evidence gate, not by the principal."

All untrusted text (title, outcome, question, blocked reason) is concatenated as plain strings; no HTML escaping,
`innerHTML`, `dangerouslySetInnerHTML` or `eval` is used anywhere.

## Commands and results (from `apps/desktop`, final head)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0 (no output).
- `node node_modules/vitest/vitest.mjs run src/goals/model.test.ts` — 1 file passed, 30 tests passed, exit 0.
  (First invocation failed before any test ran with a forks-worker start timeout `[vitest-pool-runner]: Timeout
  waiting for worker to respond`; the immediate retry passed. This was an environment/startup timeout, not a test
  failure.)
- `node node_modules/vitest/vitest.mjs run` (whole suite) — 40 files passed, 415 tests passed, 1 skipped, 0 failed,
  exit 0; duration 48.21 s.

## Limitations / open questions

- No live supervisor or evidence-gate integration is exercised here; G4B/G4C/G4D consume these helpers. The backend
  remains the authority: a valid draft only means the command may be accepted, never that a goal is done.
- The first vitest run's worker-start timeout is environment-specific; it did not reproduce. If it recurs in CI,
  consider raising the vitest worker start timeout rather than changing these tests.
