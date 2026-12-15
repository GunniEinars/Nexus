# LS1 — Who is acting as the principal (interim card)

## What changed
- `apps/desktop/src/principal/PrincipalSessionCard.tsx` (new)
  - Exports `PrincipalSessionCard({ status })` where `status: HonestStatus | null`, plus the small helper
    `workerCountText(count)` for the muted worker-count line.
  - No status: shows "This NEXUS cannot show who is acting as the principal yet."
  - No principal: shows "The principal is not running right now." with the muted worker-count line.
  - Interactive session (`kind === "interactive"`): headline "An interactive session is acting as the principal",
    detail "Model <model>, account <account or 'not reported'>. NEXUS does not start its own principal while it
    works."
  - Any other principal (headless): headline "NEXUS's own principal is working", detail "Model <model>, account
    <account or 'not reported'>."
  - Muted line under the headline: "No workers running" / "1 worker running" / "N workers running", counted from
    `who.workers.length`. No buttons, no bridge calls.
- `apps/desktop/src/principal/PrincipalSessionCard.test.tsx` (new)
  - Covers the four contract cases, both interactive and headless with a reported and a missing account, the
    worker-count wording for 0, 1 and 3, and asserts raw task ids, worker model and provider values never appear
    in the rendered text.
- `reports/LS1.md` (this report).

Only these files were committed. `bridge.ts`, `App.tsx` and all other files were left untouched; the principal
mounts the component.

## Decisions made alone
- The muted worker-count line is also shown when there is no principal (0 workers renders "No workers running");
  `who.workers` exists on every non-null status. When `status` is null there is no `who`, so only the unavailable
  sentence is shown.
- An empty or whitespace-only account string is treated like a missing account and shown as "not reported".
- `who.workers` entries are not rendered at all (only their count), so task ids and worker model/provider names
  never reach the owner.
- The component is prop-driven (it receives `status`) rather than bridge-driven, so the tests render it with
  explicit `HonestStatus` values instead of a `FakeBridge`. `FakeBridge` and bridge.ts were not changed.

## Commands run and results (in `apps/desktop`)
- `npm test -- src/principal` — failed at Vitest startup with
  `EPERM: operation not permitted, rmdir ...\node_modules\.vitest-cache` (the pre-existing read-only `node_modules`
  junction for Low-integrity workers). No tests ran.
- `npm test -- src/principal --fsModuleCache=false` — `Test Files 6 passed (6)`, `Tests 40 passed (40)`, exit 0
  (includes the 8 new tests in `PrincipalSessionCard.test.tsx` plus the existing principal tests).
- `npx tsc --noEmit` — exit 0, no output.

## Limitations / open questions
- The plain `npm test -- src/principal` invocation hits the shared-cache `EPERM` described above; the passing run
  used the documented `--fsModuleCache=false` flag, matching other reports in this repository. No test was
  skipped or weakened.
- The card relies on the principal to mount it in the UI; it is not wired here by scope.
