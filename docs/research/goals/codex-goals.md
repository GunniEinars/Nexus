# OpenAI Codex Goals mode — source-level research (GL1)

Research date **2026-12-05**. Mandate: `docs/product/mandates/2026-12-05-GOALS-persistent-goals-autonomous-completion.md`.
Method: `RESEARCH_BRIEF` labels — **[verified-source]** (code at the revision below, file path cited),
**[verified-docs]** (official OpenAI docs), **[claim]** (marketing or unenforced guidance), **[inferred]** (my reasoning).
Nothing was installed, built, run, signed up for or billed. The repository was shallow-cloned read-only; files were read
with `git show HEAD:<path>` (the Windows checkout hit long-path errors, so the working tree is incomplete; the object
database is complete).

## Identity and sources

| Item | Value |
|---|---|
| Product | OpenAI Codex (CLI, TUI, app-server, IDE extension, ChatGPT desktop app) |
| Repository | https://github.com/openai/codex (default branch `main`) |
| **Inspected revision** | `97df242212f7239998ebab201e570a3d585afac4` (committed 2026-12-05T01:08:46Z, "Allow approved inference providers with managed gateway enrollment (#65810)") |
| Latest release tag on that date | `rust-v0.174.0` (from `git ls-remote`; **not** inspected; findings refer to `main` above) |
| Licence | Apache-2.0 (`LICENSE`) — pattern and code reuse permitted with attribution |
| Primary reference | https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex (no date/author shown) |
| Official docs | https://learn.chatgpt.com/use-cases/follow-goals (redirect target of developers.openai.com/codex/use-cases/follow-goals), https://learn.chatgpt.com/docs/windows/windows-sandbox, https://learn.chatgpt.com/docs/auth |
| Goal implementation | `codex-rs/ext/goal/` (extension crate), `codex-rs/state/` (persistence), `codex-rs/app-server/src/request_processors/thread_goal_processor.rs`, `codex-rs/app-server-protocol/schema/**/ThreadGoal*`, `sdk/python/src/openai_codex/_goal.py` |

## Summary (5 lines)

1. A Codex goal is **one row per thread** (`thread_goals`, PK `thread_id`) in a dedicated SQLite file `goals_1.sqlite`: free-text objective, status, optional **token** budget, tokens and seconds used. No acceptance-criteria, scope or evidence fields exist.
2. Continuation is **in-process and event-driven**: when a thread becomes idle, the goal extension starts an automatic turn (`turn_trigger: "goal"`) with a templated continuation prompt, serialized by a one-permit semaphore.
3. Loop guards are mechanical: token budget → `budget_limited`; three consecutive empty automatic turns, three consecutive turns with only failed `exec` calls, or a non-retryable turn error → `blocked`; provider usage/spend limits → `usage_limited`. There is **no max-turn or wall-clock budget**.
4. **Completion is self-declared** by the model through the `update_goal(status="complete")` tool after a prompt-mandated "completion audit". No harness-side check runs. The cookbook's "complete only after evidence" is guidance enforced only by prompting.
5. Programmatic surface: app-server v2 JSON-RPC `thread/goal/set|get|clear` plus `thread/goal/updated|cleared` notifications, and Python SDK helpers. `codex exec` has no goal option and waits only for its own first turn.

## 1. Representation and persistence

- **Table** [verified-source `codex-rs/state/goals_migrations/0001_thread_goals.sql`]:
  `thread_goals(thread_id TEXT PK, goal_id TEXT, objective TEXT, status TEXT CHECK IN ('active','paused','blocked','usage_limited','budget_limited','complete'), token_budget INTEGER NULL, tokens_used INTEGER DEFAULT 0, time_used_seconds INTEGER DEFAULT 0, created_at_ms, updated_at_ms)`.
  One goal per thread. `goal_id` distinguishes replacement goals on the same thread (used as an optimistic `expected_goal_id` guard in every update).
