# PH3 — Plan view: held-for-plan and released markers

Plan request MSG-20261205T164454234, task 3 of 3 (D66). Depends on PH1 (`../plans/holds`, merged into `main`);
PH1 was imported read-only and not edited. Independent of PH2.

## Files changed

- `apps/desktop/src/views/PlanView.tsx` — computes `planHolds(props.events, props.snapshot.tasks)` once (memoized),
  marks held tasks with `PLAN_HELD_LABEL` and `pv-plan-held`, distinguishes their reason, adds the released-by note
  and the separate legend item. The exported `PlanView(props: { snapshot: Snapshot; events: DccEvent[] })`
  signature is unchanged.
- `apps/desktop/src/views/PlanView.css` — plan-hold marker tone and layout (Signal 2 tokens only).
- `apps/desktop/src/views/PlanView.planhold.test.tsx` (new) — the required held/released/untrusted-id tests.
- `reports/PH3.md` — this report.

No other file was changed. `apps/desktop/src/api/types.ts`, `apps/desktop/src/api/bridge.ts`,
`apps/desktop/src/plans/holds.ts`, `apps/desktop/src/views/PlanView.test.tsx` and all Python/Rust sources are
untouched. No dependency was added.

## Where the markers appear

- **Dependency graph node** — a held task's state chip reads `held for plan approval` with its own indigo marker
  (`pv-plan-held`), the chip `title` carries the plan message id, and the node's accessible label uses the held
  label instead of "Blocked". The ordinary HOLD tone (amber, "Blocked") is unchanged for non-plan HOLDS.
- **Task detail panel** — the state line shows the held chip (not the ordinary HOLD badge) plus the raw `HOLD`
  harness state; a "Plan approval" block repeats `held for plan approval` and shows the plan message id as
  monospaced secondary text. A released task gets a small muted `released by plan <id> approval` note.
- **Board card** — a held card (`pv-plan-held`) shows the held chip with the plan id in its `title` and a
  `plan <id>` monospace line; its reason reads `waiting for the owner to approve plan <id>` instead of `state HOLD`.
  A released task shows the same small `released by plan <id> approval` note.
- **Legend** — a separate `Held for plan` filter with its own count and toggle. The existing HOLD item keeps its
  existing "Blocked" label; it is not renamed.
- **Reason branch** — the `PARKED` / `DISPATCH_FAILED` / `HOLD` branch in `whyNotRunning` now asks the derivation:
  a plan-held HOLD gets `waiting for the owner to approve plan <id>`; every other HOLD still gets `state HOLD`
  (D26). A plan-held task is therefore not reported as an ordinary blocked/failed reason.

## Decisions made alone

1. **Tone = indigo (`--indigo` / `--indigo-soft`).** Ordinary HOLD maps to the amber "blocked" tone. Indigo is a
   Signal 2 token defined in both themes, is not used elsewhere in `PlanView`, and reads as a distinct
   waiting-for-approval marker rather than a failure. The class sets `--tone`/`--tone-soft` locally, so no global
   token or state mapping was changed.
2. **Held tasks leave the ordinary "Blocked" legend count.** They are shown and filtered by their own
   `Held for plan` legend item, so the `Blocked` count reflects ordinary blocked/HOLD tasks only. The existing
   HOLD/Blocked legend item itself is untouched. The `visible` filter applies the held toggle independently of the
   Blocked toggle.
3. **`whyNotRunning` gained an optional fourth parameter (`PlanHoldState`).** The view passes the single memoized
   derivation; when the parameter is omitted (existing direct callers/tests), the function derives from the same
   events and snapshot so its standalone behaviour is unchanged for ordinary tasks. `PlanView` itself computes
   `planHolds` exactly once.
4. **Released note source.** A note is shown only for a task id present in `releasedBy`, which is built exclusively
   from `legacy.plan_hold_released` events in the loaded window, and only while the task is no longer `HOLD`. The
   note appears in the board card and the task detail. No note is shown for a release event outside the window
   (unknown evidence is not rendered as a claim).
5. **Unknown never becomes held.** A HOLD task is marked held only when `isPlanHeld` says so; an HOLD whose
   attribution is not in the loaded window keeps the ordinary HOLD rendering rather than guessing a plan id.
6. **Untrusted ids.** Plan ids are rendered only as React text and as `title` attribute values; there is no
   `dangerouslySetInnerHTML` or `innerHTML`.

## Commands run and results

All from `apps/desktop`, on the committed content (head `c5463f4`).

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no output (pass).
- `node node_modules/vitest/vitest.mjs run src/views/PlanView.planhold.test.tsx` — 1 file passed; 3 tests passed
  (exit 0).
- `node node_modules/vitest/vitest.mjs run src/views/PlanView.test.tsx` — 1 file passed; 26 tests passed (exit 0);
  the existing test file was not edited.
- `node node_modules/vitest/vitest.mjs run` (whole suite) — 50 test files passed; 545 tests passed, 1 skipped
  (546 total), exit 0; duration 34.66s. No `ActivityView` timeout occurred, so no isolated re-run was needed.

The heavy-lane acquire command was attempted once before the whole suite; the environment's content-free guard
refused that shell call. It was not retried or worked around (per the guard rule), and the suite then completed in
34.66s, well under 5 minutes.

## Implementation diff

`git diff main --stat` on the committed content (this report excluded):

```
 apps/desktop/src/views/PlanView.css               |  20 +++
 apps/desktop/src/views/PlanView.planhold.test.tsx | 178 ++++++++++++++++++++++
 apps/desktop/src/views/PlanView.tsx               | 114 ++++++++++++--
 3 files changed, 296 insertions(+), 16 deletions(-)
```

## Limitations / open questions

- The snapshot's task records do not carry `plan_hold` today; as documented by the principal and PH1, the desktop
  evidence is the `legacy.plan_hold_*` and `task.created` event stream. The view therefore shows held/released
  markers only when that evidence is inside the loaded event window. A hold opened before the window cannot be
  attributed and is not claimed (no false "held" label), but it also cannot be displayed as "held"; it remains an
  ordinary HOLD. `PlanHoldState.windowComplete` is available if a later task wants an explicit "unknown" marker.
- The release note is only as fresh as the loaded event window; after the release event leaves the window the
  note disappears, as required.
- No Python/Rust/API change was made; `types.ts` and `bridge.ts` remain read-only per the task contract.
