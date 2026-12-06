# R6D — Connections, Team, Team Builder and Visual feedback cosmetics

Mission R6, delegated scope. Desktop only: no Python, Rust/Tauri or API change. Every file touched is in the allowed
write scope.

## What changed and why

### 1. Connections (D8, D12)

- **Discovery age + Rediscover in the This-computer header.** Removed the separate "Last discovery" top bar and moved
  the existing `Staleness` element (from the existing `staleness(profile.discovered_utc, …)`) and the existing
  `RediscoverButton`/`rediscover` handler into the `This computer` card header. There is still exactly one Rediscover
  control and one discovery path; no second command was added.
- **No duplicated subtitle.** `computerName()` hides the card subtitle when the name is empty, `unknown`, or
  `This computer` (case-insensitive — that is the identity default in `host.py`). A real computer name is still shown.
- **OS wraps at spaces only.** The Operating-system `<dd>` now has its own `cv-os` class; `.cv-facts dd.cv-os` sets
  `overflow-wrap: normal; word-break: normal`, while the generic `.cv-facts dd` keeps `anywhere` for other facts.
- **Full path text on hover.** The harness Path column, its script shims, runtime endpoints and the data root already
  used `<Mono title=…>`; added the same full-text `title` to the Coding-harnesses research-note path (`<code>`), which
  was the remaining untitled path. Tests now assert the `title` attributes.

### 2. Team (D13)

- Removed `min-height: 100%` from `.team-view`, which was stretching the view to the viewport and leaving the large
  empty area below the graph and below the at-rest card. Cards remain content-height. The topology canvas already
  receives its height from `teamLayout.teamTopology` (inline `height` on `.tc` and the SVG), so no fixed graph height
  was introduced.
- Added a regression test that asserts (a) the main column contains exactly the compact stage and the at-rest card,
  with no filler element, (b) the view has no inline `min-height`, (c) the CSS `.team-view` rule has no
  `min-height: 100%`, and (d) the topology SVG has a positive content-derived height.

### 3. Team Builder (D13)

- Cause found: `capacityDisabled` was also true when nothing was dirty (`Object.keys(capacityArgs).length === 0`).
  The hint was therefore shown even though the prefilled max/local values were valid. Validation is now about
  validity only: `max_workers` is the required field (valid integer 1–16), `local_max_workers` is optional (valid
  integer 0–4 when supplied). Valid values → hint absent and Apply enabled; invalid/empty required value → hint
  present and Apply disabled.
- If the owner applies without editing, the current valid capacity is sent instead of an empty argument set (the
  server rejects `set_capacity {}`). When the owner edits fields, only the edited valid fields are sent, preserving the
  previous behaviour.
- Updated the capacity test and added the legitimate path (valid prefilled values → no hint, Apply enabled, sending
  current capacity) and the refused path (out-of-range and empty required value → hint present, Apply disabled),
  per D26.

### 4. Visual feedback (D9) — CSS only

`VisualView.css` only:

- `.vv-grid` now has `align-items: start`; `.vv-card` uses `height: auto; min-height: 0; overflow: visible` instead of
  `height: 100%`, so a card with more meta lines is not forced into a shorter grid row.
- `.vv-review` (the "not reviewed" pill) is `flex: none`, `align-self: flex-start`, `max-width: 100%`,
  `white-space: nowrap`; `.vv-card-title` gets `min-width: 0`. No rule hides overflow on the card, so the pill cannot
  be clipped.
- No test: the defect is pure CSS (the assignment says no test is needed); the rule is described here.

## Decisions made alone

1. **Move, not duplicate, the staleness/Rediscover UI.** The requirement says the age is shown in the This-computer
   header next to the existing action. Keeping the old top bar would show the age twice and create two identically
   named Rediscover buttons; I removed the top bar.
2. **Name filter.** The identity fallback `"This computer"` is what caused the duplicate subtitle. I hide empty,
   `unknown` and `This computer` values, and keep any real name.
3. **Capacity "Apply" with no edit.** The pre-existing test expected Apply disabled until an edit. The new requirement
   explicitly asks for valid values → enabled; I resolved the contradiction by sending the current valid capacity as a
   no-op in that case, never an empty command (which the server refuses). Edited fields still send only themselves.
4. **CSS-source assertion for Team.** jsdom does not compute the layout, so, following the repository's existing
   `?raw` CSS test pattern, the Team test reads `TeamView.css` and checks that the view rule has no `min-height: 100%`.
5. **No changes outside the write scope.** ProjectsView's own D8 truncation is not in this task's scope.

## Commands and results (this session, final head)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` → exit code **0** (no output).
- Targeted: `node node_modules/vitest/vitest.mjs run src/views/ConnectionsView.test.tsx src/views/TeamView.test.tsx src/views/TeamBuilder.test.tsx`
  → **3 test files passed, 65 tests passed**, exit code **0**.
- Whole suite: `node node_modules/vitest/vitest.mjs run`
  → **62 test files passed; 823 tests passed, 1 skipped (824)**, exit code **0**.

No Python/Rust/API tests were run because no Python/Rust/API file was touched.

## Handback evidence

- tsc exit code: **0**.
- vitest file counts: targeted **3/3 passed**; whole suite **62/62 passed**.
- vitest test counts: targeted **65 passed**; whole suite **823 passed, 1 skipped** (exit 0).
- One line per defect:
  - **D8 (Connections paths):** full path is the `title` on harness paths, shims, runtime endpoints, the data root and
    Coding-harnesses research notes.
  - **D8/D12 (This computer duplicate):** subtitle is suppressed for `This computer`/`unknown`/empty; real names remain.
  - **D12 (OS wrap):** OS value has `cv-os` with `overflow-wrap: normal; word-break: normal`.
  - **D12 (stale discovery):** age and the single Rediscover action moved into the This-computer card header.
  - **D13 (Team empty space):** removed `min-height: 100%` from the Team view; cards fit content.
  - **D13 (Team Builder hint):** hint now depends on validity, not on whether a field was edited; valid → hint absent
    and Apply enabled.
  - **D9 (Visual pill):** pill is non-shrinking/nowrap and cards fit content, so the pill is not clipped.

## Limitations / open questions

- The Team and Visual fixes are CSS/layout changes; they were verified structurally and by CSS-source assertions, not
  by a native Tauri build or fresh screenshots (the worker does not build or run the native app).
- The Team topology height is content-derived by `teamLayout.teamTopology`; the test checks the rendered SVG height
  attribute, not a browser layout pass.
- The capacity no-op apply is a deliberate product decision recorded above; if the owner prefers Apply disabled until
  an edit, that is a one-line change but conflicts with the task's "valid values → send enabled" requirement.
- Nothing handed back as blocked; no Python, Rust or API data was needed.
