# G4C — Chat | Plan | Goal modes, goals panel, goal notifications

Task: mission G4, task 3 of 4 (DECISIONS D53, D60). Worktree `wt-g4c-modes-notifications`, branch
`g4c-modes-notifications`, based on `main` at `fb08ad6` (G4A `goals/model.ts`, G4B `GoalInspector`/`GoalForm` and
G4D mobile goals merged). The G4A/G4B/W3C files are imported, never edited.

## Files changed

- `apps/desktop/src/views/PrincipalWorkspace.tsx` — Chat | Plan | Goal mode control, plan-only and Execute directly
  sends, Approve plan, GoalForm flow, collapsible Goals panel, owner-mode labels.
- `apps/desktop/src/views/PrincipalWorkspace.css` — mode toolbar, goal form dock, plan approval bar, goals panel.
  Signal 2 tokens only (`var(--...)`, `color-mix` over tokens); no colour literal.
- `apps/desktop/src/views/PrincipalWorkspace.test.tsx` — two existing labels adjusted; mode, approval, goal-flow and
  goals-panel tests added.
- `apps/desktop/src/goals/GoalNotifications.tsx` (new) — named export `GoalNotifications`.
- `apps/desktop/src/goals/GoalNotifications.test.tsx` (new).
- `apps/desktop/src/App.tsx` — one import line and one `<GoalNotifications … />` element next to `CommandToasts`
  (diff below). Nothing else.
- `reports/G4C.md` (this report).

No other file was edited. `api/types.ts`, `api/bridge.ts`, `goals/model.ts`, `goals/GoalForm.tsx`,
`goals/GoalInspector.tsx`, Python/Rust, `package.json` and `App.test.tsx` are untouched. No `npm install` was run.

## Behaviour

**Modes.** The old Message | Mission control is replaced by a `role="group"` segmented control **Chat | Plan | Goal**
with `aria-pressed` buttons, kept above the composer (and above `GoalForm` in Goal mode) so the switch remains
reachable when the text composer is not rendered. Chat sends `owner_message {text, mode: "message"}`. Plan sends
`{mode: "plan"}` and shows the exact helper "The principal proposes a plan (tasks, scopes, risks, verification) and
does not start work until you approve it." Inside Plan an "Execute directly" checkbox sends `{mode: "mission"}` and
shows "Skips the plan: the principal plans, dispatches and integrates right away." Starters are kept; the former
mission starter now selects Plan with Execute directly off. Owner turns are labelled by mode: `message` renders as
"chat", and `plan`/`mission` render as themselves. The existing delivery truth and "stored in the inbox" text are
unchanged.

**Approve plan.** For every owner turn with `mode === "plan"`, the last principal turn after it and before the next
owner turn gets an "Approve plan" action as a sibling bar under that answer. It sends exactly one
`owner_message {mode: "mission", text: planApprovalText(messageId)}`; while in flight and after success it is guarded
and the button is replaced by "Approval sent — accepted by NEXUS". If the conversation already contains an owner turn
whose text equals `planApprovalText(messageId)`, the bar reads "Plan approved" with no button. No bar is rendered when
the plan turn has no `message_id` or has no principal answer yet.

**Goal mode.** Goal renders `GoalForm` with `snapshot.tasks` instead of the text composer. On a valid form submit:
`newGoalId(new Date(), Math.random)`; `goal_create {goal_id, title, outcome, level, criteria, priority?,
depends_on?}` (absent optional keys omitted); then
`owner_message {mode: "mission", text: missionTextForGoal({goal_id, title, outcome, criteria})}`; then the status
"Goal <id> accepted by NEXUS — the principal was asked to work toward it; completion is decided by the evidence
gate". A throwing `goal_create` sends no mission and rethrows so `GoalForm` shows the error and keeps the inputs. A
throwing mission shows that the goal was accepted but the mission was not sent, with a "Send the goal mission again"
button that sends only the mission. There is no completion control.

**Goals panel.** A collapsible "Goals" section in the context side panel: toggle button with `aria-expanded`, default
collapsed, choice stored in `localStorage` under `dcc-goals-panel` through the existing guarded `store` helper. It
renders `<GoalInspector bridge={bridge} projectId={projectId} submit={submit} tasks={snapshot?.tasks ?? []} />`.
Keeping it inside the existing scrolling context aside (instead of adding a second column) leaves the conversation
and composer layout at 1280×800 unchanged.

**GoalNotifications.** Events present at mount set the seq baseline and never toast. Later `goal.state` events above
the baseline go through `goalEventsToNotifications`; complete uses the emerald/success tone, blocked the amber/warning
tone. Toasts are deduped by seq, capped at three visible, auto-dismiss after 10 s, have a dismiss button, and their
body calls `onOpen`. They reuse `.cmdlog`/`.cmd` inside the same `.toasts` container as `CommandToasts`; extra
styling is inline `var(--...)` only. Blocked reasons and ids are rendered as React text (malicious markup stays text).

## Decisions made alone (and why)

