# R6C — Principal workspace and Projects legibility

Mission R6 (APPR4 §1, §7, §9; goal G-R6-polish). Desktop only. No Python, Rust, API, dependency
or `package.json` changes.

## Files changed

- `apps/desktop/src/views/PrincipalWorkspace.tsx`
  - Conversation bar now shows the last activation's session id **and** its observed model (or
    `model observed on next activation` when no model was recorded). Both truncated values carry
    their full text in `title`.
  - Added `InlineCopy`, a compact lucide `Copy`/`Check` icon button that calls
    `navigator.clipboard.writeText(fullValue)` only from an explicit click. It shows `Copied`
    briefly; a refused clipboard shows non-blocking `Copy failed`. It never copies on render,
    hover or focus.
  - One `Copy session id` button and one `Copy model id` button (the observed model) are offered;
    the answer model chip keeps the full model in `title`.
  - The composer hint now carries `title={hint}` and the goal-mode note carries its full help text
    as a title.
- `apps/desktop/src/views/PrincipalWorkspace.css`
  - D8 copy-control styles (Signal 2 tokens only).
  - D10: `.pw-dock` is now explicitly `flex: none`, and `.pw-goal-dock` keeps `max-height: 48vh;
    overflow: auto; min-height: 0`; the form scrolls inside its own capped area.
  - `.pw-hint` wraps (`white-space: normal; overflow-wrap: anywhere`) instead of ellipsis, where
    the row has space.
- `apps/desktop/src/views/PrincipalWorkspace.test.tsx`
  - New tests: full titles for session/model/observed-model/hint (D8); copy success and clipboard
    refusal paths, including "no copy without a click / hover / focus" (D8, D26); the D10
    structural assertion in Chat, Plan and Goal mode.
- `apps/desktop/src/views/ProjectsView.tsx`
  - The project-path `Mono` (and the card wrapper) and the archived-project path carry the full
    repository/temp-folder path in `title`; the truncated supervisor runtime id does too.
- `apps/desktop/src/views/ProjectsView.test.tsx`
  - New test: a long temp-folder path exposed in `title` by the truncated value and the card.
- `apps/desktop/src/views/ProjectsView.css` — unchanged.

## D10 layout description

The conversation is already a flex column (`Chat | Plan | Goal` toolbar, thread, composer/goal
form). The form is **not** absolutely positioned. This change makes the guarantee explicit: the
scrolling region (`.pw-scroll`, containing `.pw-thread`) is the flex-growing child, and the dock
(`.pw-dock`, containing the mode toolbar plus either `.pw-composer` or `.pw-goal-dock`) is a
`flex: none` sibling. The goal form is capped at `48vh` with its own `overflow: auto`, so a tall
form scrolls internally and the thread keeps its scroll area instead of collapsing. Tests assert
that `.pw-dock` is a direct sibling of `.pw-scroll` (not a descendant) and that both the composer
and the `.gf` goal form live in the dock in Chat, Plan and Goal mode.

## Decisions made alone

1. **Where the copy controls live.** `apps/desktop/src/principal/ContextPanel.tsx` owns the side
   panel's session/model values, but it is outside this task's write scope. The conversation bar is
   in `PrincipalWorkspace.tsx`, already shows the session id and is visible in every mode, so the
   observed model and both copy controls were added there. The bar's values get full `title`s; the
   answer and team/configured model ids get `title`s (no duplicate copy buttons).
2. **One model copy button.** The observed model in the bar is the canonical model id, so only
   that value gets `Copy model id`; adding one per answer/worker would produce many controls with
   the same accessible name. Answer and side-panel model ids still expose the full text via
   `title`.
3. **Observed-model wording.** The fallback reuses Mission Control's wording,
   `model observed on next activation`, and puts that exact string in `title`, so the pending
   observed-model text is legible rather than "unknown".
4. **Clipboard helper reuse.** `InlineCopy` calls the existing `copyText` helper from
   `principal/markdown.tsx` (already used by Copy code), so refusals and non-secure contexts are
   handled in one place. The helper is imported, not modified.
5. **No behaviour change to commands.** `owner_message`, `goal_create`, `approve`,
   `cancel_principal` and `new_principal_session` args are untouched; the existing tests still
   prove the wire arguments.

## Commands and results (run in this worktree, from `apps/desktop`)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — **exit 0** (no diagnostics printed).
- `node node_modules/vitest/vitest.mjs run src/views/PrincipalWorkspace.test.tsx src/views/ProjectsView.test.tsx`
  — **exit 0**; Test Files 2 passed (2); Tests 35 passed (35).
- `node node_modules/vitest/vitest.mjs run` — **exit 0**; Test Files 62 passed (62);
  Tests **821 passed | 1 skipped (822)**.

No Python suite was run: this task changes no Python file (the desktop checks are the required
checks for an R6 desktop task).

## Limitations and hand-back

- **Context panel (outside write scope).** `apps/desktop/src/principal/ContextPanel.tsx` renders
  the side-panel session (truncated, full session in `title` already) and identity model (title
  currently reads the fixed string "observed model of the last activation", not the model id), and
  it offers no copy buttons there. Fixing those would require a write scope that includes that
  file; it is handed back.
- **Mission Control "model observed on …" text** belongs to `views/MissionControl.tsx`, not this
  task's screens/write scope. The equivalent pending text in the Principal bar is titled.
- **No new screenshots** were captured (no native build run in this session); verification is by
  the structural/unit tests above. The D10 layout is asserted structurally, not pixel-rendered.