- **Continuation deferral** [verified-source `goals_migrations/0002_thread_goal_continuation_deferrals.sql`;
  `state/src/runtime/goals.rs:70-125`]: `thread_goal_continuation_deferrals(thread_id PK)`. It is written when a goal
  is copied into a forked thread (`replace_thread_goal_snapshot`, called from
  `app-server/src/request_processors/thread_fork_goal.rs:25`). It is cleared at the next turn start
  (`ext/goal/src/extension.rs` `on_turn_start`). A forked goal therefore does not auto-continue until the user starts a turn.
- **File** [verified-source `codex-rs/state/src/sqlite.rs:51,108-117`]: `GOALS_DB_FILENAME = "goals_1.sqlite"`, in the
  SQLite home (`SqliteConfig::home()`), with "BackupAndRebuild" recovery. The SQLite home defaults to `CODEX_HOME`
  (`~/.codex`) [inferred; the default path resolution was not traced].
- **History** [verified-source `state/migrations/0029_thread_goals.sql`, `0033_…stopped_statuses.sql`, `0034_drop_thread_goals.sql`]:
  - Goals first lived in the main state DB with four statuses (`active/paused/budget_limited/complete`).
  - `blocked` and `usage_limited` were added later.
  - The table was then dropped from the state DB and moved to the separate goals DB.
- **Second record in the thread rollout** [verified-source `thread_goal_processor.rs` `thread_goal_set_inner`]: every
  set appends `outcome.thread_goal_updated_item()` to the thread's rollout (JSONL history), and
  `reconcile_thread_goal_rollout` runs before mutation. User-originated edits are additionally recorded as a
  host-annotated `user.goal` context message (`core/src/context/user_goal.rs`, `MAX_OBJECTIVE_BYTES = 700`;
  "Oversized objectives are omitted whole so truncation cannot turn a restriction into a grant").
- **Hierarchy** [verified-source `ext/goal/src/extension.rs` `on_thread_start`, `accounting.rs`
  `record_descendant_token_usage`]: there are no nested goals. Sub-agent threads share the **root** thread's accounting
  state, so their tokens are charged to the root goal. Goal tools are hidden in `SubAgentSource::Review` sessions.

## 2. Lifecycle states and transitions [verified-source]

States (`state/src/model/thread_goal.rs`): `active, paused, blocked, usage_limited, budget_limited, complete`;
`is_terminal()` = `budget_limited | complete`. Protocol spelling is camelCase (`usageLimited`, `budgetLimited`).

| Transition | Actor | Mechanism (source) |
|---|---|---|
| none → active | user (`/goal <objective>`, `thread/goal/set`) or model (`create_goal` tool, "only when explicitly requested"; fails if an unfinished goal exists) | `ext/goal/src/spec.rs`, `tool.rs`, `api.rs` |
| active → complete / blocked / paused | model via `update_goal` (only these three values; `paused` only "at the user's explicit request", `blocked` only after 3 turns with the same blocker) | `spec.rs` `create_update_goal_tool`; `tool.rs:289-306` rejects others. The usage rules are **prompt rules, not enforced** |
| active → budget_limited | storage layer, atomically during usage accounting: `CASE WHEN status='active' AND token_budget IS NOT NULL AND tokens_used >= token_budget THEN 'budget_limited'` | `state/src/runtime/goals.rs:294-374, 550-631` |
| active (or budget_limited) → usage_limited | system, on `UsageLimitExceeded`, `ApiKeySpendLimitExceeded`, `ProjectSpendLimitExceeded`, `OrganizationSpendLimitExceeded` | `extension.rs` `on_turn_error`; `protocol/src/protocol.rs:2146` |
| active → blocked | system: non-retryable turn error ("as can happen with compaction errors"); 3 consecutive automatic turns with no activity and an empty final message; 3 consecutive turns whose only tool outcomes are failed `exec` calls and no successful tool | `runtime.rs` `stop_active_goal_for_turn`; `accounting.rs` `empty_response_goal`, `execution_failure_goal` |
| active → paused | user (`/goal pause`, `thread/goal/set status=paused`); Esc-interrupt in the TUI shows "Goal paused (/goal resume)" | snapshot `tui/src/chatwidget/snapshots/…esc_interrupt_goal_paused_footer.snap` |
| paused/blocked/… → active | user only (`/goal resume`, `thread/goal/set status=active`); a goal already over budget stays `budget_limited` | `goals.rs` test `activating_goal_already_over_budget_keeps_it_budget_limited` |
| any → (deleted) | user (`/goal clear`, `thread/goal/clear`) | `goals.rs` `delete_thread_goal` |

