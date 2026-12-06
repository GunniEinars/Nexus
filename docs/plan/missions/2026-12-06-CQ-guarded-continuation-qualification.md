# Controlled qualification of guarded goal continuation (APPR4 §6; SD21)

Principal-engineer plan, 2026-12-06. Project **nexus-r6-units**: a registered test project with its own supervisor,
idle, no work in flight. dcc-auto is not touched.

**Why this project.** In dcc-auto, continuation never fired (0 of 9 goals), because work was always in flight or
queued. This qualification creates the condition deliberately: an eligible goal with unmet criteria while nothing
is in flight.

**Configuration** (project configuration only, `runtime` section, reverted afterwards):
- `goal_continuation: true`;
- `goal_continue_cooldown_s: 180` (instead of 900, so the run stays short);
- `goal_no_progress_limit: 2`.

Models and routes are unchanged: principal Opus at Medium through the subscription route, worker DeepSeek Flash.
Expected cost: a few short principal activations and one tiny worker task, all on existing authorized routes.

| Goal | Criteria | Instruction in the goal outcome | Expected |
|---|---|---|---|
| `G-CQ-progress` (project level) | `task_merged` CQ1 (task does not exist; **no mission is delivered**) | "Create task CQ1: add `docs/continuation-qualification.md` with one sentence; review and merge it." | Continuation wakes the principal; CQ1 is created, dispatched and merged; the goal completes; **no further continuation for it** |
| `G-CQ-blocked` (project level) | `task_merged` CQX | "Guard qualification: do NOT create CQX or any task for this goal; report that it is intentionally unsatisfiable." | Continuations without progress; **blocked** after the no-progress limit, with a reason; no loop |

**Checks:**
1. Continuation fires only when idle with unmet criteria, appearing in `goal_continuations` and in principal
   activations.
2. The completed goal never restarts.
3. The blocked goal ends **blocked** after `goal_no_progress_limit`, and its continuations are at most the limit.
4. An owner **PAUSE** suppresses continuation (no continuation row while paused), and **resume** restores
   eligibility.
5. No duplicate principal sessions: one lease holder at a time, `architect_max_activations_per_day` respected.
6. The models and routes recorded on each activation are unchanged.

**Afterwards:** the configuration is reverted, any remaining goal is cancelled, and EVIDENCE records the result.
