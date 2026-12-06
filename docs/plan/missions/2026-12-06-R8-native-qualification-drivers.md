Delegated mission R8 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates APPR4 §9 and STATUS5/STATUS6, "convert implemented requirements into operationally qualified requirements"): native qualification drivers and mobile goal-limit parity.

Tracked by goal **G-R8-qualify** (level mission, mandate APPR4). Its criteria are the merges of R8A–R8D. **These task ids were verified unused in this project before the goal was created.**

**Context.** 28 audit rows are "implemented, awaiting qualification". Qualification means a run of the **real native desktop** against the real dcc-auto supervisor, driven over a loopback DevTools port. The principal engineer runs the drivers on the native lane (`docs/operations/probes/qualify_w3_ui.py <project> <out dir> <driver.mjs> [args…]`). Workers write the drivers. **Do not try to launch the desktop yourself.**

Follow the pattern of `docs/operations/probes/terminal_drive.mjs` and `gallery_drive.mjs`:
- Node ≥22 and the built-in `WebSocket`, no npm packages;
- CDP `Runtime.evaluate`, `Input.*` and `Page.captureScreenshot` only;
- result markers that cannot be confused with echoed input;
- a JSON result printed at the end, and exit code 0 only when every check passed;
- screenshots named `<area>-<step>.png`.

Selectors come from the component sources: read them, and prefer `aria-label` and visible text. Each driver must check the **legitimate path and at least one refusal** (D26). The rules of mission R4 apply: AGENTS.md, protected files, no dependency changes, never read `state/logs/`, model defaults.

Each package also adds a short unit test, `tests/test_drivers_syntax.py`, that runs `node --check` on its driver when Node is available and otherwise skips. R8A creates that file; R8B and R8C append to it **after** R8A is merged, hence the dependency.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R8A** | Preview start/stop driver (WS4) | new `docs/operations/probes/preview_drive.mjs`, new `tests/test_drivers_syntax.py` | — |
| **R8B** | Goal hierarchy and limits driver (GL3, GL6) | new `docs/operations/probes/goals_drive.mjs`, `tests/test_drivers_syntax.py` | R8A |
| **R8C** | Visual feedback import, before/after and task-link driver (WS2 remainder) | new `docs/operations/probes/visual_import_drive.mjs`, new `docs/operations/probes/fixtures/visual-import-sample.png` (a small PNG you generate with stdlib Python, at most 50 KB), `tests/test_drivers_syntax.py` | R8A |
| **R8D** | Mobile goal limits and budgets parity (GL6 mobile) | `apps/desktop/src/mobile/GoalsScreen.tsx`, `GoalsScreen.test.tsx`, `mobile.css` | — |

## R8A — previews (WS4)

Arguments: `<cdp-port> <out-dir> <task-id>`.
1. Open the task's previews panel (`apps/desktop/src/views/PreviewsPanel.tsx`) and start the preview named by the
   project's configuration, or the first one listed.
2. Wait for the running state and the loopback URL.
3. Fetch the URL from Node and check the HTTP status.
4. Stop it, and check the stopped state and that the URL no longer answers.

Refusal: starting with an invalid preview name through the UI, if the UI allows input, or a second start while one
is running must show the API's error text.

Screenshots: running and stopped.

## R8B — goals (GL3, GL6)

Arguments: `<cdp-port> <out-dir>`. In the Principal workspace, Goal mode:
1. Create a goal through `GoalForm` with:
   - a unique id `G-QUAL-<timestamp>`;
   - level `task`;
   - mandate `APPR4`;
   - limits `max_continuations=2`, cooldown and no-progress values;
   - one `task_merged` criterion naming an existing **unmerged** task, or a criterion kind that needs no task, if
     the form offers one.
2. Then create a child goal with that parent.
3. Check that the goal tree shows the child under the parent, and that the inspector shows the mandate and the
   limits.
4. Then **cancel both goals** through the UI, so nothing is left active.

Refusal: an invalid mandate (`bad mandate`) is rejected by the form.

## R8C — visual feedback (WS2 remainder)

Arguments: `<cdp-port> <out-dir> <task-id>`. In Visual feedback:
1. Import the fixture PNG through the file input. Use CDP `DOM.setFileInputFiles` with the absolute path; this is
   allowed for this driver.
2. Annotate one rectangle.
3. Open before/after with an existing capture.
4. Link the record to the task id.
5. Check the record shows the task link.

Do **not** send the feedback to the principal; leave it as a draft, or discard it if the UI requires.

Refusal: importing a non-image file (`.txt`) is rejected.

## R8D — mobile goal limits

The mobile Goals screen shows each goal's limits and consumption the same way the desktop inspector does since
R4H/R4I: max continuations, continuations used, cooldown, no-progress, next eligible time. It uses the same data
shape. Read `apps/desktop/src/goals/model.ts` and reuse its helpers if they are importable without pulling in
desktop-only code.

Tests: display, absent limits, and narrow width (390 px) without overflow.

## Stop conditions

- All merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
