# R3B — Mobile visual defects

Task: R3B (mission R3, PERSIST third wave). Scope kept to
`apps/desktop/src/mobile/{ProjectHome.tsx,ProjectHome.test.tsx,GoalsScreen.test.tsx,mobile.css}` and this report.
No Python, API, command-kind, dependency or `package.json` change. Python is untouched, so `pytest` was not run.

## Starting state found

`main` already contains W6B (`bfd9467`, "mobile worker branch line and Goals card polish"), which replaced the raw
`mt-project` Goals link with the `mt-card mt-goal-card mt-touch` card link and made `.mt-row-sub` block-level. The
2026-12-05 checkpoint defects were therefore mostly addressed in markup, but one part of defect 1 was still real:
the title and branch were adjacent sibling elements with no whitespace between them, so their combined text was
still `"Worker T1branch-T1"` (and the Goals link name was `"GoalsInspect, pause…"`). A block-level CSS layout
breaks the line visually but does not put a word boundary into the rendered text.

## What changed and why

### `apps/desktop/src/mobile/ProjectHome.tsx`

- Running-worker row: kept the existing CSS stacking (`.mt-row-sub { display: block }`, W6B) and inserted an
  explicit JSX whitespace text node between the `mt-row-title` id line and the `mt-row-sub` branch line. The DOM /
  text content now reads `Worker T1 branch-T1`; the branch still starts on its own muted monospace line.
- Goals card: the same explicit whitespace between the `mt-card-title` ("Goals") and the `mt-row-sub` description,
  so the link's accessible name/text is `Goals Inspect, pause, resume and review goals` instead of
  `GoalsInspect…`.
- No other `mt-row-title` / `mt-row-sub` pair exists in `ProjectHome`; these are the only two.

### `apps/desktop/src/mobile/ProjectHome.test.tsx`

- Worker tests now assert the row-main text content is exactly `Worker T1 branch-T1`, and
  `Worker T9 branch unknown` for a null branch (previously only element separation was asserted).
- Goals card test now also asserts the existing `mt-goal-card` / `mt-touch` classes, the whitespace-separated text,
  and the exact accessible name, and keeps the existing assertion that the old raw
  `inspect · pause · resume · review` text is absent.

### `apps/desktop/src/mobile/GoalsScreen.test.tsx`

- New test: every goal action (`Refresh`, `Pause`, `Accept`, `Reject`) is a real `<button>` carrying the existing
  `mt-btn mt-touch` classes, never raw text.
- New test covers the legitimate D26 path (Pause opens its confirmation sheet; only the sheet confirm sends exactly
  one `goal_pause` with `{confirmed: true}`) and the refused path: while the command is in flight, Pause and Refresh
  are disabled and native clicks on them send no command and trigger no refetch.
- The existing tests for Resume and goal_review accept/reject already cover those handlers and were left intact.

### `apps/desktop/src/mobile/GoalsScreen.tsx` and `mobile.css`

No change. `GoalsScreen` already renders every action with `mt-btn mt-touch` and `ConfirmSheet`; the raw underlined
monospace row was in `ProjectHome` and was already replaced by W6B with the existing card link styles. The branch
line separation is supplied by the existing `.mt-row-sub { display: block }` rule. Adding CSS or re-styling the
Goals actions would have introduced no new behaviour and risked a second visual language, so the files were left
as they are.

## Decisions made alone (no one available to answer)

1. **Block stacking plus explicit whitespace, not a visible " · " separator.** The task allows either. Keeping the
   two-line layout preserves the phone design and avoids putting a separator at the end of the title line; the
   explicit space gives assistive technology the required word boundary. No new token, class or pixel value.
2. **Fix the Goals card text boundary too.** The task asks for consistency across `mt-row-title`/`mt-row-sub`
   pairs; the Goals card uses the same secondary-line class inside a link, and leaving it concatenated would have
   reproduced the same accessible-name defect on the other row.
3. **No `GoalsScreen.tsx` edit.** The existing `mt-btn` actions already satisfy defect 2; the task only required the
   actions to use existing styles and keep working. Tests were added to prove that instead of rewriting working
   markup.
4. **Disabled-path test uses native `element.click()`.** `fireEvent.click` dispatches events even on disabled
   controls in jsdom, so it would not prove the browser-facing disabled behaviour. The native `HTMLButtonElement.click()`
   respects `disabled` and demonstrates that a disabled action does not fire.

## Commands and results (final head, from `apps/desktop`)

- `npx tsc --noEmit` — exit 0, no diagnostics.
- `node node_modules/vitest/vitest.mjs run src/mobile/ProjectHome.test.tsx src/mobile/GoalsScreen.test.tsx` —
  2 test files passed, 22 tests passed, 0 failed, exit 0.
- `npx vitest run` (whole desktop suite) — 56 test files passed; 671 passed, 1 skipped (672 total), 0 failed,
  exit 0.

## Limitations

- No phone screenshot was taken. This was a headless session with no device; the repository's `mobile_gallery.py`
  needs a running real gateway, a pairing on the workstation and access to that state, all outside this worktree.
- CSS line-breaking and the 44 px touch target remain structurally asserted, not visually re-inspected in a browser.
- Python was not changed, so `pytest` is not applicable to this task.
- Follow-up idea (out of scope, not implemented): a small `mt-sr-only` utility could make whitespace separation
  explicit if more row pairs need it; the current two-line pairs only need the existing block class plus whitespace.
