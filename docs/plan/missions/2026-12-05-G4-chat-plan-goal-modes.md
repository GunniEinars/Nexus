Delegated mission G4 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements owner mandates GOALS and DEC2 §4 and roadmap item G4): Chat / Plan / Goal modes, goal inspector, goal notifications and mobile goal controls.

Context: NEXUS desktop and mobile web app, `apps/desktop` (React 19 + TypeScript + Vite; tests `npx vitest run`, types
`npx tsc --noEmit -p .`, both from `apps/desktop`; `node_modules` is linked into every worktree, never run npm install).
Read `AGENTS.md`, `docs/design/SIGNAL_2.md` and `docs/DECISIONS.md` D53 and D60 first. TypeScript only: no Python,
no Rust, no new npm dependency.

## Fixed contract (already merged; do NOT change)

- **Types** in `apps/desktop/src/api/types.ts`: `Goal`, `GoalCriterion`, `CriterionSpec`, `GoalsInfo`,
  `GoalState`, `CriterionState`, `OwnerMessageMode` (`"message" | "plan" | "mission"`), and the goal command kinds.
- **`Bridge.goals(projectId)`** returns `{goals, schema}`. When `schema` is `"pre-v4"`, the project cannot have
  goals yet: say so, and offer nothing. `FakeBridge` reads `data.goals[projectId]`.
- **Commands** via the desktop's `submit(kind, args)`:
  - `owner_message {text, mode}`;
  - `goal_create {goal_id, title, outcome, level, criteria, priority?, depends_on?, limits?}`;
  - `goal_pause {goal, reason?}`, `goal_resume {goal}`, `goal_cancel {goal, reason?}`;
  - `goal_edit {goal, version, title?, outcome?, priority?}`;
  - `goal_review {goal, criterion, decision: "accept"|"reject", note?}`.
  - Goal ids match `/^[A-Za-z0-9_.-]{2,64}$/`. The client generates one, e.g. `G-` plus a date-time stamp plus 4
    random hex characters.
  - A submit means "accepted by NEXUS", never "done".
- **No completion control anywhere.** Completion is decided only by the supervisor's evidence gate. The UI shows
  the criteria and their evidence.
- **Untrusted text** (`evidence.output_tail`, goal titles and outcomes written by others) is rendered as plain text
  only.
- **Mobile** uses the existing signed client (`apps/desktop/src/mobile/client.ts`):
  - `GET /r/v1/projects/{id}/goals` returns the same JSON as `Bridge.goals`;
  - commands via `client.command(projectId, kind, args, {confirmed: true})` after an explicit confirmation sheet;
  - only `goal_pause`, `goal_resume` and `goal_review` are allowed remotely; create, edit and cancel are refused
    remotely by the gateway (403), so mobile must not offer them.

## Plan

Four worker tasks with these exact, non-overlapping write scopes.

### G4A (no dependencies) — goal model helpers

Scope: `apps/desktop/src/goals/model.ts`, `apps/desktop/src/goals/model.test.ts`.

Pure functions:
- `newGoalId(now, random)`.
- `validateGoalDraft(draft)`, returning error strings that mirror the backend: title and outcome 1..4000, level
  valid, 1..50 criteria, each criterion valid; an artifact path relative with no `..`; owner_review has a question;
  verify_command has a name.
- `goalProgress(goal)`, returning `{satisfied, total, stale, failed}`.
- `goalTree(goals)`: parent/child nesting, with orphans at the root.
- `stateTone(state)` for colouring.
- `goalEventsToNotifications(events)`: from `goal.state` events with state `complete` or `blocked` (payload has
  `goal_id`, `state`, `reason?`), produce `{goalId, kind: "complete"|"blocked", text, seq}`.
- `missionTextForGoal(goal)`: the mission text sent after creating a goal. It asks the principal to work toward the
  goal id and its criteria, and states that completion is decided by NEXUS's evidence gate.
- `planApprovalText(messageId)`: "Approved: execute the plan you proposed in <messageId> as a mission."

Tests cover every function, including malicious text staying a plain string.

### G4B (depends on G4A) — goal inspector and goal creation

