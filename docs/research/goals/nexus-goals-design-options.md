# NEXUS Goals — design options (GL2–GL9)

Date 2026-12-05. Inputs:
- the GOALS mandate (`docs/product/mandates/2026-12-05-GOALS-persistent-goals-autonomous-completion.md`);
- `docs/research/goals/codex-goals.md`;
- `docs/ARCHITECTURE.md`;
- DECISIONS D35–D52;
- `src/command_center/orch.py`, `commands.py` and `store.py`;
- `docs/plan/NEXUS_ROADMAP.md`;
- `docs/product/REQUIREMENTS.md`.

This is a proposal. Nothing here is implemented. File and line references are to the working tree at commit `3958008`.

Binding constraints:
- one authoritative supervisor and store, with no second orchestrator;
- stdlib Python and Windows;
- tests use stubs only (D26: every gate needs a legitimate-path test);
- goals never raise reasoning effort, change provider or authorize spend (GL8, D47);
- no new billed route without the owner (C3).

## 1. What NEXUS already provides (verified in the source)

| Mandate need | Existing mechanism | Where |
|---|---|---|
| Durable owner objective | `owner_message` command with `mode: mission`, stored under `<state>/missions/<id>.md` and as an `owner_messages` row (`queued → delivered → answered/failed`) | `commands.py:24,131`; `orch.py` `deliver_owner_text` (1575); `store.py` migration 1–2 |
| Idempotent, provenance-bound owner commands | `commands` inbox, executed only by the supervisor under `state.lock`. States: `accepted → executing → succeeded/failed/rejected`. `issued_by` is desktop/cli/device | D35, D36, D49; `commands.py` |
| Single orchestrator / single writer | One supervisor per project (`supervisor.pid`). The registry is mutated only under `StateLock`. `save_tasks` commits tasks and `task.*` events in one `BEGIN IMMEDIATE` | `orch.py` `tick` (984), D35 |
| No competing principals | The architect lease: one holder, headless or interactive. `maybe_activate_architect` only starts one when the lease is free | `orch.py:1213` |
| Event-driven wake of the principal | `TRIGGER_KINDS` (`worker_done, worker_stopped, worker_failed, dispatch_failed, supervisor_error, worker_overrun, owner_instruction, auth_route_mismatch, task_cancelled`). Delivery acknowledges the owner wake (D37) | `orch.py:95`, D37, D38 |
| Work decomposition with dependencies | Tasks with `depends_on`. Only `MERGED` satisfies a dependency. Priority and write scopes (D25) | `orch.py:89-93, 1054-1083` |
| Worker retry and failure guards | Fast-fail auto-retry (`exit≠0` and `< fast_fail_seconds`, `max_auto_retries` 3, backoff `[120,600,1800]` s) → `RETRY_WAIT → CONTINUE` | `orch.py:1035-1050` |
| Stall, timeout, overrun | Owned Job Object; `stall_seconds` (no log growth **and** low job CPU); `task_timeout_seconds`; `worker_overrun_hours` notice | D34; `orch.py:836-880, 1186-1210` |
| Principal-level loop cap | `architect_max_activations_per_day` (12) for the whole project; `AUTH_HOLD` stops activations on an auth-route mismatch | `orch.py:1216-1235` |
| Pause, drain, stop, emergency stop, cancel | Commands; emergency stop holds dispatchable tasks and cancels the principal | `commands.py:83-130` |
| Session continuity | `--resume <architect_session>`; `new_principal_session` | `orch.py:1257`; D41 |
| Usage data | `usage.observed` events with tokens and `cost_basis` from both normalizers | `normalize_claude.py:306-322`, `normalize_kilo.py:130`, `contracts.py:46` |
| Fixed effort defaults | `execution {}` passes no flag. Changes only via `set_execution` (owner) | D46, D47, D50 |
| Recovery | An interrupted `executing` command is marked `failed` and never re-run; runners survive supervisor restarts; promotion is test-gated | D35, D16 |
| Remote control tiers | Gateway tiers emergency / standard / restricted | D52 |

## 2. Precise gaps

1. **No goal entity.**
   - A mission is free text. `owner_messages.state = answered` means "an activation produced a result", not
     "objective achieved".
   - There are no fields for outcome, criteria, scope, constraints, limits, iteration policy, blocked-stop condition
     or responsible agent.
