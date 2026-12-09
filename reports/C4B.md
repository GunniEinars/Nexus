# C4B — "Update NEXUS" panel

CP4 (owner mandates READY/SCHED/PRIORITY). TypeScript only, in the desktop app. The back end (`GET /v1/update` and
the launcher actions) is built by the principal in parallel; this task builds the UI against the documented contract
exactly and does not mount the panel in `App.tsx`, touch `src-tauri`, Python, or any other file.

## Files changed

- `apps/desktop/src/api/bridge.ts`
  - `ControlAction` gains `"nexus_update" | "nexus_rollback"` (owner launcher actions, like `gate_run_anyway`).
  - New contract types `UpdateStepName`, `UpdateStep`, `UpdateVersion`, `UpdateInfo` (verbatim from the task).
  - `Bridge.update(): Promise<UpdateInfo | null>`; `TauriBridge` reads `GET /v1/update` through the existing
    `getOrNull`, so an older API's 404 resolves to `null`.
  - `FakeBridge` seeds `data.updateInfo` (null/absent = old API), implements `update()`, and moves a seeded status to
    `state: "running"` when `nexus_update`/`nexus_rollback` is launched, so tests and the dev mock can drive every
    state (a test may replace `bridge.data.updateInfo` between polls).
- `apps/desktop/src/update/UpdatePanel.tsx` (new) — `export function UpdatePanel({ bridge }: { bridge: Bridge })`.
- `apps/desktop/src/update/UpdatePanel.test.tsx` (new) — 9 tests (vitest + Testing Library).
- `reports/C4B.md` — this report.

No other file was touched. `docs/DECISIONS.md` was not edited because the task's write scope is the update files,
`bridge.ts` and this report; the behaviour is CP4's contract, not a new decision.

## Behaviour

- Read-only `GET /v1/update` through the bridge. While the first read is in flight the panel says "Checking for
  updates…"; a `null` result (older API) says exactly **"Updating from the app needs a newer NEXUS"** and renders no
  buttons.
- Always shows "Running: <current.label>" when `current` is set.
- `available` set → "Update available: <available.label>" plus **Update NEXUS**; otherwise (and not running)
  "NEXUS is up to date".
- Clicking Update enters the app's existing inline confirmation style (`role="alertdialog"`, Confirm / Cancel like
  `OwnerControls`), explaining: tests run first; if they fail nothing changes; the app closes and reopens at the end.
  Only the confirm dispatches `control("nexus_update")`; the launcher returns at once.
- While `state === "running"`: an ordered step list with a per-step state marker and the state word
  (pending / running / done / failed / skipped), the back-end `label` and `detail`, and the action buttons disabled.
- Succeeded: the back-end `message` and "Now running: <current.label>".
- Failed: the `message` in an error style (`role="alert"`), the failed step's label ("Failed at: …"), and
  "Nothing was changed." only when the failed step is before `promote` (check / gate / snapshot).
- **Roll back** appears only when `rollback_to` is set and nothing is running; it confirms with
  "Go back to <rollback_to.label>?" and only then dispatches `control("nexus_rollback")`.
- Polls every 2 s while running and every 30 s otherwise; the interval is cleared on unmount (and on a state change,
  a new interval with the matching delay replaces it). Transient read errors keep the last known state.
- Renders only contract fields, all as React text; no commit/snapshot ids anywhere.

## Decisions made alone

1. **Confirmation style is the existing inline `alertdialog`** used by `OwnerControls` (and `GateBanner`'s two-step
   button). There is no shared desktop confirm component (`mobile/shared.tsx`'s `ConfirmSheet` is mobile-only and out
   of scope), so the panel follows the desktop pattern instead of adding a new one.
2. **A short loading state before the first read** avoids flashing the "needs a newer NEXUS" message on every open.
   The old-API message still appears as soon as the read resolves to `null`.
3. **"NEXUS is up to date" is hidden while a run is in progress** even when `available` is null; during a run the
   truthful lines are "Running: …" and the step list.
4. **"Nothing was changed." only for failures before `promote`**, using the documented step order
   (`check, gate, snapshot, promote, build_app, install_app, restart`); a restart failure never claims that.
5. **One interval per state rather than a recursive timer.** A first immediate read plus an interval keyed on
   `info.state` keeps polling deterministic under fake timers and switches 30 s → 2 s as soon as the status becomes
   `running`.
6. **No new CSS file.** The panel reuses existing classes (`btn`, `btn primary`, `btn danger`, `btn ghost`, `error`,
   `muted`, `confirm`) so the principal can place it anywhere; its own `update-*` classes are structural hooks only.
7. **FakeBridge's launched action transitions the seeded status to `running`**; tests seed the terminal outcomes they
   need, which exercises both the launch path and every rendered state without inventing extra bridge methods.

## Commands and results (from `apps/desktop`, final head)

- `npm test -- src/update` — 1 test file passed, 9 tests passed, 0 failed, 0 skipped, exit 0.
- `npx tsc --noEmit` — exit 0 (no output).
- `npm test -- src/api` (regression for the changed `bridge.ts`) — 2 test files passed, 47 tests passed, 0 failed,
  0 skipped, exit 0.

## Limitations / open questions

- The panel is not mounted anywhere (by instruction); the principal wires it into the app.
- No real API/launcher was exercised: the actions and status are tested against `FakeBridge` only. The Tauri side and
  the Python `GET /v1/update` / `nexus_update` routes are the principal's parallel work; this UI assumes they match
  the documented contract exactly.
- No visual review in a running desktop window was performed; the tests assert behaviour and accessibility roles, not
  layout.