Pausing or blocking a `budget_limited` goal preserves `budget_limited` (tests `pausing_/blocking_budget_limited_goal_preserves_terminal_status`).

## 3. Continuation mechanism [verified-source `ext/goal/src/extension.rs`, `runtime.rs`, `core/src/session/turn_input.rs`]

- **Trigger:** the `on_thread_idle` lifecycle hook calls `continue_if_idle()`. An external `thread/goal/set` that leaves the goal active also calls it.
- **Who decides:** the Codex host process, not the model. `continue_if_idle` takes `goal_state_lock`, a one-permit
  `Semaphore` held across read-then-start, so set/clear cannot interleave and **duplicate continuations are impossible
  within one process**. It then checks, in order:
  1. goal tools are available for the thread;
  2. there is no fork deferral;
  3. the thread is live;
  4. the goal status is `active`.
- **Turn start** goes through `start_goal_turn_if_idle` → `start_if_idle`. That **declines** (`NotSubmittedReason`)
  when:
  - trigger-turn mailbox input is pending (`PendingTriggerTurn`);
  - the collaboration mode is **Plan** (`PlanMode`): no automatic goal turns in Plan mode, and Plan-mode turns are
    not charged to the goal (`accounting.start_turn` `account_tokens = mode != Plan`);
  - the server is draining;
  - the thread is not idle.
- **Prompt:** `templates/goals/continuation.md`. The objective is passed as `AdditionalContextKind::Untrusted`
  context `goal_objective`. Budget figures are included.
  - It has the model classify the previous turn as *progress / verified wait / no progress*.
  - It forbids narrowing the objective.
  - It mandates a requirement-by-requirement **completion audit** and a **blocked audit** (same blocker ≥ 3
    consecutive goal turns).
- **Loop guards** are mechanical (section 2): token budget, 3× empty automatic turns, 3× failed-exec-only turns, turn
  error, usage limit. Anything else (repetition, circular attempts, no-progress) is left to the model's prompted
  self-assessment.
- **No iteration cap:** there is no turn counter, `max_turns` or wall-clock budget. A goal without a token budget can
  continue indefinitely while each turn shows activity [verified-source: absence in schema and config;
  `GoalsToml` has only `max_goal_token_budget`].
- **Cookbook claim** "Suppresses next continuation if a turn makes no tool calls" [claim]: the source counts any
  non-empty text, reasoning summary, plan, file change and so on as activity (`accounting.rs` `record_item`). Only
  *empty* automatic turns count toward the 3-strike block.

## 4. Budget accounting [verified-source `ext/goal/src/accounting.rs`, `state/src/runtime/goals.rs`, `config/src/config_toml.rs:796-801`]

- **Tokens:** `input_tokens − cached_input_tokens + output_tokens` (`goal_token_delta_for_usage`), plus descendant
  (sub-agent) tokens. Deltas are measured against a per-turn baseline.
- **Time:** wall-clock seconds while the goal is the active goal (`GoalWallClockAccounting`), including idle time
  between turns (`account_idle_goal_progress`).
- **When it is charged:** after every counted tool completion, at turn stop and abort, and before external mutations.
  A `progress_accounting_permit` semaphore makes each delta charged exactly once.
