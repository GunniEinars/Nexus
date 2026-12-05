# W6B — Mobile polish from the 2026-12-05 visual checkpoint

Scope: `apps/desktop/src/mobile/{ProjectHome.tsx,ProjectHome.test.tsx,mobile.css}` only.

## What changed and why

### 1. "Workers now": branch on its own line

`ProjectHome.tsx` renders the running worker's branch as `<span className="mt-row-sub mt-mono mt-muted">`. `mobile.css`
makes `.mt-row-sub` block-level (`display: block`), so the secondary line starts on its own line instead of running
together with the id ("Worker PH1ph1-plan-hold-model"). The branch uses `--fg-muted` (via `mt-muted`/`mt-row-sub`) and
the existing `--font-mono` token (via `mt-mono`). A null branch still renders "branch unknown" in the same element.

The id and the branch are now sibling elements, so the accessible/text content has them as distinct text rather than
one concatenated string.

Decision made alone: `display: block` was added to the shared `.mt-row-sub` class rather than a one-off class. The only
other user is `GoalsScreen.tsx`, which already renders a `<p className="mt-row-sub">`, so the change is a no-op there.

### 2. Goals card

The old raw link (`<a className="mt-project">` with monospace "inspect · pause · resume · review") is replaced by one
`<a className="mt-card mt-goal-card mt-touch">` whose content is a title ("Goals"), a one-line muted description
("Inspect, pause, resume and review goals") and a lucide `ChevronRight` (`aria-hidden`). The whole card is the link to
`/app/p/<encoded id>/goals`; the route is unchanged and no other card changed.

`mobile.css` adds `.mt-goal-card`: flex row matching the other home cards, `min-height: var(--mt-touch)` (>= 44 px),
`text-decoration: none`, `color: var(--fg)`, hover background from `--bg-hover`, and a focus-visible outline from
`--focus`. `mt-card` supplies the same panel surface, border, radius, padding and shadow as the other cards.

Decision made alone: description wording is "Inspect, pause, resume and review goals" (the example from the task),
sentence-case to match the rest of the mobile copy.

## Tests

`apps/desktop/src/mobile/ProjectHome.test.tsx` gained three tests:

- running worker with a branch: id and branch are separate sibling elements (neither contains the other), the id's text
  is exactly "Worker T1", and the branch element carries `mt-row-sub mt-muted mt-mono`;
- null branch: "branch unknown" is its own element (not inside the id element) with the same muted/mono classes;
- Goals card: exactly one `<a>` in the screen, `href` equals `/app/p/<encodeURIComponent("p / 1")>/goals`, the link
  contains title, description and an `aria-hidden` SVG chevron, and the old raw
  "inspect · pause · resume · review" text is absent.

No existing assertion encoded the old Goals markup, so no existing test needed adaptation; all previous ProjectHome
tests pass unchanged. The test helper `setup()` gained an optional second parameter (snapshot override) used only by the
null-branch test.

## Commands and results (run on the final head, from `apps/desktop`)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no output.
- `node node_modules/vitest/vitest.mjs run src/mobile/ProjectHome.test.tsx` — 1 file passed, 9 tests passed,
  0 failed, 0 skipped, 0 errors; exit 0.
- `node node_modules/vitest/vitest.mjs run` — 52 files passed, 560 tests passed, 1 skipped, 561 total,
  0 failed, 0 errors; exit 0.
- `node node_modules/vite/bin/vite.js build -c vite.mobile.config.ts` — exit 0,
  2483 modules transformed, built in 15.45 s. `dist-mobile/` is git-ignored and was not committed.

The known `ActivityView` 10 000-event timeout did not occur; no re-run was needed.

## Limitations / open questions

- CSS behaviour (block line break, card layout, 44 px target) is asserted structurally in tests and covered by the
  passing mobile build, but was not visually re-checked in a browser in this run.
- The existing `.mt-project` styles remain because `ProjectsScreen.tsx` still uses them for project rows; the Goals card
  no longer uses them.