2. **No link between work and objective.**
   - Tasks have no mission or goal field.
   - `events.mission_id` exists in the schema (`store.py:34`) and in `contracts.make_event`, but nothing fills it.
3. **Missions stop silently.**
   - The principal is woken only by `TRIGGER_KINDS`, and `architect_run_ended` is informational.
   - If an activation ends with nothing dispatched and no trigger pending, an unfinished mission stays unfinished with
     no event, notification or continuation.
4. **No progress evidence or no-progress detection above the worker process.**
   - Worker guards look at process liveness and log/CPU activity, not at objective progress.
   - `NEEDS_FIX → CONTINUE` cycles are unbounded.
   - Repeated equivalent failures across attempts or tasks are not recognised.
5. **No per-objective budget.**
   - `usage.observed` events are recorded but never aggregated or enforced.
   - The only cap is the project-wide daily activation count.
6. **No completion gate.**
   - `MERGED` is the only machine-checked fact.
   - Worker test receipts are `provider_reported` (D41).
   - Principal review (D8) is not recorded as a structured verdict tied to an objective.
7. **No owner goal controls.**
   - There are no goal command kinds, goal API endpoints or notifications.
   - `commands.validate` accepts only `str`/`int` arguments; criteria need a list of objects.
8. **No mandate link.**
   - The mandate registry (`MANDATES.md`, `REQUIREMENTS.md`) is documentation only, with nothing to reference from
     executable work.

## 3. Common elements (all options)

- **Store:** schema v4 migration in `store.py`, with the existing backup-before-migrate. All goal mutations go into the
  same `BEGIN IMMEDIATE` transaction as the task registry (`Store.commit_registry`) together with `goal.*` events, so
  goal and task state cannot diverge.
- **Single writer:** only the supervisor process writes goal state, inside `tick` under `state.lock`.
  - Owners write through the command inbox.
  - The principal writes through `orch goal …` CLI subcommands, which take `state.lock` like `orch set` does today.
- **Continuation transport:** a new trigger kind `goal_continue` (added to `TRIGGER_KINDS`). It wakes the *existing*
  principal through the *existing* lease and activation path. The composed prompt gets a "Goals" section built from
  the DB (outcome, criteria with evidence status, budget used and remaining, last blockers), like D36 owner messages.
  There is no new process, loop or scheduler.
- **Untouched by goals:** effort, model, provider, advisor and `architect_extra_args`. A test asserts that a
  goal-triggered activation's argv equals a normal activation's argv.
- **Evidence provenance**, reusing D41/D44 vocabulary:
  - `supervisor_measured` (NEXUS ran or observed it) and `owner_confirmed` can satisfy a criterion.
  - `provider_reported` (worker claim) and `principal_reported` cannot satisfy a criterion on their own.
- **Notifications:** new event kinds `goal.completed`, `goal.blocked`, `goal.budget_exhausted`,
  `goal.review_required`, `goal.stalled`. They have `visibility: owner` and feed the desktop toast and Mobile (push
  later under R4).

---

## Option A — "Goal ledger on missions" (minimal)

Goals are one level (mission). The principal stays the only actor that plans, and the supervisor only adds
continuation and gating.

**Data model (v4):**

```sql
CREATE TABLE goals (
  goal_id TEXT PRIMARY KEY, title TEXT NOT NULL, outcome TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('draft','active','paused','blocked','budget_exhausted',
                                       'verifying','review','complete','cancelled')),
  priority INTEGER NOT NULL DEFAULT 50, message_id TEXT,             -- originating owner_messages row
  criteria_json TEXT NOT NULL, limits_json TEXT NOT NULL, usage_json TEXT NOT NULL DEFAULT '{}',
  no_progress INTEGER NOT NULL DEFAULT 0, last_progress_seq INTEGER, continuations INTEGER NOT NULL DEFAULT 0,
  blocked_reason TEXT, version INTEGER NOT NULL DEFAULT 1, created_by TEXT NOT NULL,
  created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL);
```

Tasks get `goal_id` in `record_json`.

**Lifecycle:**

```
draft → active ↔ paused
active → blocked | budget_exhausted
active → verifying → complete, or back to active if a gate fails
any → cancelled
```

