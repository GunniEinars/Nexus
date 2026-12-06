# R8D — Mobile goal limits and budgets parity (GL6 mobile)

## Result

The mobile Goals screen now shows each goal's limits and consumption with the same data shape, helpers, labels and
fallback wording as the desktop `GoalInspector` budget block (R4H/R4I). Nothing the mobile client sends changed: no
client, command or storage code was touched.

Status: **AWAITING_REVIEW**.

## Files changed

- `apps/desktop/src/mobile/GoalsScreen.tsx` — added `GoalBudget`, rendered inside every goal card after the progress
  line / blocked reason and before the criteria. It calls `limitFields` and `usageFields` from `../goals/model` and
  renders the rows as React text only.
- `apps/desktop/src/mobile/GoalsScreen.test.tsx` — three new tests (display, absent, narrow/390 px + malicious text)
  and a raw `mobile.css` import for the CSS assertions.
- `apps/desktop/src/mobile/mobile.css` — new `mt-budget*` rules: vertically stacked block, a two-column
  `minmax(0, max-content) minmax(0, 1fr)` list that can shrink, and `overflow-wrap: anywhere` / `word-break` on
  labels and values. No fixed widths, colours or literal type sizes (tokens only).

## Decisions made alone

1. **`goals/model.ts` imported, not mirrored.** `model.ts` imports only `import type { ... } from "../api/types"`; it
   has no views, Tauri, React, DOM or desktop CSS import. Importing `limitFields` and `usageFields` therefore keeps
   `views/**` (and desktop-only CSS) out of the mobile bundle, so the desktop logic and labels are reused verbatim.
   The file already imported `goalTree`/`progressText`/`stateTone` from the same module.
2. **Absent limits: no limit rows at all (no "No limits set" placeholder).** The task's requirement 3 says "show
   nothing for limits"; desktop instead renders an italic "No limits set". I followed the task wording literally and
   omitted the limit list when `limitFields` returns `[]`; the section heading and the usage list still render. This
   is the one intentional visual difference from desktop, and it is asserted in the absent test (`No limits set` is
   absent).
3. **Absent usage: always render all five fields with "not reported by the API".** This matches desktop exactly:
   `usageFields` returns every `USAGE_FIELDS` entry with `value: null` when the API did not send it, and each row
   states `not reported by the API`. So a goal with no limits and no usage still shows a block with five
   "not reported by the API" rows, as desktop does.
4. **Placement**: after the blocked reason, before criteria, so limits/consumption are visible without expanding
   anything; the existing card actions and criteria are unchanged.
5. Values are bounded by `model.ts` (`MAX_SPEC_VALUE` for limits, same `boundedText` for usage) and rendered as React
   text only; the untrusted-text test uses an `<img onerror>` payload and asserts no `<img>` element exists.

## Selectors / source references

- Desktop parity source: `apps/desktop/src/goals/GoalInspector.tsx:149-179` (`Budget`: heading "Budget and limits",
  `data-limit-key`, `data-usage-key`, `not reported by the API`, `No limits set`).
- Reused helpers/labels: `apps/desktop/src/goals/model.ts:28-52` (`LIMIT_KEYS`, `LIMIT_LABELS`),
  `:397-414` (`limitFields`), `:416-447` (`USAGE_FIELDS`, `usageFields`).
- Mobile block: `apps/desktop/src/mobile/GoalsScreen.tsx:87-130` (`goalTitle`, `GoalBudget`), rendered at
  `:303`.
- Mobile CSS: `apps/desktop/src/mobile/mobile.css:368-413` (`.mt-budget`, `.mt-budget-list`, `.mt-budget-row dt/dd`).
- New test locators use the accessible name `Budget and limits for <title>` (role `region`), `data-limit-key`,
  `data-usage-key`, and visible label/value text; no CSS-class-only lookup is used to find content.

## Exact commands and results (run in this worktree on committed code)

From `apps/desktop`:

1. `node node_modules/typescript/bin/tsc --noEmit -p .` → exit code **0** (no output).
2. `node node_modules/vitest/vitest.mjs run src/mobile/GoalsScreen.test.tsx` →
   **1 file passed**, **16 tests passed** (15 existing + 3 new; total 16), 0 failed, 0 skipped, 0 errors, exit 0.
   (Run before the final comment-only edit; the functional code was identical. It was re-run as part of the full
   suite below on the final committed code.)
3. `node node_modules/vitest/vitest.mjs run` → **67 test files passed**, **859 tests passed | 1 skipped (860)**,
   0 failed, 0 errors, exit code **0**.

The full-suite run above was executed on commit `48bde0d` (the code commit); this report commit changes only
documentation.

## Limitations

- No real desktop/browser/phone was launched (the R8 rules forbid it and this task does not require a CDP driver).
  jsdom has no layout engine, so the 390 px test asserts the block's class names, absence of inline fixed widths, and
  the wrapping CSS rules (`minmax(0, …)`, `overflow-wrap: anywhere`, `min-width: 0`, `max-width: 100%`) rather than
  measured geometry. Native visual confirmation is left to the principal.
- The mobile app's shipped bundle was not rebuilt; the change is source-level and the mobile Vite config imports the
  same sources. No dependency or config file was changed.

## Command the principal should run on the native lane

```powershell
cd apps/desktop
node node_modules/typescript/bin/tsc --noEmit -p .
node node_modules/vitest/vitest.mjs run
```

## Open questions

None. The only deliberate divergence from desktop is the absent-limits placeholder, documented in decision 2.