- **Mode control above the composer.** Simply replacing the composer with `GoalForm` would hide the only mode switch.
  A small toolbar above the composer/form keeps Chat | Plan | Goal reachable in every mode without restructuring the
  conversation column.
- **Plan helper in the existing hint slot.** This avoids a second persistent hint block; the existing honest states
  (supervisor not running, "stored in the inbox", not sent) keep precedence over the helper, exactly as the old
  mission hint did.
- **Goals panel inside the context aside.** The spec allows a collapsible side panel; nesting it under
  `ContextPanel` avoids a second fixed column that could squeeze the conversation at 1280×800. Default collapsed and
  persisted as required.
- **Approval bar as a sibling, not inside `TurnView`.** `TurnView` is memoised for long histories; a sibling bar can
  change with approval state without touching the turn memo comparator or turn rendering.
- **Goal mission failure resolves the form.** `goal_create` already succeeded, so `GoalForm` may reset; the retry
  payload is kept in workspace state and the retry sends only the mission. A `goal_create` failure rethrows instead,
  so the form keeps its inputs.
- **Newest three toasts win.** Older toasts that fall outside the visible three still expire on their own timers, so
  the stack never grows and no timer leaks (all timers are cleared on unmount).
- **Empty-at-mount baseline is 0.** This follows the specified "highest seq present" rule; events that arrive after
  an empty mount are new and may toast.

## Existing-test label changes

Only `PrincipalWorkspace.test.tsx` labels/mode names changed; every behavioural assertion was kept:

1. `empty state offers starter prompts that fill the composer and never send`: the assertion on the selected mode
   changed from `getByRole("radio", { name: "Mission" })` + `aria-checked` to
   `getByRole("button", { name: "Plan" })` + `aria-pressed`.
2. `sends with Ctrl+Enter in the selected mode and reports it as stored, not answered`: clicking "Mission" is now
   clicking "Plan", and the expected submitted mode changed from `"mission"` to `"plan"`.

`App.test.tsx` was not edited; the whole existing App suite passes.

## `App.tsx` diff

```diff
@@ -5,6 +5,7 @@ import type { Bridge } from "./api/bridge";
 import type { ProjectSummary } from "./api/types";
 import { HealthBar } from "./components/HealthBar";
 import { CommandLog, CommandToasts, OwnerControls, useCommands } from "./components/OwnerControls";
+import { GoalNotifications } from "./goals/GoalNotifications";
 import { Empty, Mono, StatusBadge, Timestamp } from "./design/primitives";
 import { stateVisual } from "./design/states";
 import { PRODUCT } from "./brand/brand";
@@ -263,7 +264,7 @@ export function App({ bridge }: { bridge: Bridge }) {
         </main>
       </div>
 
-      <div className="toasts"><CommandToasts tracked={tracked} /></div>
+      <div className="toasts"><CommandToasts tracked={tracked} /><GoalNotifications events={project.events} onOpen={() => setSection("principal")} /></div>
```

## Commands and results (all run in this session, from `apps/desktop`)

1. `node node_modules/typescript/bin/tsc --noEmit -p .` — clean, no output, exit 0 (run after every step; final
   run on the final code).
2. `node node_modules/vitest/vitest.mjs run src/goals/GoalNotifications.test.tsx` — during step (a):
   `Test Files 1 passed (1)`, `Tests 7 passed (7)`, exit 0.
3. `node node_modules/vitest/vitest.mjs run src/views/PrincipalWorkspace.test.tsx` — during the mode/approval/goal
   steps: final focused run `Test Files 1 passed (1)`, `Tests 20 passed (20)`, exit 0 (incremental runs were 16 and
   19 passed as tests were added).
4. `node node_modules/vitest/vitest.mjs run src/goals/GoalNotifications.test.tsx src/views/PrincipalWorkspace.test.tsx`
   with the final code — `Test Files 2 passed (2)`, `Tests 27 passed (27)`, exit 0.
5. `node node_modules/vitest/vitest.mjs run` with the final code — `Test Files 44 passed (44)`,
   `Tests 469 passed | 1 skipped (470)`, exit 0. This includes the untouched `App.test.tsx`, the V01 colour test, the
   contrast tests, the existing goal/model/form/inspector suites and the new G4C suites. The only later repository
   change is this report.

No test command waited for input; no watch mode, dev server or long-running process was started.

## Limitations / open questions

- No real backend was used: tests use `FakeBridge` and stubbed `submit` (D8). A submit means accepted by NEXUS, never
  done.
- Plan-only is an instruction to the principal (D60); the workspace cannot prevent a principal from dispatching during
  a plan activation. If that is observed it is a defect, and a supervisor-side hold is the follow-up.
- `GoalInspector` polls every 5 s inside the panel; tests exercise the initial load. No real polling backend was run.
- Layout was reasoned about against the existing 1280×800 grid and kept within the scrolling context aside; no live
  browser screenshot was taken (not available in this run). The V01 colour scan and contrast suites pass.
- The two-step goal flow is verified with stubs only; no real `goal_create`/inbox was exercised.