**Continuation:** emit `goal_continue` when the conditions in Option B §B4 hold (same rules, one level).

**Completion:** a principal `orch goal claim-complete` moves the goal to `verifying`. The supervisor then checks
`criteria_json` (kinds `task_merged`, `artifact`, `owner_review`) and moves it to `complete` or back to `active`.

**Commands:**
- `goal_create`, `goal_update`, `goal_pause`, `goal_resume`, `goal_cancel`, `goal_set_budget`, `goal_review`;
- `GET /v1/projects/{id}/goals[/{gid}]`.

**Codex:** as Option B §B7.

**Risks:**
- No hierarchy (GL3 unmet).
- Criteria in JSON are not individually auditable or queryable.
- No supervisor-run verification, so "tests pass" stays a claim.
- Likely needs a migration again soon.

**Cost:** smallest, about one schema migration, roughly 400 lines and tests.

---

## Option B — "Goal tree over the existing task lifecycle" (recommended)

A goal is a durable node in a tree:
- **project objective** → **mission goal** (principal) → **worker goal** → **task objective**.

Worker and task goals are thin: a worker or task goal *is* an existing task, with its objective, criteria and limits
as columns, so no parallel task concept exists. Continuation responsibility follows the existing authority split:
- the principal continues mission and project goals;
- the existing worker machinery (auto-retry, CONTINUE prompts written by the principal) continues task goals;
- the supervisor only decides *whether* a continuation is due and gates completion.

### B1. Data model (schema v4)

```sql
CREATE TABLE goals (
  goal_id TEXT PRIMARY KEY,                     -- G-<stamp>; task-level goals use the task id ('T:<task_id>')
  parent_goal_id TEXT REFERENCES goals(goal_id),
  level TEXT NOT NULL CHECK (level IN ('project','mission','worker','task')),
  task_id TEXT,                                 -- set for level worker/task: the registry task that carries it
  title TEXT NOT NULL,
  outcome TEXT NOT NULL,                        -- desired end state, verbatim from the owner (never rewritten)
  scope_json TEXT NOT NULL DEFAULT '{}',        -- authorized repos/paths (reuses D25 write_scope syntax), tools
  constraints_json TEXT NOT NULL DEFAULT '[]',  -- must-not-regress statements, linked criteria ids
  iteration_policy TEXT,                        -- how to choose the next step (free text, shown to the agent)
  blocked_stop TEXT,                            -- when to stop and report (free text) + mechanical guards below
  responsible_role TEXT NOT NULL CHECK (responsible_role IN ('owner','principal','worker')),
  responsible_agent TEXT,                       -- harness/adapter id (claude-code, kilo, codex, ...) or null
  state TEXT NOT NULL CHECK (state IN ('draft','active','waiting','paused','blocked','budget_exhausted',
                                       'verifying','review','complete','cancelled')),
  priority INTEGER NOT NULL DEFAULT 50,
  mandate_ref TEXT,                             -- REQUIREMENTS id(s), e.g. 'GL3' (enduring requirement this serves)
  message_id TEXT,                              -- originating owner_messages row (full objective text preserved)
  limits_json TEXT NOT NULL DEFAULT '{}',       -- see B5
  policy_json TEXT NOT NULL DEFAULT '{}',       -- no_progress_limit, repeat_failure_limit, fix_cycle_limit,
                                                -- cooldown_s, inactivity_hours, require_owner_review
  continuation_seq INTEGER NOT NULL DEFAULT 0,
  progress_mark INTEGER,                        -- store seq of the last progress evidence seen
  no_progress INTEGER NOT NULL DEFAULT 0,
  failure_sig TEXT, failure_repeat INTEGER NOT NULL DEFAULT 0,
  blocked_reason TEXT, next_eligible_utc TEXT,
  version INTEGER NOT NULL DEFAULT 1,           -- optimistic concurrency for owner edits (Codex goal_id pattern)
  created_by TEXT NOT NULL, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL, closed_utc TEXT);
CREATE INDEX goals_parent ON goals(parent_goal_id); CREATE INDEX goals_state ON goals(state, priority);

CREATE TABLE goal_dependencies (goal_id TEXT NOT NULL REFERENCES goals(goal_id),
  depends_on TEXT NOT NULL REFERENCES goals(goal_id), PRIMARY KEY (goal_id, depends_on));

CREATE TABLE goal_criteria (
  criterion_id TEXT PRIMARY KEY, goal_id TEXT NOT NULL REFERENCES goals(goal_id), ord INTEGER NOT NULL,
  text TEXT NOT NULL,                           -- measurable statement as the owner wrote it
  kind TEXT NOT NULL CHECK (kind IN ('task_merged','verify_command','artifact','child_goals',
                                     'principal_review','owner_review','manual')),
  spec_json TEXT NOT NULL DEFAULT '{}',         -- e.g. {"command_id":"pytest"} (allow-listed), {"path":..}
  required INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL CHECK (state IN ('unverified','claimed','satisfied','contradicted','stale','waived')),
  evidence_seq INTEGER, evidence_commit TEXT, provenance TEXT, verified_utc TEXT);

CREATE TABLE goal_continuations (               -- audit + idempotency of every continuation
  goal_id TEXT NOT NULL REFERENCES goals(goal_id), seq INTEGER NOT NULL, reason TEXT NOT NULL,
  event_id TEXT, activation TEXT, decided_utc TEXT NOT NULL, ended_utc TEXT,
  outcome TEXT CHECK (outcome IN ('progress','no_progress','blocked','failed','superseded')),
  progress_from INTEGER, progress_to INTEGER, tokens INTEGER, PRIMARY KEY (goal_id, seq));
```

