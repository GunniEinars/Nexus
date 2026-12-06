# R1B — GL3 goal hierarchy: read API and desktop tree

Mission R1, task B. Branch `r1b-goal-hierarchy`, created from `main` at `5a63d83`.

## What changed and why

### API (`src/command_center/api.py`, `tests/test_api.py`)

- **`GET /v1/projects/{id}/goals/tree`** (new, read-only, same token auth): returns
  `{tree: [node], count, truncated, schema: "v4"|"pre-v4"}` where a node is
  `{goal_id, title, level, state, parent_id, criteria: {total, met, items: [{criterion_id, name, state}]},
  depends_on, blocked_reason, children}`. Added to the module docstring route list. Unknown project raises the
  existing `KeyError` → the route's existing 404; no store is opened for writing (`_db` is `query_only`).
- Reading code follows `Backend.goals`: the same `sqlite_master` pre-v4 check, the same
  `ORDER BY priority, created_utc` order, and the same criteria/dependency tables. Criterion labels are derived
  from the stored spec (untrusted text; the tree view renders them as text only).
- **Bounds.** At most 500 goals (`LIMIT 501` detects the overflow and drops the 501st, `truncated: true`). Nesting
  is expanded to six levels; a sixth-level node with children gets those direct children attached as leaves
  (`children: []`) and `truncated: true` (matching the brief's "deeper nodes are not nested further: attach them
  with `children: []`"). `count` is the number of nodes actually returned.
- **Corrupt data.** A parent cycle is broken deterministically by rooting the smallest id in the cycle, so every
  goal appears exactly once and the walk terminates. Self-parents and parents missing from the bounded set are
  roots.
- Tests added (existing tests untouched): nested project→mission→task with a dependency and mixed criteria
  states/counts; 501 goals → 500 + `truncated`; seven-deep chain → `truncated` with the seventh attached as a
  leaf; a two-goal cycle plus a self-parent terminating with each goal once; pre-v4 store → empty tree; unknown
  project → 404; and the read leaves the store head unchanged.

### Desktop

- `types.ts`: `GoalTreeCriterion`, `GoalTreeCriteria`, `GoalTreeNode`, `GoalTreeInfo`.
- `bridge.ts`: `Bridge.goalTree(projectId): Promise<GoalTreeInfo | null>`. `TauriBridge` uses `api_get` and maps a
  404 (older API) to `null`; `FakeBridge` reads an optional `goalTrees` map. Documented on the interface and method.
- `model.ts`: `criteriaProgressText` (the compact "N/M criteria" form, distinct from the mobile-used
  `progressText`, which is unchanged) and `goalNodesFromServerTree`, which adapts the bounded server tree to the
  inspector's `GoalNode` shape using the full `goals()` read for criteria/actions. It returns `null` if any server
  node has no matching goal, so the caller falls back instead of showing a partial tree.
- `GoalInspector.tsx`: the goals panel now builds its tree from `bridge.goalTree` when available (bounded,
  cycle-safe, server order) and falls back to the existing client-side `goalTree(goals)` when the route is missing
  (older API) or the reads disagree. Each node gained a level badge; criteria progress is now "N/M criteria"; a
  `role="status"` note discloses server truncation. Existing collapsible buttons, `aria-expanded`, keyboard
  reachability, state badges, dependencies, blocked reason and text-only rendering are retained. The state badge
  is still the first `.badge` (level badge follows) to keep the existing tests' meaning.
- `GoalForm.tsx`: optional `goals` prop and an optional **Parent goal** select. Options are limited to goals whose
  level is strictly higher (earlier in `project, mission, worker, task`); the list is re-filtered when the level
  changes and an invalid choice is cleared; `project` has no options and the select is disabled. The chosen id is
  carried in the `GoalDraft` as `parent` only when chosen. `model.validateGoalDraft` validates it as a goal id.
- CSS: token-only additions (`--amber-soft`, existing tone classes); no colour literals.
- Tests: new `GoalTree.test.tsx` (nested server tree with level/state badges, "1/2 criteria", dependency id,
  blocked reason, truncation disclosure; collapse/expand via an `aria-expanded` button; untrusted
  `<img src=x onerror=alert(1)>` title rendered as text with no `img`/`script`). `GoalForm.test.tsx` gained parent
  filtering, invalidation-on-level-change, project-has-no-parent and draft-carries/omits-`parent` tests.
  `bridge.test.ts` gained the Tauri path, its 404→null fallback and FakeBridge tests. One existing assertion in
  `GoalInspector.test.tsx` was updated from `"1 of 2 criteria satisfied"` to `"1/2 criteria"` because the tree
  progress wording intentionally changed.
- `GoalTree.test.tsx` is a new file in the allowed `apps/desktop/src/goals/` folder.

## Decisions made alone (and why)

1. **`parent`, not `parent_id`, in the command contract.** The mission text says `parent_id`, but
   `commands.py`/`store.create_goal` take `parent` (mapped to `parent_id`). I followed the existing contract, as
   the task context instructed. The API tree node still reports `parent_id` because it is a read field.
2. **Depth bound = six fully expanded levels; level seven attached as leaves.** This is the most literal reading of
   "deeper nodes are not nested further: attach them with `children: []` and `truncated: true`". The 501st goal is
   omitted entirely.
3. **Criteria item shape.** `Backend.goals` emits `criterion_id`, `state` and the parsed `spec`; the brief asked
   for `{id/name, state}`. I emit `criterion_id`, a derived human `name` and `state` (reusing the existing field
   names), without the evidence body.
4. **`met` means `state == "satisfied"`**, so "N/M criteria" is satisfied/total.
5. **Fallback for older APIs.** `goalTree` resolves `null` on a 404 rather than inventing a tree in the bridge; the
   panel then uses the existing client-side `goalTree(goals)`. This keeps one tree implementation for display and
   one bounded implementation from the server.
6. **The 6-level bound is enforced in the API, not the client**; the client only renders what the server returned
   (and still tolerates an older API that returns the full list).
7. **No `docs/DECISIONS.md` entry.** Behaviour changes normally get one, but the enforced write scope for R1B does
   not include `docs/`; recorded here for the principal instead.

## Commands run and results (final head)

All Python runs used the clean environment (`DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset).

- `python -m pytest tests/test_api.py -k "goal_tree" -q` → **5 passed**, exit 0.
- `python -m pytest tests/test_api.py -q` → **32 passed**, exit 0.
- `node node_modules/vitest/vitest.mjs run src/goals src/api/bridge.test.ts` → **6 files, 85 passed**, exit 0.
- `node node_modules/typescript/bin/tsc --noEmit -p .` → no output, exit 0.
- `python -m pytest -q` → **564 passed, 1 warning**, exit 0 (401.69 s).
- `node node_modules/vitest/vitest.mjs run` → **55 files, 652 passed, 1 skipped (653)**, exit 0 (65.36 s).

The whole pytest run exceeded five minutes, but the mandated heavy-lane command
(`.../python.exe .../orch.py heavy acquire --package R1B ...`) was **refused by the privacy guard**
("CONTENT-FREE GUARD ... recursive enumeration of the user profile root"). Per the repository rules I did not
work around a refused guard call, ran the suites directly, and report the refusal here. No other process was
started.

## Limitations / open questions

- **Forwarding `parent` into `goal_create` is one line in the caller.** `GoalForm` is a pure form: the caller owns
  `goal_create` (see its header comment) and the only caller, `apps/desktop/src/views/PrincipalWorkspace.tsx`, is
  outside this task's enforced write scope. `GoalDraft.parent` is now populated only when selected (and the tests
  pin that), but `PrincipalWorkspace.createGoal` still builds its args from a fixed field list and does not yet copy
  `draft.parent` to `args.parent`, nor does it pass the project's goals to `<GoalForm>`. Until that caller is
  updated (natural next step in R1E or the principal's integration), the built app's parent select stays empty.
  This is the one end-to-end gap and is called out honestly rather than hidden.
- The desktop panel issues one extra `GET .../goals/tree` per existing 5 s goals poll. No pagination was added;
  the bound is 500/6 by design.
- No mobile changes were made; `GoalsScreen` still uses the client-side `goalTree(goals)` and the long progress
  wording.
- The gateway's remote route list was not touched (out of scope; `gateway.py` is a security-boundary file).
