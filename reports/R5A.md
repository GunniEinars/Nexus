# R5A — Desktop count consistency and mission title (D2, D3, D4)

Desktop-only change. No Python, API, dependency, protected-file or `state/logs/` change. Python tests are not
required (nothing under `src/command_center/` or the API changed) and pytest was not run.

## What changed and why

### D3 — one classification for test receipts
- `apps/desktop/src/views/quality.ts`: new `classifyTestReceipts(events) -> { passed, failed, unknown, total }`,
  built on the existing `testReceipts()` row classification. `unknown` is its own bucket and is never added to
  `passed`.
- `apps/desktop/src/views/MissionControl.tsx`: removed the local counting code (`tests` filtered raw `test.result`
  events and `testsFailed`; `passing = tests.length - testsFailed`, which folded unknown receipts into passing and
  used a different failure rule). Mission Control now uses `classifyTestReceipts` for the “Test receipts” KPI and
  shows `N passed · N failed · N unknown`.
- `apps/desktop/src/views/QualityView.tsx`: the “Test receipts” KPI sub-line and the receipts-card summary chips now
  use the same classification. The unknown chip is always rendered (including `0 unknown`), so it is an explicit
  class rather than being hidden.

### D4 — attention and failures account for failed receipts
- `MissionControl.tsx`: a failed-receipt group is prepended to `attention` as one item whose text is
  `N failed test receipts` (state `WORKER_FAILED`, rose tone). The “Attention items” count is therefore non-zero and
  the KPI sub-line (which shows `attention[0].text`) names them. With zero failed receipts and no other attention
  source, the original `no failures, holds or drift` / `No failures, holds or drift.` text remains.
- `quality.ts`: new `failuresWithReceipts(events)` combines the five recorded failure kinds with failed test
  receipts, using `classifyTestReceipts` for the count and including the failed `test.result` events in the figure’s
  provenance (`sourceKinds`, `seqs`, `eventCount`, time range).
- `QualityView.tsx`: the “Failures” KPI value comes from `failuresWithReceipts`, and the failures card renders a
  `Failed test receipts` bar row (raw kind `test.result` on the title attribute) with the matching source footer.

### D2 — title capitalisation
- `MissionControl.tsx`: `capitaliseTitle` changes the first character only when `/^\p{Ll}/u` matches, via a
  `^(\p{Ll})([\s\S]*)$/u` capture; every branch of `missionTitle` now returns `finishTitle(...)` (cap to 120 first,
  then capitalise). Uppercase, digit and punctuation starts, and the rest of the string, are preserved unchanged.

## Root causes found
1. Mission Control counted raw `test.result` events and derived “passing” as `total - failed`, so unknown receipts
   were reported as passing. Its failure predicate (`failed > 0` or non-zero exit) also differed from
   `quality.ts` (which treats `errors > 0` as failed and missing exit codes as unknown).
2. Quality’s “Failures” figure counted only `FAILURE_KINDS` (legacy/error events), so failed `test.result`
   receipts were absent and the KPI could read 0 beside failed receipts.
3. `missionTitle` returned the derived title verbatim, leaving a lowercase first letter from the sentence.

## Decisions made alone (and why)
- **Grouped failed receipts into one attention item** (`N failed test receipts`) instead of one row per receipt.
  The attention list is item-based; grouping keeps it readable while naming the exact total, and it makes the KPI
  sub-line name the receipts deterministically by putting that item first.
- **Failures figure = five failure kinds + failed receipts**, with one `test.result` row. This keeps the KPI, the
  card and the source footer consistent instead of changing only the KPI number.
- **Unknown chip shown even when zero.** The requirement says unknown must be its own count in both places; an
  always-present chip makes the class explicit and keeps the two views’ summaries comparable.
- **No documentation edits.** `docs/DECISIONS.md`/`CURRENT_STATE.md` are outside the enforced write scope, so the
  principal should record the D2/D3/D4 implementation there. This is a follow-up, not a code limitation.

## Commands run on the final code (from `apps/desktop`)
1. `node node_modules/typescript/bin/tsc --noEmit -p .`
   - `TSC_EXIT=0` (no diagnostics printed).
2. `node node_modules/vitest/vitest.mjs run`
   - `Test Files  61 passed (61)`
   - `Tests  751 passed | 1 skipped (752)`
   - `VITEST_EXIT=0`, duration 31.37 s.
3. Targeted run during development:
   `node node_modules/vitest/vitest.mjs run src/views/quality.test.ts src/views/QualityView.test.tsx src/views/MissionControl.title.test.tsx src/views/MissionControl.counts.test.tsx`
   - `Test Files 4 passed (4)`; `Tests 57 passed (57)`.

Python/pytest: not run — no Python or API files changed.

## Tests added/updated
- `quality.test.ts`: `classifyTestReceipts` (mixed passed/failed/unknown, empty, exit-only/no-exit) and
  `failuresWithReceipts` (adds failed receipts with provenance; unchanged legitimate path with no failed receipts).
- `MissionControl.counts.test.tsx` (new): the same fixture rendered in Mission Control and Quality produces
  identical `1 passed · 1 failed · 1 unknown` and total 3; unknown never counted as passing; three failing receipts
  produce a non-zero attention count and the text `3 failed test receipts`; zero failures keep
  `no failures, holds or drift` / `No failures, holds or drift.` (D26 legitimate path); Quality “Failures” counts 3
  failed receipts and names the row, and stays 0 for passed/unknown only.
- `QualityView.test.tsx`: updated the receipts KPI assertion to the classification summary; added a mixed-fixture
  test for unknown-as-own-class, failed receipts in the “Failures” KPI and card, and the source footer.
- `MissionControl.title.test.tsx`: updated R2 expectations for the capitalised title and the 120-char fixture, plus
  new cases for lowercase (capitalised), uppercase, digit and punctuation starts with the rest unchanged.

## Limitations / open questions
- Attention “count” for failed receipts is 1 per grouped item (the item text carries the exact receipt count). If
  the principal prefers the KPI value to equal the number of failed receipts, that is a one-line change.
- No visual/screenshot check was performed; this is a logic/text change verified by unit and component tests only.