- The task `record_json` gets `goal_id`.
- The store fills `events.mission_id` with the root mission goal id, so usage and evidence events can be aggregated
  per goal with one indexed query (add `CREATE INDEX events_mission ON events(mission_id, seq)`).
- Limits and usage are computed from events, never typed in by an agent.

### B2. Lifecycle state machine (supervisor-enforced transition table, roadmap F5)

```
            owner create (mode goal) / principal propose (mode plan)
                         |
                       draft --owner confirm--> active <-----------------------------+
                                                 |  ^                                  |
                    linked work in flight        |  | linked work ended (event)        |
                                                 v  |                                  |
                                              waiting                                  |
     owner pause (any non-terminal) ---------> paused --owner resume------------------>+
     guard tripped (B4) ---------------------> blocked --owner resume / unblock ------>+
     limit reached (B5) ---------------------> budget_exhausted --owner raises limit-->+
     principal claim-complete / all children complete --> verifying
                                    verifying --gate fails--> active (criterion contradicted/stale, reason recorded)
                                    verifying --gates pass, owner review required--> review
                                    verifying --gates pass, no owner review--------> complete
                                    review --owner accept--> complete ; review --owner reject + note--> active
     owner cancel (any non-terminal) --> cancelled          terminal: complete, cancelled
```

Who may make each transition:

| Actor | Transitions |
|---|---|
| Supervisor | `active ↔ waiting`, `→ blocked`, `→ budget_exhausted`, `verifying → active/review/complete` |
| Principal (CLI) | `draft` creation (plan mode); `claim-complete` (`active → verifying`); `report-blocker`. A blocker report counts toward `blocked` but does not set it, mirroring Codex's 3-turn rule but measured by the supervisor |
| Owner (commands) | confirm, pause, resume, cancel, edit (`version` check), budget, review, waive |

Worker agents never change goal state. Their done file is evidence input only.

The parent rule: a parent cannot enter `verifying` while a required child is non-terminal. A cancelled child
contradicts a `child_goals` criterion unless the owner waives it.

### B3. Continuation rules (event-driven, evaluated once per tick under `state.lock`)

**Mission or project goal G.** The supervisor emits at most one `goal_continue` event per tick for the
highest-priority eligible goal. The idempotency key is `goal_continue:<G>:<continuation_seq+1>`. All of these must
hold:

1. `G.state = active`, and no ancestor is paused, blocked or cancelled.
2. Project dispatch is not `PAUSE`, `DRAIN` or `AUTH_HOLD`.
3. All `goal_dependencies` are complete.
4. **No linked work is in flight:** no task of G's subtree is `RUNNING/READY/CONTINUE/RETRY_WAIT`. Otherwise G is
   `waiting`, and the task's own trigger events will wake the principal.
5. **No other trigger is pending:** a pending `TRIGGER_KINDS` event will wake the principal anyway, and the goal
   section is attached to that activation. This prevents duplicate prompting.
