# R9A — Refreshed native gallery (AUTH8 §8)

## What changed

- `docs/operations/probes/gallery_drive.mjs` — rewritten in the R8 qualification-driver pattern while keeping every
  existing screen and file name (`nexus-<tag>-<name>.png`, tag default `state`). It now:
  - validates the CDP target is `ws:` on `127.0.0.1`/`localhost` and the same loopback port;
  - uses content waits (never a fixed sleep as the only wait), bounded timeouts and a single JSON result;
  - keeps Mission Control, Team, Activity, Plan, Runs & review, Visual feedback, Quality, Projects, Connections,
    Team Builder, Settings and the Principal Chat/Plan/Goal modes;
  - adds `terminal-empty`, `terminal-owner`, `terminal-closed`, `usage`, `connections-harnesses`,
    `team-builder-harness`, `plan-graph`, `principal-goal-form`, `review-files`;
  - opens one **owner** terminal, runs `Write-Output ('NEXUS'+'-GALLERY')`, waits for an output line that is exactly
    `NEXUS-GALLERY` (the echoed command contains `'NEXUS'+'-GALLERY'`, so it cannot match), closes it through the
    `×` control and the `Confirm terminal action` dialog, and waits for the session's `ended` state. It never
    selects the task/Low sandbox profile.
- `docs/operations/probes/mobile_gallery_drive.mjs` — rewritten in the same pattern. It keeps the real pairing flow,
  `Page.navigate` only to the loopback gateway it is started with, and the existing screens. The goals screen now
  waits for a goal card's `Budget and limits for …` section (or records the empty/pre-v4 state) and adds
  `nexus-mobile-goals-limits.png` scrolled to the first budget section. Fixed sleeps in the flow were replaced with
  content/route waits.
- `tests/test_drivers_syntax.py` — appended `gallery_drive.mjs` and `mobile_gallery_drive.mjs` to `DRIVERS` and
  updated the comment. No other test changes.

## D26 refusal guard

Both drivers carry the same guard, checked **inside the click helper**:

- denied labels include `Send`, `Start/Stop preview`, `Approve`, `Create goal`, `Cancel`/`Cancel goal`,
  `Confirm`, `Accept`, `Reject`, `Pause`, `Resume`, `Emergency stop`, `Stop`, `Delete`, `Discard`, `Remove`,
  `Submit`, `Apply`; denied selectors include `form.gf`, submit-typed controls and preview/approve selectors;
- the only exception is the terminal close confirmation: `Confirm` is allowed only when the caller passes
  `allow: "terminal-confirm"` *and* the selector is inside `[role='dialog']`;
- the start-time self-test calls the guard directly (no `Runtime.evaluate`) and records that `Send`, `Create goal`,
  `Start preview`, `Approve`, `Cancel goal` and `Confirm` are refused while `Goal` (the Principal mode button) and
  the terminal `Confirm` are allowed.

The gallery never creates a goal, sends a message, starts/stops a preview, approves anything or opens a task
sandbox.

## Selectors used (source file:line)

- Nav sections: `apps/desktop/src/App.tsx:46-61`; active nav `nav button[aria-current='page']`.
- Terminal: `apps/desktop/src/terminal/TerminalView.tsx:269` (`select[aria-label='Terminal profile']`), `:282`
  (`Open`), `:305-307` (`button.term-tab-x`), `:320` (`.term-empty`), `:407-411` (`.term-banner strong`),
  `:447` (`[role='dialog'][aria-label='Confirm terminal action']`), `:452` (`Confirm`); xterm text from
  `.xterm-rows`.
- Usage: `apps/desktop/src/usage/UsageView.tsx:163` (`.usage2 .qu-window`).
- Connections: `apps/desktop/src/views/ConnectionsView.tsx:449` (`section[aria-label='Coding harnesses']`),
  `:475` (`tbody tr[data-harness]`).
- Team Builder: `apps/desktop/src/views/TeamBuilder.tsx:660` (`section[aria-label='Harness availability']`),
  `:672` (`fieldset.tb-harness-group`), `:683` (`li.tb-harness-option`).
- Plan: `apps/desktop/src/views/PlanView.tsx:614` (`.plan-graph-card`), `:561` (`[data-task-id]`),
  `:659-663` (empty state title), `:725+` (board items).
- Goal form: `apps/desktop/src/goals/GoalForm.tsx:215` (`form.gf`), `:262` (`.gf-limits`), `:269`/`:282`
  (limit inputs labelled from `LIMIT_LABELS` in `goals/model.ts:44-52`).
- Principal: `apps/desktop/src/views/PrincipalWorkspace.tsx:545` (`[aria-label='Send as'] button`),
  `:566` (`.pw-goal-dock` / `form.gf`).
