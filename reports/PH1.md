# PH1 — Plan-hold model (pure derivation)

Plan request MSG-20261205T164454234, task 1 of 3 (D66). Implements the pure plan-hold derivation PH2 and PH3 import.

## Files changed

- `apps/desktop/src/plans/holds.ts` (new) — pure derivation of open/released plan holds from the retained event
  window and the task snapshot. No React, no DOM, no I/O; types only from `../api/types`.
- `apps/desktop/src/plans/holds.test.ts` (new) — vitest coverage of the required derivations, shaped with real
  `DccEvent` / `TaskView` objects.
- `apps/desktop/src/shell/humanize.ts` — exactly two entries added to the legacy label table:
  `legacy.plan_hold_opened` → "Plan awaiting approval" and `legacy.plan_hold_released` → "Plan approved".
- `apps/desktop/src/shell/humanize.test.ts` — one assertion per new label.
- `reports/PH1.md` — this report.

No other file, worktree or Python source was changed.

## Exported API (`apps/desktop/src/plans/holds.ts`)

```ts
export interface PlanHold {
  messageId: string;
  openedSeq: number;
  openedUtc: string;
  heldTaskIds: string[];
}
export interface ReleasedPlan {
  messageId: string;
  releasedSeq: number;
  releasedUtc: string;
  releasedTaskIds: string[];
}
export interface PlanHoldState {
  open: PlanHold[];
  released: ReleasedPlan[];
  heldFor: Record<string, string>;
  releasedBy: Record<string, string>;
  windowComplete: boolean;
}
export function planHolds(events: DccEvent[], tasks: TaskView[]): PlanHoldState;
export function isPlanHeld(state: PlanHoldState, taskId: string): boolean;
export const PLAN_HELD_LABEL = "held for plan approval";
```

## Derivation implemented (matches the task contract)

- Events are sorted by `seq` and walked in order; every other kind is ignored.
- `legacy.plan_hold_opened` with a non-empty string `payload.message_id` opens a hold; re-opening an already-open
  id keeps the first `openedSeq`/`openedUtc`.
- `legacy.plan_hold_released` closes `payload.message_id`; `payload.released` is split on `,`, trimmed and empty
  parts dropped. A release of an id never opened in the window sets `windowComplete = false` and is still listed
  in `released`.
- `task.created` with `payload.state === "HOLD"` and a non-empty `task_id`, while at least one hold is open, is
  attributed to the open hold with the greatest `openedSeq` (the backend's `add_task` picks the most recently
  opened still-open hold). Any other state is never attributed (D26).
- `heldFor` keeps only attributed tasks whose snapshot state is still `"HOLD"`; a task id released inside the
  window goes to `releasedBy` and is not reported as held.
- The snapshot field `plan_hold` (read defensively, not in `types.ts`) wins over event attribution for that task.
  If it names a hold never opened in the window, a synthetic open `PlanHold` (`openedSeq: -1`, `openedUtc: ""`) is
  added and `windowComplete = false`.
- `open` is oldest first; `released` is newest first and capped at 5; `heldTaskIds` is sorted; malformed payloads
  are skipped, never thrown on.

## Decisions made alone

1. **`plan_hold` must be a non-empty string.** A missing, `null`, non-string or empty value is treated as absent
   (not as a hold named `""`), consistent with malformed-payload handling elsewhere.
2. **Synthetic holds are created only when the `plan_hold` id was never opened in the window.** If the id was
   opened and already released in the window but the snapshot still claims it, the evidence conflicts, so
   `windowComplete = false` is set without fabricating an additional open hold.
3. **A release outranks an event attribution for `heldFor`.** A task id released in the window is reported in
   `releasedBy` and excluded from `heldFor`, satisfying the contract's "a released task id goes to `releasedBy`"
   even if a stale snapshot still says `HOLD`.
4. **`releasedTaskIds` preserves the event's order** after trim/drop-empty (the contract only says `heldTaskIds`
   is sorted), and `released` entries are one per release event, sorted by `releasedSeq` descending, capped at 5.
5. **`isPlanHeld` is a `heldFor` membership check** (`hasOwnProperty`), so it can never claim a hold the
   derivation did not produce.

## Commands run and results

All from `apps/desktop` on the final head.

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no output (pass).
- `node node_modules/vitest/vitest.mjs run src/plans/holds.test.ts src/shell/humanize.test.ts` — 2 files passed,
  18 tests passed (0 failed, 0 skipped).
- `node node_modules/vitest/vitest.mjs run` (whole suite) — 49 test files passed; 542 passed, 1 skipped,
  0 failed; duration 22.70s.

The whole suite completed well under 5 minutes, so the heavy lane was not needed. The heavy-lane acquire command
was attempted once and the environment's content-free guard refused that shell call; it was not retried or worked
around, and the suite was run directly instead.

## Limitations / open questions

- The snapshot's task records do not carry `plan_hold` today (verified in `api.py snapshot`); the defensive read is
  ready for when the backend exposes it, but only the event-derived path is exercised by real data now.
- The derivation can only see the loaded event window. When a release or a `plan_hold` cannot be explained by that
  window, callers must treat `windowComplete === false` as "unknown" (truth rule), not as a guess.
- No UI wiring is included (PH2/PH3); this task only exports the model and the two labels.
