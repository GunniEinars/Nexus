# AM1 — agent meters on each run

## Changed

- `apps/desktop/src/views/runs/AgentMeter.tsx` (new): `AgentMeter({ group }: { group: UsageGroup | null })`.
  - Renders a compact line for one task: steps, input/output/reasoning tokens, cache read tokens, and cost with the server's own `cost_label` passed through unchanged (e.g. `$0.03 estimated (Kilo price table)`).
  - Token counts use thousands with one decimal (`12.3k`); counts below 1,000 stay plain numbers (`999`).
  - A null `cost` shows `cost not measured` (its label is not shown).
  - A null `group` shows `No usage recorded for this run.`
  - Exports `formatTokenCount`, `AGENT_METER_NO_USAGE` and `AGENT_METER_NO_COST`.
- `apps/desktop/src/views/RunsView.tsx`: for a run with a task, loads `bridge.usageReport(projectId, { tasks: [taskId] })` once per selection (`bridge`, `projectId`, `taskId`), then renders `AgentMeter` with `report.by_task[taskId]`; a null report (or a report without a group for the task, or a failed read) renders the meter's null text. No polling, stale responses ignored. Runs with no task show no meter.
- `apps/desktop/src/views/runs/AgentMeter.test.tsx` (new): token-number formatting, cost label passed through unchanged, null cost, null group.
- `apps/desktop/src/checkpoints/RunsView.test.tsx`: added tests that the selected task's usage report is requested exactly once with `{ tasks: [taskId] }` and its meter is shown, and that a null report shows the no-usage text.

No other files were changed. `bridge.ts`, `types.ts` and `App.tsx` were not edited.

## Decisions made alone

- The existing RunsView test file is `apps/desktop/src/checkpoints/RunsView.test.tsx`; the additions went there rather than creating a second RunsView test file.
- Token formatting: values `>= 1000` are `(n / 1000).toFixed(1) + "k"`; values `< 1000` are plain rounded integers. Steps are shown as the server's number.
- Cost amount formatting matches the existing usage/morning panels (`$` + `toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 8 })`), followed by a space and the server's `cost_label` trimmed, unchanged.
- While the usage read is in flight the meter is not shown yet, so "No usage recorded for this run." is never shown before an answer arrives. A rejected read is treated as a null report.
- The meter is only mounted for runs with a `task_id`, like the checkpoints panel.

## Commands and results (run in `apps/desktop`)

All vitest runs used `--fsModuleCache=false` and `NEXUS_VITE_CACHE_DIR='.vite-cache'` because this Low worker's `node_modules` is a junction into the shared checkout and the plain command failed at startup with `EPERM: operation not permitted, rmdir ...\node_modules\.vitest-cache`. The local `.vite-cache` folder was removed afterwards.

- `npm test -- src/views/runs/AgentMeter.test.tsx --fsModuleCache=false` — 1 test file passed, 5 tests passed, 0 failed, exit 0.
- `npm test -- src/checkpoints/RunsView.test.tsx --fsModuleCache=false` — 1 test file passed, 4 tests passed, 0 failed, exit 0.
- `npm test -- src/views --fsModuleCache=false` — 25 test files passed, 362 tests passed, 0 failed, exit 0.
- `npx tsc --noEmit` — exit 0, no output.

## Limitations / notes

- A first attempt to point the cache at the task-supplied temp directory outside the worktree was refused by the NEXUS path boundary guard; I did not use that location and used an in-worktree cache directory instead.
- The standard plain `npm test -- ...` command fails at Vitest startup in this restricted worktree for the shared `node_modules/.vitest-cache` reason above; the rerun evidence uses the documented `--fsModuleCache=false` flag with the same test runner and config.
- No full-app or visual verification was done; `App.tsx` wiring is outside this task's scope.