- Runs and Files: `apps/desktop/src/views/RunInspector.tsx:350-352` (`ul[aria-label='Runs']` is in `App.tsx:272`,
  `role=tab`/`data-tab`, Files tab), `:557` (`section[aria-label='Files']`), `:332-333` (`dl.ri-facts` Run id/Task);
  `apps/desktop/src/review/FileBrowser.tsx:160-186` (`.fb-listing`, `.fb-status`, `.fb-state`, `.fb-entries`,
  `.fb-empty`, `.fb-note`).
- Mobile: `apps/desktop/src/mobile/PairScreen.tsx` (`#mt-pair-secret`, `Pair`, `[aria-label='Confirmation code']`,
  `section[aria-label='Confirm the pairing']`), `ProjectsScreen.tsx` (`ul[aria-label='Projects']`, `No projects`),
  `ProjectHome.tsx` (`section[aria-label='Emergency stop']`/`Mission`), `ConversationScreen.tsx`
  (`section[aria-label='Composer']`/`Conversation`), `ControlsScreen.tsx`
  (`section[aria-label='Reasoning effort']`/`Owner controls`), `GoalsScreen.tsx:289`
  (`article[aria-label^='Goal ']`), `:106` (`section[aria-label^='Budget and limits for']`), `:300`
  (`No goals yet`), pre-v4 empty title.

## Decisions made alone

1. **Connections four-harness screenshot** uses the `Coding harnesses` card (`ConnectionsView.tsx:449`). It is the
   only single card whose rows name all four required harnesses: `Harness detail` names only Antigravity and Codex,
   and `Harnesses` (`harnessRows`) omits Antigravity. The driver scrolls that card into view and records which of
   Antigravity/Codex/Kilo/Claude Code are present among its `tr[data-harness]` rows.
2. **Plan empty state.** Both `No tasks to draw` and `No outstanding tasks to draw` are treated as the no-plan /
   empty-state case and pass with the exact empty title recorded. Any other "too many to draw" message fails, so a
   genuine graph-unavailable condition is not silently accepted.
3. **Runs & review fallbacks.** No runs at all, and runs without a task id, pass with an explicit detail and still
   produce `review-files.png`, because the common rule says a missing screenshot is a failed check. A run with a task
   id whose Files listing errors fails.
4. **Mobile no-goals case.** If there are no goals, `goals-limits.png` is still captured (empty/pre-v4 state) so every
   expected file exists; the check records that there was no budget section to scroll to. When goals exist, it is
   scrolled to the first budget section and checked to intersect the viewport.
5. **Pairing-code race.** The mobile driver accepts "pairing completed before the code screen was captured" as the
   code check when the app has already left `/app/pair`; the screenshot is still taken.
6. Kept the mobile warm-up behaviour (`no gateway argument → exit 0`) and the old file names/prefixes.

## Commands and results (run in this worktree, on this final head)

- `node --check docs/operations/probes/gallery_drive.mjs` → exit 0.
- `node --check docs/operations/probes/mobile_gallery_drive.mjs` → exit 0.
- Guard smoke (no CDP endpoint, nothing launched):
  - `node docs/operations/probes/gallery_drive.mjs 1 ./.r9a-smoke smoke` → JSON printed; `D26 guard self-test` ok
    true; `CDP connected` false (`fetch failed`); exit 1. The temporary output dir was removed.
  - `node docs/operations/probes/mobile_gallery_drive.mjs 1 ./.r9a-smoke dcc-auto 1` → same guard result, exit 1.
- `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest tests/test_drivers_syntax.py -q` →
  `5 passed in 0.64s`, exit 0.
- `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q` (final head) →
  `1343 passed, 6 xfailed in 517.13s (0:08:37)`, exit 0. (An earlier identical run took 555.29s and also printed
  the known `SyntaxWarning` at `tests/test_profiles.py:143`; no test failed in either run.)

### Heavy lane

The suite exceeded five minutes, so the heavy lane was required. The stated acquire command was refused by the
privacy guard ("recursive enumeration of the user profile root (inside a script the command runs)") and was not
worked around, so the suite ran outside the heavy lane and no lane was released.

## Native-lane commands (run by the principal; not run here)

```text
python docs/operations/probes/qualify_w3_ui.py dcc-auto <out dir> gallery_drive.mjs active
python docs/operations/probes/qualify_w3_ui.py dcc-auto <out dir> gallery_drive.mjs idle
python docs/operations/probes/mobile_gallery.py <out dir> dcc-auto
```

## Limitations and open questions

- The desktop driver was never connected to a running app in this session (that is the principal's native lane), so
  the runtime behaviour of the new screens, the terminal marker and the screenshot contents are unverified here.
  Only Node parsing, the guard self-test without a page, and the Python suite were verified.
- The `Coding harnesses` choice for requirement 4 is the interpretation above. If the principal intended the
  `Harness detail` + `Harnesses` cards specifically, a second screenshot/step would be needed.
- The terminal owner session is closed through the product UI (`×` → `Confirm`); the driver does not and must not
  terminate any process by pid.
- The final-head whole-suite run printed no warning; an earlier identical run printed the known `SyntaxWarning` in
  `tests/test_profiles.py:143`. No test failed.