6. The lease is free and the daily activation cap is not reached (existing).
7. `now ≥ next_eligible_utc`. The cooldown grows `cooldown_s × 2^no_progress`, capped.
8. Limits remain (B5).
9. **Progress evidence since the last continuation:** a store event with `seq > progress_mark` of a progress kind:
   - a task state change to `ACCEPTED/MERGED`;
   - a new head commit on a linked branch;
   - a `test.result` or criterion state change;
   - a child goal reaching `complete`;
   - an owner message or goal edit.

   With no progress:
   - the first time, one continuation is still allowed, because the previous activation may have planned work;
   - later, `no_progress += 1`;
   - at `policy.no_progress_limit` (default 3) the goal becomes `blocked` with reason `no_progress`.

When the continued activation ends (`architect_run_ended`), the supervisor closes the `goal_continuations` row with
the measured outcome:
- `progress_from/to` seqs;
- tokens from `usage.observed` of that run (D44 run id).

**Task-level goals:** no new continuation.
- The existing auto-retry, stall and timeout handling stays as is.
- Add `fix_cycle_limit` (default 3): `NEEDS_FIX → CONTINUE` cycles per task. When it is reached, the task goes to
  `HOLD` with reason `fix_cycles` and the parent goal records a blocker.
- Add the **repeated-failure signature**: `sha256(kind, ended_by, error class, failing test ids)` over
  `worker_failed`/`dispatch_failed`. The same signature `repeat_failure_limit` times (default 3) within a goal blocks
  the goal with the signature shown.
- **Circular attempt detection:** a new task in the same goal whose spec hash (`prompts/<id>.md`, normalized) equals
  that of a previously failed or cancelled task in the goal counts as a repeat of that failure signature.

**Inactivity:** an active goal with no event in its subtree for `inactivity_hours` gets a `goal.stalled` notification
once. It does not get a continuation, because inactivity with nothing in flight is already rule 9's territory.

**Concurrency:**
- Exactly one principal (lease) and one supervisor (pid file), and decisions are made inside the locked tick, so two
  continuations for the same goal cannot be produced.
- The idempotency key makes a re-run tick harmless.
- Owner edits use `expected_version`. A stale edit is `rejected` (409 equivalent).
- Owner messages that arrive while a goal continuation is pending are delivered in the same activation, so the
  instructions arrive together and never compete.

### B4. Completion evidence gates (evaluated by the supervisor in `verifying`)

| Kind | Satisfied when | Provenance |
|---|---|---|
| `task_merged` | the named task is `MERGED` **and** `git merge-base --is-ancestor <head> <base>` holds in the integration checkout | supervisor_measured |
| `verify_command` | an **allow-listed** command (`command_center.json` `verify_commands`, e.g. `{"pytest": ["python","-m","pytest"]}`) run by the supervisor's verifier in a Job Object, with a timeout, in a clean worktree at the current base head, exits 0. Recorded as `test.result` with the commit. The verifier is a supervisor-launched owned process like a worker run, never inside the tick lock | supervisor_measured |
| `artifact` | the path exists at `<commit>:<path>` and, if given, the sha256 matches | supervisor_measured |
| `child_goals` | every required child goal is `complete` | derived |
| `principal_review` | a structured `orch goal review --criterion … --verdict pass --note` by the principal (D8 review becomes a record) | principal_reported (**necessary, never sufficient alone**: a goal needs at least one supervisor_measured or owner_confirmed criterion) |
| `owner_review` / `manual` | owner command `goal_review accept` | owner_confirmed |

**Staleness:** a `verify_command` or `artifact` criterion verified at commit C becomes `stale` when the base head
moves past C, and must be re-verified before `complete`. A worker's done-file test receipt can move a criterion only
to `claimed`. A goal is never completed because an agent says so (GL5).

### B5. Limits (budget) — measured, enforced, never auto-raised

`limits_json` keys, all optional, with a project default in `config.json` `goal_defaults`:
- `max_continuations`
- `max_principal_activations`
- `max_worker_runs`
- `max_tokens` — sum of `usage.observed` input + output for runs attributed to the goal subtree
- `max_cost` — only where `cost_basis` is reported; never estimated as fact
- `max_wall_hours`
- `deadline_utc`

