# F1B — Visual defects from native review (R5 package 1)

Branch `r5-f1b-visual-defects`, started from `main` (`bf0aeb7`). All five F1B fixes are implemented; the
qualification-test defect (fix 5) is included.

## Files changed

- `apps/desktop/src/App.tsx` — imports `./shell/layout.css` once; sets the project select's `title` to the
  selected project's full name; memoises `newestSeq` as the maximum `seq` in `project.events` (null when empty)
  and passes it to `HealthBar`.
- `apps/desktop/src/components/HealthBar.tsx` — new optional `newestSeq?: number | null`; shows
  `last seq <newestSeq>` and `last seq unknown` for null/undefined. It never falls back to the stale
  `stream.lastSeq`.
- `apps/desktop/src/components/HealthBar.test.tsx` — healthy case supplies `newestSeq`; new tests cover the
  newest seq, a differing stale `stream.lastSeq`, and null/undefined. Added `afterEach(cleanup)` because the new
  negative assertions exposed DOM left by earlier renders in the same file.
- `apps/desktop/src/views/PrincipalWorkspace.tsx` — state badge labels are now short ("Working", "Idle",
  "Supervisor not running"); the Idle explanation is a separate muted span; the state value cell has class
  `pside-state`.
- `apps/desktop/src/shell/layout.css` (new) — project-select ellipsis rule and the principal state-cell wrapping
  rule. Tokens only; no colour literals.
- `apps/desktop/src/shell/humanize.ts` (new) — pure `humanizeKind(kind: string): string` with an explicit table
  for DCC kinds plus a deterministic generic fallback.
- `apps/desktop/src/shell/humanize.test.ts` (new) — table entries, legacy kinds, unknown fallbacks, empty/odd
  input and a very long kind.
- `apps/desktop/src/views/MissionControl.tsx` — live activity uses `humanizeKind(e.kind)` and keeps the raw kind
  as the element's `title` tooltip.
- `apps/desktop/src/views/PlanView.tsx` — `activeTasks` (and therefore `criticalPath` and `cycleMembers`) now
  treats CANCELLED and PARKED like MERGED: not outstanding. Only `activeTasks`/`criticalPath` comments and this
  filter changed; task lists are untouched.
- `apps/desktop/src/views/PlanView.test.tsx` — added cancelled/parked chain cases, the only-cancelled/parked
  empty-path case, and a check that cancelled/parked tasks still appear in their state groups.

## Decisions made alone

1. **CSS import order vs. cascade.** `main.tsx` imports `App` before the design stylesheets, so importing
   `layout.css` from `App.tsx` emits it *before* `design/shell.css` in the built bundle (confirmed in
   `dist/assets/index-*.css`). To make the overrides independent of order, `layout.css` uses higher-specificity
   selectors: `select.project-select` (vs `.project-select`) and `.principal-side .kv dd.pside-state`
   (vs `.kv dd`). Tokens are referenced with `var(--...)` only.
2. **Empty kind fallback.** The spec asks for "fallback: the raw kind" but also "never return an empty string".
   For `""`/whitespace there is no raw kind, so `humanizeKind` returns `"Unknown event"`. For every other
   unlisted kind the raw kind is used when tokenisation yields nothing (for example `"..."` → `"..."`).
3. **Generic humanisation.** `legacy.<x_y>` → `"X y (legacy)"`; a dotted unknown `a.b_c` → `"A: b c"`; a
   dotless unknown `a_b` → `"A b"`. Words are split on `.`, `_` and whitespace; only the first character is
   uppercased, matching the spec examples.
4. **Extra humanised kinds.** Besides the required list, the table covers the other real kinds in the event
   registry/legacy emitters (`test.result`, `owner.approval`, `resource.observed`, `lane.changed`,
   `session.resumed`, `run.interrupted`, `legacy.worker_stalled`, `legacy.worker_fast_fail_retry`,
   `legacy.worker_overrun`, `legacy.cancel_state`, `legacy.supervisor_*`, `legacy.registry_migrated`,
   `legacy.auth_route_mismatch`, `legacy.heavy_lock_released`). `command.*` accepted/executing/succeeded/
   failed/rejected and `command.state` are all present.
5. **Cancelled/parked filtering location.** The filter lives in `activeTasks`, so cycle detection also ignores
   cancelled/parked tasks. That is required for correctness: a cancelled task in a cycle must not remove an
   outstanding neighbour from the path. It changes no task-list rendering.

## Commands run and exact results

Setup (worktree has no `node_modules`):

```
cd apps/desktop && npm ci --ignore-scripts
added 210 packages, and audited 211 packages in 33s
found 0 vulnerabilities
```

Verification (from `apps/desktop`):

```
npx tsc --noEmit
(no diagnostics; command exited 0)
```

```
npx vitest run
Test Files  6 passed (6)
Tests  70 passed (70)
Duration  3.45s
```

```
npx vite build
✓ 2482 modules transformed.
dist/assets/index-*.css   23.32 kB │ gzip: 7.40 kB
✓ built in 487ms
```

`git diff --check` reported no whitespace errors. The V01 token scan is part of `App.test.tsx` and passed in the
vitest run; `layout.css` contains no hex/`rgb()`/`rgba()` values.

## Limitations

- No native Tauri screenshot review was performed here: this worker ran only the one-shot tsc/vitest/vite build
  checks. The CSS wrapping/ellipsis behaviour is therefore unit/build-verified, not visually verified in the
  native window at 1280×800.
- `select` text-overflow ellipsis rendering is platform-dependent (Windows native select rendering); the rule
  and the hover `title` are both in place as specified.
- No Python changes and no pytest run (out of scope for R5 workers).

## Open questions

None blocking. If the design reviewer prefers the generic fallback to truncate very long kinds in the live
activity row, that can be added in `humanize.ts`; the raw kind is already available as the tooltip.