- **Configuration:** `[goals] max_goal_token_budget` in `config.toml` (managed and layered config supported) is the
  maximum allowed budget **and the default for new goals**. A per-goal `token_budget` comes from `/goal` or
  `thread/goal/set tokenBudget`.
- **At exhaustion:** the status becomes `budget_limited` in the same UPDATE. Once per goal, a steering item
  (`templates/goals/budget_limit.md`) is injected into the running turn: "do not start new substantive work … wrap up
  this turn soon". No further continuation starts, because the status is not `active`. The in-flight turn is not killed.
- Only tokens can be limited; time is reported but never limits.

## 5. Completion verification

- [verified-source] The only path to `complete` is the model's `update_goal` call, or a user `thread/goal/set
  status=complete`.
  - No test, command, artifact or reviewer check is executed by Codex.
  - There is no criteria field, so users cannot attach structured acceptance criteria; they can only write them
    into the objective text.
- [verified-docs, cookbook] Recommends writing the outcome, the verification surface, constraints, boundaries, the
  iteration policy and a blocked-stop condition into the `/goal` text. Template: "/goal <desired end state> verified
  by <specific evidence> while preserving <constraints> …".
- [claim] "A Goal should not be marked complete because the model believes it is probably done" (cookbook) and "will
  stop running when it's confident it has reached the stopping condition" (learn.chatgpt.com). The first is a
  prompt-level policy (`continuation.md` "Completion audit"); the second states plainly that completion is the
  model's judgement.

## 6. Interruption, resume, fork

- **Interrupt:**
  - `on_turn_abort(Interrupted)` charges usage and records `interrupted_turn_id`. If that interrupted automatic turn
    had no activity, it counts toward the empty-turn strike when the thread next idles.
  - The TUI pauses the goal on Esc (snapshot above) [verified-source].
  - The SDK `cancel_goal_operation` stops continuation [verified-source `sdk/python/.../async_client.py:240`].
- **Resume:** `on_thread_resume` → `restore_after_resume()` re-arms accounting for an `active` goal. The next idle
  event continues it. App-server emits a goal snapshot on resume (`emit_resume_goal_snapshot`).
- **Fork:** the goal is copied with a continuation deferral. `codex exec` forks with `defer_goal_continuation:
  !ephemeral` (`exec/src/lib.rs:1280`).
- **Crash recovery** [inferred]: state is durable in SQLite plus the rollout, but continuation needs a live thread in a
  running host process. After a crash nothing continues until a client resumes the thread.

## 7. Sessions, threads, compaction

- The goal is **thread state** ("persisted thread state, not … global memory and not … project-level instructions" —
  cookbook [verified-docs]; confirmed by the PK).
- **Compaction** [verified-source]:
  - Each continuation turn re-injects the full objective from the DB as `goal_objective` context, so the objective
    survives compaction.
  - `UserGoalUpdate::message_ids` "Captures accepted goal instructions at a compaction input boundary" (`core/src/context/user_goal.rs`).
  - A non-retryable compaction error blocks the goal (comment in `on_turn_error`).

## 8. Programmatic interfaces

| Surface | Goal support | Evidence |
|---|---|---|
| TUI | `/goal <objective>`, `/goal`, `/goal pause|resume|clear`, goal menu, editor, status-line budget | [verified-docs] cookbook; [verified-source] `tui/src/chatwidget/goal_menu.rs`, `goal_status.rs`, `tui/src/goal_files.rs` |
| app-server v2 JSON-RPC | Requests `thread/goal/set` (`ThreadGoalSetParams {threadId, origin?: "user"|"automatic", objective?, status?, tokenBudget?}` → `{goal}`), `thread/goal/get` (`{threadId}`), `thread/goal/clear` (`{threadId, origin?}`); notifications `thread/goal/updated` (`{threadId, turnId|null, goal}`), `thread/goal/cleared` (`{threadId}`). `ThreadGoal = {threadId, objective, status, tokenBudget|null, tokensUsed, timeUsedSeconds, createdAt, updatedAt}`. Not marked `#[experimental]` (contrast `thread/queue/add`). "Missing provenance does not supply user authorization." Setting `active` re-checks the thread's model provider policy | [verified-source] `app-server-protocol/src/protocol/common.rs:660-674, 2116-2119`; schema files `app-server-protocol/schema/json/v2/ThreadGoal{Set,Get,Clear}{Params,Response}.json`, `ThreadGoal{Updated,Cleared}Notification.json`; TS `schema/typescript/v2/ThreadGoal*.ts` |
| Model tools | `get_goal`, `create_goal {objective, token_budget?}`, `update_goal {status: complete|blocked|paused}`; optionally deferred behind tool search (`defer_goal_tools` feature) | `ext/goal/src/spec.rs` |
| `codex exec` | No goal flag. It processes notifications for its single `task_id` turn and shuts down on that turn's completion, so it would not observe goal continuation turns [inferred from `exec/src/lib.rs:1595-1660`]. Only goal touchpoint: fork deferral | [verified-source] |
| Python SDK (`openai_codex`) | `thread_goal_set(thread_id, objective=, status=)`, `thread_goal_clear`, `pause_goal`, `start_goal_operation(thread_id, objective)` (a "logical turn" spanning continuation turns until a terminal goal status: `paused, blocked, usage_limited, budget_limited, complete`), `cancel_goal_operation`, `next_goal_notification` | `sdk/python/src/openai_codex/_goal.py`, `async_client.py:217-300` |
| Feature flag | `goals` is `Stage::Stable`, `default_enabled: true` at this revision. Docs for older versions: `[features] goals = true` or `codex features enable goals`; minimum version 0.128.0 | `features/src/lib.rs:2474-2478`; [verified-docs] |