Scope: `apps/desktop/src/goals/GoalInspector.tsx`, `apps/desktop/src/goals/GoalInspector.css`,
`apps/desktop/src/goals/GoalInspector.test.tsx`, `apps/desktop/src/goals/GoalForm.tsx`,
`apps/desktop/src/goals/GoalForm.test.tsx`.

- **`GoalInspector {bridge, projectId, submit, tasks}`**:
  - loads `goals`, polling every 5 s;
  - shows the tree, with state badge, progress ("3 of 4 criteria satisfied"), priority and blocked reason;
  - shows criteria with state and evidence (task and check for task_merged; path and sha256 for artifact; exit
    code, duration and `output_tail` for verify_command, collapsed and marked "untrusted output");
  - owner_review criteria get Accept and Reject with a note;
  - a pending state appears after any submit;
  - pause, resume and cancel with a reason; cancel needs a confirmation dialog;
  - edit title, outcome and priority using the goal's `version`.
- **`GoalForm {tasks, onSubmit(draft)}`**:
  - title, outcome and level (default `mission`);
  - a criteria builder: task_merged (a select over the snapshot's tasks), artifact (path and optional sha256),
    verify_command (name text, with a hint that it must be in the owner's allow-list in Settings), owner_review
    (question);
  - Submit is disabled while `validateGoalDraft` reports errors.
- Colours only from Signal 2 tokens (test V01 must pass).

### G4C (depends on G4A, G4B and W3C) — modes in the Principal workspace, plus notifications

Scope: `apps/desktop/src/views/PrincipalWorkspace.tsx`, `apps/desktop/src/views/PrincipalWorkspace.css`,
`apps/desktop/src/views/PrincipalWorkspace.test.tsx`, `apps/desktop/src/goals/GoalNotifications.tsx`,
`apps/desktop/src/goals/GoalNotifications.test.tsx`. In `apps/desktop/src/App.tsx`, ONLY add one
`<GoalNotifications events={project.events} onOpen={() => setSection("principal")} />` element next to the
existing `CommandToasts`. Nothing else in App.tsx.

- **Modes.** Replace the message/mission segmented control with **Chat | Plan | Goal**, keeping the existing
  conversation, starters and all existing tests (adjust the labels in them).
  - Chat sends `owner_message {mode: "message"}`.
  - Plan sends `{mode: "plan"}`, with helper text: "The principal proposes a plan (tasks, scopes, risks,
    verification) and does not start work until you approve it."
  - Keep a way to send a direct `mission` as an "Execute directly" secondary option inside Plan.
- **Approve plan.** A principal answer that follows a `plan` message gets an "Approve plan" button. It sends
  `owner_message {mode: "mission", text: planApprovalText(messageId)}` once.
- **Goal mode** shows `GoalForm`. On submit it sends `goal_create` and then
  `owner_message {mode: "mission", text: missionTextForGoal(...)}`.
- **Goals panel.** The workspace shows a collapsible "Goals" side panel with `GoalInspector`.
- **`GoalNotifications`**: toasts for `goal.state` complete and blocked events that arrive live (dedupe by seq;
  ignore events older than mount). Clicking a toast calls `onOpen`.

### G4D (depends on G4A) — mobile goal controls

Scope: `apps/desktop/src/mobile/GoalsScreen.tsx`, `apps/desktop/src/mobile/GoalsScreen.test.tsx`, and in
`apps/desktop/src/mobile/main.tsx` ONLY the route `goals` (`/app/p/<id>/goals`) plus its rendering. In
`apps/desktop/src/mobile/ProjectHome.tsx`, ONLY add one link to it.

- A list of goals with state, progress and blocked reason, and criteria with state.
- Pause, Resume, and Accept/Reject for owner_review. Each goes through the existing confirmation sheet pattern
  (see `ControlsScreen.tsx`) and `{confirmed: true}`.
- Shows "accepted, not yet executed" after a submit.
- No create, edit or cancel.
- Handles `MobileError` kinds through the shared error helper.

## Acceptance for the whole mission

- `npx tsc --noEmit -p .` is clean.
- `npx vitest run` passes fully, including the V01 colour and contrast tests, on the integrated main.
- Each task is merged by the normal review lifecycle.