Attribution rules:
- A worker run belongs to its task's goal.
- A principal activation belongs to the goal(s) named in its `goal_continue` events.
- An owner-message activation is attributed to no goal and is labelled as such.

At a limit, in the same transaction:
- the goal becomes `budget_exhausted` and a notification is sent;
- no new continuation or dispatch happens for its subtree (its READY tasks get `HOLD`);
- running work is **not** cancelled; the owner decides.

Raising a limit is the owner command `goal_set_limits`. It is a restricted tier on Mobile until passkey step-up (D52),
because it authorizes spend. Limits never touch `execution`, model or provider.

### B6. Owner commands and API

New `commands.KINDS` entries. The validator gains `list`/`dict` argument types with size caps.

| Command | Arguments | Gateway tier |
|---|---|---|
| `goal_create` | `level, title, outcome, criteria[], parent?, priority?, scope?, constraints?, iteration_policy?, blocked_stop?, responsible?, limits?, policy?, mandate_ref?, mode: goal\|plan` | standard |
| `goal_update` | `goal, expected_version, fields…`. The outcome edit is kept as history and announced to the principal like Codex's `objective_updated` | standard |
| `goal_set_priority` | | standard |
| `goal_pause` | | emergency |
| `goal_resume` | | standard |
| `goal_cancel` | | emergency |
| `goal_set_limits` | | restricted remotely |
| `goal_review` | `accept\|reject, note` | restricted remotely for accept |
| `goal_waive_criterion` | | restricted |

- **Reads:** `GET /v1/projects/{id}/goals` (tree, state, progress, limits used and remaining) and `/goals/{gid}`
  (criteria with evidence links, continuations, blockers, usage, linked tasks and diffs). `goal.*` events go through
  the existing SSE.
- **Principal CLI:** `orch goal show|propose|link-task|claim|claim-complete|report-blocker|review`.
- **Principal workspace modes:**
  - **Chat** = `owner_message mode=message`;
  - **Plan** = `goal_create mode=plan`: the principal is asked to return criteria and decomposition as a `draft`
    for owner confirmation;
  - **Goal** = `goal_create mode=goal`, active on creation.

  Desktop and Mobile render the same API.
- **Mandate link:** `mandate_ref` points to REQUIREMENTS ids. Enduring requirements stay in the registry, and goals
  are finite executions that cite them (GL7).

### B7. Native Codex goals (if a Codex adapter exists; GL9)

- A Codex-backed **task** with `native_goal: true` runs `codex app-server`.
  - The adapter maps the task objective and the criteria text to `thread/goal/set {objective, tokenBudget, origin}`.
  - `tokenBudget = min(task, goal remaining)`.
- **Ownership:** the native goal owns turn continuation *within one run*. NEXUS owns cross-run continuation, criteria,
  limits and completion. The supervisor issues no CONTINUE and no `goal_continue` for that task while
  `thread/goal/updated` reports `active`.
- **Mapping** (from `codex-goals.md` §11):

  | Native status | NEXUS result |
  |---|---|
  | `complete` | `WORKER_DONE` (claim only) |
  | `blocked` | `WORKER_FAILED` |
  | `budget_limited` | `WORKER_STOPPED` |
  | `usage_limited` | billing hold |

- **NEXUS pause or cancel:** `thread/goal/set status=paused`, then `turn/interrupt`, with the Job Object as fallback.
- Native `tokensUsed` is recorded as `provider_reported` usage.
- Gated on the U3 adapter qualification and an owner billing authorization.

### B8. Survival (GL7)

- Everything is in the project SQLite.
- The activation prompt is recomposed from the DB every time, so goals survive:
  - `new_principal_session`;
  - compaction (the full outcome and criteria are re-injected, as Codex does);
  - desktop closure;
  - supervisor restart (`goal_continue` idempotency; an open `goal_continuations` row without a run end is closed
    `failed` at start, like D35 commands).
- The schema migration is backed up and rollback-able.

### B9. Risks

- **Complexity:** four levels, and a criteria engine.
  - Mitigation: ship in slices. B-1 is mission level plus `task_merged`, `owner_review` and `principal_review`
    criteria, continuation rules 1–9 and limits. B-2 adds `verify_command` and `artifact`. B-3 adds project and worker
    levels and Mobile.
