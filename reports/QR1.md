# QR1 — questions say who can decide them

## What changed and why

- `apps/desktop/src/decisions/OwnerQuestionsPanel.tsx`:
  - Unanswered questions are split into two groups, preserving the API order inside each group:
    1. **Only you can decide** — `owner_only === true` or `owner_only` missing (older API treated as owner-only).
    2. **The principal can decide these** — `owner_only === false`, with the muted note
       "NEXUS has asked the principal to settle these itself."
  - `route_why`, when present, is rendered as a muted line on the question.
  - Existing behaviour is unchanged: long-text clamp/expand, dates, Answer button callback, answered
    questions in the collapsed group, empty state, read-failure notice and older-API `null` notice.
  - Group headings use `<h4>` so the existing question titles remain the only level-3 headings; the
    outer accessible group is still named "Questions waiting for you". No raw ids, hashes, state names
    or decision numbers appear in visible text.
- `apps/desktop/src/decisions/OwnerQuestionsPanel.test.tsx`:
  - New tests: owner-only group first and principal group second with preserved intra-group order and the
    muted note; missing `owner_only` treated as owner-only; `route_why` shown as a muted line; principal-only
    list shows no owner-only heading.
  - All existing tests remain unchanged and pass.

## Decisions made alone

- **Empty groups are hidden.** A group heading (and the principal note) is only rendered when that group
  has at least one unanswered question. Rationale: an empty "The principal can decide these" heading with a
  note would be misleading noise; the existing empty state ("No questions waiting") remains for zero
  unanswered questions.
- **Group heading level.** Used `<h4>` because the existing tests assert the level-3 headings inside the
  waiting group are exactly the question titles; keeping question titles at `<h3>` preserves that contract.
- **`route_why` display.** Rendered whenever a non-empty `route_why` is present, as a muted paragraph.
- **No CSS change.** The assignment limits committed files to the panel, its test and `reports/QR1.md`;
  the muted lines use the existing global `muted` class.
- **Test command cache workaround.** Plain `npm test -- src/decisions` failed at Vitest startup with
  `EPERM: operation not permitted, rmdir ... node_modules\.vitest-cache` because `node_modules` is a
  read-only junction to the main checkout for a Low worker and Vitest 5 defaults its file-system module
  cache there. Ran `npm test -- --fsModuleCache=false src/decisions` instead; no shared files were modified.
  Also note an attempt to set `NEXUS_VITE_CACHE_DIR` to the supervisor temp path was refused by the
  privacy/path guard; I did not pursue that path.

## Commands and results

Run in `apps/desktop` on the final head:

- `npm test -- src/decisions` — failed at startup before running tests: EPERM removing
  `node_modules/.vitest-cache` (exit code 1).
- `npm test -- --fsModuleCache=false src/decisions` — **11 passed, 0 failed, 0 skipped** (1 test file, 11 tests), exit 0.
- `npx tsc --noEmit` — passed with no output, exit 0.

## Limitations / open questions

- Full test suite and lint were not run; scope was the `src/decisions` folder and TypeScript check.
- Plain `npm test -- src/decisions` should be re-run by the principal in an environment where
  `node_modules/.vitest-cache` is writable (or with `--fsModuleCache=false`).
- `OwnerQuestionsPanel.css` was not changed per scope; group elements use existing utility classes only.
