# R8B — Goal hierarchy and limits qualification driver (GL3, GL6)

## What changed

- `docs/operations/probes/goals_drive.mjs` (new) — native-lane qualification driver for the NEXUS goal hierarchy,
  limits and the cancel path in the **real** desktop build. Over CDP on the loopback port only it:
  1. opens **Principal → Goal** mode, fills the real `GoalForm` and first exercises the D26 refusal (`bad mandate`
     → inline error, `Create goal` disabled, no command);
  2. creates a parent goal (mandate `APPR4`, `max_continuations=2`, an `owner_review` criterion) and a child goal
     under it;
  3. checks the goal tree nests the child under the parent, and the inspector shows the mandate, the limit and the
     complete usage block (each field a value or the exact text `not reported by the API`, recorded per field);
  4. cancels the child then the parent through the inspector's `Cancel goal` dialog, and checks both show
     `cancelled`. A `finally`-style cleanup retries both cancellations even after an earlier check failed.
  It prints one JSON object last (`nonce`, `ok`, `goals`, `checks`, `screenshots`) and exits 0 only when every
  check passed. Uses only Node ≥ 22 built-ins (`WebSocket`, `fetch`, `fs`, `path`, `crypto.randomUUID`).
- `tests/test_drivers_syntax.py` — appended `docs/operations/probes/goals_drive.mjs` to `DRIVERS` (one entry, as
  the file's comment asks). No other change.
- `reports/R8B.md` (this file).

No protected file, runtime code, `package.json`/lockfile, Cargo file, or desktop source was touched. No new
dependency.

## Flow and checks

1. **Open** `Principal`, ensure the context panel and the Goals panel are open, read the baseline goal ids.
2. **Valid draft** (`title`, `outcome`, level `worker`, one `owner_review` criterion) enables `Create goal`.
3. **Refusal (D26):** with that valid draft, type mandate `bad mandate`. The inline error must appear
   (`aria-invalid=true`, `#gf-mandate-error`), `Create goal` must be disabled, and a forced attempt (click of the
   disabled button plus `form.requestSubmit()`, which runs the form's own guarded handler) must submit nothing:
   no goal with this run's nonce title appears after 7 s (longer than the 5 s inspector poll) and the creation
   status is unchanged. Screenshot `goals-refusal.png`.
4. **Create parent** with mandate `APPR4` and `max_continuations=2`; wait for the goal in the tree and for the
   "accepted by NEXUS" status naming its id.
5. **Create child** (level `task`, the parent selected from the form's `Parent goal` options, same mandate/limit,
   its own `owner_review` criterion); wait for the goal and status. Screenshot `goals-created.png`.
6. **Tree:** the child article must be inside the parent's `ul.gi-children`; levels `worker` and `task` are read
   from the inspector. Screenshot `goals-tree.png`.
7. **Inspector:** mandate row `APPR4`; limit row `max_continuations` = `2`; all five usage rows
   (`continuations_used`, `continuation_cooldown_s`, `no_progress_limit`, `no_progress_streak`,
   `next_eligible_utc`) present and each either a value or `not reported by the API`; the run records which.
   Screenshot `goals-inspector.png`.
8. **Cancel child, then parent**, each through `Cancel goal` → `role=dialog` `aria-label="Cancel goal <id>"` →
   `Confirm cancel`, waiting (45 s) for `data-state="cancelled"`. Both states are re-read at the end. Screenshot
   `goals-cancelled.png`.

All waits are bounded (15–90 s) and CDP calls time out after 60 s. Text read from the page is only passed back as
JSON data; page functions receive JSON-serialized arguments and never evaluate page text as code. The CDP target
must be a `page` whose `webSocketDebuggerUrl` is `ws:` on `127.0.0.1`/`localhost` **and** the same numeric port.

## Selectors used (source file:line)

| Purpose | Selector / text | Source |
| --- | --- | --- |
| Open Principal | nav button whose text starts with `Principal` | `apps/desktop/src/App.tsx:47`, `:267` |
| Send-as mode group / Goal button | `[aria-label='Send as'] button` text `Goal` | `views/PrincipalWorkspace.tsx:545-552` |
| Goals panel toggle / body / inspector | `.pw-goals-toggle`, `#pw-goals`, `.gi` | `views/PrincipalWorkspace.tsx:609`, `:615`; `goals/GoalInspector.tsx:640` |
| Goal form | `form.gf` | `goals/GoalForm.tsx:215` |
| Title / Level / Outcome | `#gf-title`; label span `Level` → select; label span `Outcome` → textarea | `GoalForm.tsx:219`, `:222-224`, `:259-261` |
| Parent select | `select[aria-label='Parent goal']` | `GoalForm.tsx:229` |
| Mandate + inline error | `input[aria-label='Mandate']`, `aria-invalid`, `#gf-mandate-error` | `GoalForm.tsx:246-251`; message `model.ts:19` |
| Limit input | `input[aria-label='Max continuations']` (from `LIMIT_LABELS`) | `GoalForm.tsx:267-269`; `model.ts:44-52` |
| Criterion builder | `Add criterion`; `[aria-label='Criterion 1 kind']`, `[aria-label='Criterion 1 question']` | `GoalForm.tsx:294`, `:308`, `:357` |
| Create / disabled guard | `form.gf button[type='submit']`, `disabled={errors.length > 0 …}` | `GoalForm.tsx:377`; handler guard `:191` |
| Goal card / state / level | `article.gi-goal[data-goal-id]`, `data-state`, `.gi-level-badge` | `GoalInspector.tsx:441`, `:452` |
| Mandate / limit / usage rows | `[data-spec-key='mandate'] dd`, `[data-limit-key=…] dd`, `[data-usage-key=…] dd` | `GoalInspector.tsx:160-173`, `:465`; helpers `model.ts:397-449` |
| Child nesting | `li.gi-goal-item > ul.gi-children` | `GoalInspector.tsx:631-637` |
| Cancel | button text `Cancel goal`; `[role=dialog][aria-label="Cancel goal <id>"]`; `Confirm cancel` | `GoalInspector.tsx:565`, `:602`, `:622` |
| Creation status / mission failure | `.pw-goal-status[role=status]`, `.pw-goal-mission[role=alert]` | `PrincipalWorkspace.tsx:569`, `:576` |
| Goal id generation | `newGoalId` (client-side) | `PrincipalWorkspace.tsx:336`; `model.ts:156` |
| Parent level rule | server refuses a child at a level not strictly below its parent | `store.py:461-466`; form filter `GoalForm.tsx:120-133` |
| Driver invocation contract | wrapper passes only CDP port and out dir to `node` | `docs/operations/probes/qualify_w3_ui.py:25`, `:40` |

## Decisions made alone (and why)

1. **Parent level `worker`, child level `task` (not the assignment's level `task` for the first goal).** The
   parent rule is strict: `store.create_goal` refuses a child whose level is not strictly below the parent
   (`store.py:465-466`), and `GoalForm.parentOptions` only offers strictly higher levels
   (`GoalForm.tsx:120-133`; `LEVELS` order `project, mission, worker, task`). A goal created at level `task` can
   therefore never have a child, so the two goals the assignment requires cannot both exist with the first at
   `task`. I created the first goal at `worker` and the child at `task`: the smallest legal step, it keeps the
   requested `task` level in the tree, and it exercises the hierarchy exactly as the UI allows. The alternative —
   injecting a non-offered parent into the DOM — would not be the legitimate path.
2. **Criterion `owner_review`, not `artifact` or `task_merged`.** The form offers criteria that need no task
   (`artifact`, `owner_review`; `verify_command`). An `artifact` criterion for an existing file is satisfied by the
   evidence gate and would **complete** the goal (removing its `Cancel` control) while the driver is still running.
   `owner_review` needs no task and stays `pending` until the owner reviews it, so the goal remains `active` and
   cancellable. This also avoids touching any existing task (the assignment said never to name a merged task).
3. **Identify goals by a per-run nonce in the title, not by id.** `GoalForm` never takes an id; the client
   generates it (`PrincipalWorkspace.createGoal` → `model.newGoalId`). Following the assignment's "otherwise record
   the server-assigned id from the UI", the driver reads the id from the inspector card whose title carries the
   nonce, and cross-checks it against the "accepted" status text. The nonce also makes every check/marker
   unambiguous with any pre-existing goal (R8A's marker rule).
4. **Refusal proof uses a valid draft first.** With only a bad mandate and an otherwise invalid form, the disabled
   `Create goal` would prove nothing. The driver fills a valid draft, confirms `Create goal` is enabled, then types
   `bad mandate`; only the mandate error remains, and the disabled button plus the form's own guarded submit
   handler must submit nothing.
5. **No hand-off control exists; creation still messages the principal.** Goal mode has no checkbox or "send as
   mission" option (the driver asserts zero checkboxes in `.pw-goal-dock`). However,
   `PrincipalWorkspace.createGoal` unconditionally submits an `owner_message` with `mode: "mission"` after
   `goal_create` (`PrincipalWorkspace.tsx:360`), and there is no UI control to suppress it. The driver cannot
   omit that without changing desktop code (out of this task's scope); it is recorded as a precondition and
   limitation below. Both created goals are cancelled within the same run.
6. **Cancellation order and cleanup.** Child first, then parent, as specified. Both ids are pushed onto `created`
   before the create click, so the `finally` block can find them by nonce title and retry even after a read
   failure. Goals the run did not create are never touched.
7. **Screenshot failures count as failed checks** (a missing artifact is not "pass with a note").

## Commands run and results

All Python commands used `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset. Nothing was launched: the driver was
**not** run against a live desktop here (the task rules forbid launching the desktop or connecting a driver); only
static and suite checks were run.

1. `node --check docs/operations/probes/goals_drive.mjs` → **exit 0** (re-run after the last edit).
2. `python -m pytest tests/test_drivers_syntax.py -q` → **2 passed in 0.50s**, `PYTEST_EXIT=0`.
3. Whole suite, first run (same working-tree content, head `a23dc8a` + uncommitted changes):
   `python -m pytest -q` → **1 failed, 1284 passed, 10 xfailed, 1 warning in 594.43s**, exit 1.
   The failure was `tests/test_mode1_preview.py::test_low_worker_uses_its_runs_broker`
   (`heavy_release.result.released` was `False`), unrelated to this change (it touches no runtime code). DECISIONS
   D85 records this exact test as load-sensitive: it "failed once while two real workers were running … passed 3
   of 3 alone and in the next full run."
4. `python -m pytest "tests/test_mode1_preview.py::test_low_worker_uses_its_runs_broker" -q` → **1 passed in
   16.19s**, exit 0.
5. Whole suite on the final code head `223a753`:
   `python -m pytest -q` → **1285 passed, 10 xfailed in 547.21s (0:09:07)**, `PYTEST_EXIT=0`.

### Heavy lane

The mandated acquire command was attempted before the first whole-suite run:

```
C:/Users/goe/AppData/Local/Microsoft/WindowsApps/PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0/python.exe
  C:/Users/goe/.dcc/runtime/50b7f0bcfe0f/src/command_center/orch.py heavy acquire --package R8B --summary "..."
```

The privacy guard refused it before it ran (`CONTENT-FREE GUARD (WORKFLOW 4.2): this call touches a protected
location (recursive enumeration of the user profile root …)`). Per the hard rules I did not work around the guard.
No lane was held, so nothing was released; the suites were run directly. This is the same process-discipline gap
R8A reported and needs the principal's attention on the lane.

## Native-lane command for the principal

Preconditions: a freshly built `apps/desktop/src-tauri/target/release/dcc-desktop.exe`; the desktop is on a project
whose store is schema v4 (the Goals panel must not say "pre-v4"); the project supervisor is running so the queued
`goal_create`/`goal_cancel` commands are applied; and **a principal activation caused by the two mission messages
this build sends on creation is acceptable** (see decision 5) — stop the supervisor or disable auto-activation if
it is not.

```powershell
python docs/operations/probes/qualify_w3_ui.py dcc-auto <OUT_DIR> goals_drive.mjs
```

The wrapper launches the built desktop on the native lane (its own `QUALW3UI` package lock), waits, then runs
`node docs/operations/probes/goals_drive.mjs <cdp-port> <OUT_DIR>` and passes the driver's exit code through.

Expected artifacts in `<OUT_DIR>`: `goals-created.png`, `goals-tree.png`, `goals-inspector.png`,
`goals-refusal.png`, `goals-cancelled.png`. The driver prints one JSON object last (`nonce`, `ok`, `goals`,
`checks`, `screenshots`) and exits 0 only when every check passed. The two created goals remain in the tree in
state `cancelled` (the UI has no delete command); their titles contain `R8B parent/child r8b-<uuid>`.

## Limitations / open questions

- **Not executed live here.** Only `node --check` and the repository suites were run; the driver's CDP behaviour
  against the real build is what the principal's native run qualifies. Selector and flow logic were traced against
  the component sources listed above.
- **Creation messages the principal.** `createGoal` always sends a mission `owner_message`; there is no control to
  avoid it (decision 5). The driver cannot change that in its write scope.
- **Creation is not idempotent.** A failed run still leaves two `cancelled` goals (with the run's nonce in their
  titles) in the project store; they are visible in the tree and harmless, but they accumulate.
- **Usage fields are API-dependent.** The current API does not report the usage fields, so the inspector will show
  `not reported by the API` for all five; the driver accepts a future real value too and records the exact state in
  its result.
- **Level deviation** (decision 1) is forced by the parent-level rule; a future change that allowed a `task` parent
  would let the driver match the assignment literally.
- **Cancellation depends on the supervisor tick.** The driver bounds the wait at 45 s per goal; a stopped supervisor
  leaves the goals active and the run fails, which is the honest outcome.