## 9. Windows support

- [verified-docs learn.chatgpt.com/docs/windows/windows-sandbox] "The app can run natively in PowerShell with a
  Windows sandbox instead of requiring WSL". Three sandboxes:
  - **MXC** (recommended; Windows 11 24H2 build 26100.9278+; cannot detach background processes);
  - **Elevated** (administrator-approved setup: users, groups, firewall);
  - **Unelevated** (fallback; weaker network isolation, no denied read paths).
- Windows 11 is recommended; Windows 10 1809+ is best effort.
- [verified-source]:
  - `README.md` has a PowerShell installer (`irm https://chatgpt.com/codex/install.ps1 | iex`);
  - the crates `codex-rs/windows-sandbox-rs` and `windows-sandbox-service` exist;
  - `docs/install.md` still says "Windows 11 **via WSL2**" — stale relative to the official docs.
- [inferred] This workstation (Windows 11 build 26200) meets the MXC baseline. The Elevated sandbox conflicts with
  C2 (no admin). MXC not detaching background processes matters for long builds. All of this needs a bounded,
  owner-authorized qualification; nothing was run.

## 10. Authentication and billing implications

- [verified-docs learn.chatgpt.com/docs/auth]:
  - "Sign in with ChatGPT for subscription access" uses the workspace plan and its credits.
  - API key: "OpenAI bills API key usage through your OpenAI Platform account at standard API rates".
  - Codex access tokens exist for trusted automation with ChatGPT-workspace entitlements.
  - "API keys are still the recommended default for automation".
- [verified-source] `usage_limited` is set on plan usage limits **and** on API-key, project and org spend limits, so
  the goal stops when the provider refuses, not before.