- **Verifier execution is new supervisor-launched code execution.**
  - Mitigation: allow-listed argv only, Job Object, timeout, clean worktree, never in the tick.
- **Progress heuristics can misjudge.** For example, the principal's planning-only activation shows no store
  progress.
  - Mitigation: the first no-progress continuation is allowed, and the limit is owner-tunable.
  - Blocked is always resumable, so a misjudged goal costs only owner attention, not lost work.
- **Token attribution is approximate** when one activation serves several goals. Shared activations are labelled
  `shared`, never split by invention (C6).
- **Prompt growth:** the goal section must be capped, with links to the full text via `orch goal show`.

---

## Option C — "Goal controller in the supervisor" (supervisor drives workers directly)

As B, but for task goals the supervisor itself writes continuation prompts and re-dispatches workers (Codex-style
"continue toward the objective" turns) without waking the principal. The principal handles only mission planning and
review.

- **Data model:** B's, plus `goals.auto_continue_prompt` and per-task `continuation_template`.
- **Continuation:** after `WORKER_STOPPED` or `WORKER_FAILED` (non-fast-fail) with `criteria unverified`, the
  supervisor sets `CONTINUE` with a templated prompt, subject to B's guards.
- **Advantages:** fewer principal activations (cost), faster iteration loops.
- **Risks (decisive):**
  - The supervisor starts making engineering decisions, such as which failure to retry with what instruction. That
    is a second orchestration brain competing with the principal, which the mandate and D17 forbid ("agent-driven
    nested coordinators" rejected).
  - It duplicates the principal's review responsibility (D8).
  - Templated prompts without review risk the "no prompting without evidence of progress" failure the mandate warns
    about.
  - It also creates two sources of CONTINUE instructions, which can conflict.

  Acceptable only as a future, opt-in, per-goal policy, limited to the case Codex already proved safe: the native
  in-run continuation of B7.

---

## Recommendation: Option B, delivered in slices B-1 → B-3

B is the only option that meets GL3 (hierarchy and per-goal fields) and GL5 (supervisor-measured completion evidence)
without a second orchestrator.
- Continuation is a new *trigger kind* on the existing principal, lease and tick path.
- Task goals reuse the existing task lifecycle.
- Codex native goals slot in as an in-run mechanism under NEXUS ownership.

A is a subset of B-1; build B-1, not A, to avoid a second migration.

### Tests (stubs only; legitimate path first, D26)

**Legitimate path:**
- a stub principal links a task, the stub worker finishes, the task is merged, the stub verifier exits 0 → goal
  `complete`, with exactly the expected continuations.

**Guards:**
- a stub principal that does nothing → exactly `no_progress_limit` continuations, then `blocked`, then the owner
  resumes and it works again;
- two ticks with the same state → one `goal_continue`;
- a pending `worker_done` → no `goal_continue`, and the goal section is attached to that activation;
- the limit is reached → `budget_exhausted`, the subtree's READY tasks are held, and running work is untouched;
- the same failure signature 3× → `blocked`;
- `NEEDS_FIX` cycles → `HOLD`.

**Completion gates:**
- a worker done-file claim → criterion `claimed`, never `satisfied`;
- the base head moves → `stale`;
- a stale `expected_version` → rejected.

**Configuration and survival:**
- the goal-triggered activation argv equals the normal argv (no effort, model or provider change);
- supervisor restart mid-continuation → the row is closed `failed` and nothing is re-executed silently;
- `new_principal_session` → the goal is intact and in the next prompt.

### Operational acceptance (for the roadmap)

1. One real, bounded mission goal with two worker tasks reaches `complete` on supervisor-measured evidence.
2. A deliberately blocked goal stops after the configured number of no-progress continuations and notifies.
3. A limit stops further dispatch without cancelling running work.
4. Goals survive a supervisor stop and start plus a desktop close.

All four must be recorded in EVIDENCE.md with commits and session ids.

## Unverifiable or open items

- Whether `store.py`'s event volume makes per-tick progress queries cheap enough. This is expected (indexed seq), but
  it has not been measured.
- Real principal behaviour under goal-continuation prompts (whether it plans rather than acts) needs a real,
  owner-sanctioned run.
- Codex adapter behaviour (B7) is entirely unqualified and billed. It needs the owner's authorization.
- The allow-list contents for `verify_command` are an owner decision.