- [inferred] Goals are designed to spend tokens autonomously for hours (learn.chatgpt.com: "multiple hours without
  needing your input" [verified-docs]). Under NEXUS rules (C3, D14, GL8) any Codex use, ChatGPT plan or API key,
  needs explicit owner authorization per billed route. A NEXUS-set `tokenBudget` is the only in-band spend cap Codex
  offers. Owner billing authorization is therefore a precondition of GL9.

## 11. Integrating native Codex Goals through a qualified Codex adapter (GL9) [inferred design; nothing run]

- **Transport:** `codex app-server` over stdio JSON-RPC (not `codex exec`), owned by the runner inside the task's Job
  Object (D34). `turn/interrupt` is the in-band cancel; Job Object termination is the bounded fallback (the D48 pattern).
- **Ownership rule:** Codex continuation owns *turn-level iteration inside one NEXUS run*. NEXUS owns everything
  across runs:
  - the goal record;
  - criteria and evidence;
  - budget ceilings;
  - completion;
  - re-dispatch.

  While a native goal is `active`, NEXUS issues no CONTINUE for that task. The run ends when the native goal leaves
  `active`.
- **Mapping:**

  | Native status | NEXUS task result |
  |---|---|
  | `complete` | `WORKER_DONE` with a `provider_reported` claim. It never satisfies a NEXUS criterion by itself |
  | `blocked` | `WORKER_FAILED ended_by=native_blocked` |
  | `budget_limited` | `WORKER_STOPPED ended_by=native_budget` |
  | `usage_limited` | `WORKER_FAILED` and a billing hold that needs the owner (the `AUTH_HOLD` pattern) |
  | `paused` by NEXUS | cancel path |

- **Budget:** NEXUS sets `tokenBudget = min(task remaining, goal remaining)` and never raises it without an owner
  command. Effort and model stay as the execution profile set them (D46/D47), and goals never change them.
- **Provenance:** NEXUS sends `origin: "user"` only for owner-issued goal changes. Supervisor-generated changes use
  `"automatic"`.
- **Qualification needed (owner-authorized, billed):**
  - `thread/goal/set` on Windows with MXC;
  - continuation without a TUI client attached;
  - `thread/goal/updated` stream fidelity;
  - interrupt latency;
  - token-accounting agreement with provider usage.

## Relevance to NEXUS

| Pattern | Verdict | Reason |
|---|---|---|
| Idle-boundary, single-permit continuation with an atomic read-then-start | **Adopt pattern** | Maps onto the supervisor tick under `state.lock` + the single principal lease |
| Atomic budget transition inside the usage UPDATE (`CASE … THEN 'budget_limited'`) | **Adopt pattern** | Same in one SQLite transaction in `Store` |
| Mechanical 3-strike guards (empty turns, failed exec) | **Adopt pattern, extend** | NEXUS adds progress evidence from the store, failure signatures and cycle counts |
| `goal_id` as optimistic guard on every update | **Adopt** (`version` column) | Prevents stale owner edits |
| Continuation/completion/blocked-audit prompt text | **Adapt text** (Apache-2.0, attribute) | Useful principal guidance. Never the completion authority |
| Model self-declared completion | **Reject as authority** | Violates GL5. NEXUS completion = evidence gates evaluated by the supervisor |
| One goal per thread, objective-only schema | **Reject** | GL3 needs hierarchy, criteria, scope, limits, evidence |
| Goal state tied to a live host process | **Reject** | NEXUS state must survive client closure and runtime recovery (GL7) |
| Token-only budget | **Extend** | NEXUS adds continuations, activations, worker runs, wall hours, deadline |

## Open questions / unverifiable items

- Real behaviour (continuation cadence, Windows MXC, accounting accuracy, `thread/goal/updated` stream with no TUI)
  is unverified. It needs an owner-authorized billed run.
- The ChatGPT-plan rate limits and credit consumption of long goals are not published in the sources read.
- The exact default SQLite home path was not traced in source (inferred `CODEX_HOME`).
- The behaviour of the "daybreak" / `ContinuationCyberAccessProgram` admission path in `runtime.rs` (account-bound
  preference propagation for automatic turns) was not analysed.
- Inspected `main`, not the `rust-v0.174.0` tag. Behaviour of the installed release may differ.
