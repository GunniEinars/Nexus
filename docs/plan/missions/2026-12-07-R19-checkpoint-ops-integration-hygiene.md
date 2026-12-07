Delegated mission R19 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates LEAD, GROQ §11 (checkpoint restore, resume and fork) and SETUI): checkpoint operations and the integration hygiene found while integrating R15–R17.

Tracked by goal **G-R19-checkpoint-ops** (level mission, mandate LEAD). Its criterion is the merge of R19A, R19B and R19C.

The rules of mission R4 apply.
- The protected modules stay the principal's: `orch.py`, `commands.py`, `store.py`, `api.py`, `contracts.py` and the others listed in mission R4.
- No real harness, provider or network in tests: stubs and temporary git repositories only.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R19A** | Checkpoint resume, fork and worktree restore: the planning and validation layer | `src/command_center/checkpoints.py`, new `tests/test_checkpoint_ops.py` | — |
| **R19B** | Scope gate compares a branch with its own base | `src/command_center/integrate.py`, `tests/test_integrate.py` | — |
| **R19C** | Test-isolation follow-ups from R16A | `tests/test_mode1_preview.py`, `tests/conftest.py`, `docs/operations/TEST_ISOLATION.md` | — |

## R19A — checkpoint operations

Implement the three separate operations designed in `docs/research/checkpoint-restore.md` §5 (R16B, merged): `checkpoint_resume` (non-destructive, a new attempt on the recorded session in the existing worktree), `checkpoint_fork` (a new task and branch from the checkpoint's head, with the harness's whole-session fork), and `checkpoint_worktree_restore` (destructive).

1. **Schema v6 as data.**
   - Add `SCHEMA_V6_DDL` to `checkpoints.py`. It rebuilds `checkpoint_operations` so that `kind` allows `'resume','fork','worktree_restore'` and keeps the legacy `'restore'` rows readable. SQLite cannot alter a CHECK constraint, so create a new table, copy the rows and rename.
   - Test it by applying `SCHEMA_V5_DDL` and then `SCHEMA_V6_DDL` to a temporary database that holds one legacy row.
   - The principal wires it into `store.MIGRATIONS[6]`; you do not edit `store.py`.
2. **Refusal codes.** Add `DISCARD_UNCONFIRMED` and `RESCUE_REF_FAILED` to `REFUSAL_CODES`.
3. **Validators and plans** (pure functions plus the injected `git` and `builder`, as the existing ones):
   - `validate_resume`, `plan_resume`:
     - `plan_resume` returns the harness argv for resuming the recorded session (`kilo run -s <id>`; `claude -p --resume <id>`) through the existing `ArgvBuilder`.
     - It never forks.
     - Separate the fork decision from `plan_restore`, which currently sets `fork=True` whenever a snapshot exists. Keep `plan_restore` as a deprecated alias of `plan_resume`.
   - `validate_fork`, `plan_fork` (they exist): add a `git worktree add -b <new branch> <path> <checkpoint head>` plan.
     - The new branch, path and task id are derived from the checkpoint and the command id, and must not exist (`FORK_ARTIFACT_CONFLICT`).
     - A Kilo fork into another worktree is refused (`CROSS_WORKTREE_FORK_UNQUALIFIED`).
   - `validate_worktree_restore`, `plan_worktree_restore`:
     - These require `confirm=True` **and** `discard_worktree_changes=True`, otherwise `DISCARD_UNCONFIRMED`.
     - The plan's first step creates a rescue ref `refs/nexus/rescue/<checkpoint>-<stamp>` at the current HEAD, including a commit of the dirty state made with `git stash create`. If the ref cannot be created, refuse with `RESCUE_REF_FAILED` before anything destructive.
     - The plan then resets to the checkpoint head.
     - A task that is `MERGED` is refused (`TASK_MERGED`); an active run is refused (`RUN_ACTIVE`).
4. **`record_operation(conn, ...)`** writes one `checkpoint_operations` row per command id, idempotently: the same command id with the same payload returns the first result; a different payload is `COMMAND_ID_CONFLICT`.
5. **Tests** (D26): for each operation, the legitimate path succeeds on a temporary git repository with a stub builder, and each refusal code is produced by its own case. The worktree restore leaves a rescue ref whose tree equals the pre-restore working state.

## R19B — the scope gate's comparison base

`dcc integrate <project> <task>` compares the task branch with the target repository. A branch cut from a project base that already contains other merged tasks is therefore charged with their files: R17A was refused for R15B's five files.

- Compare instead from `git merge-base <project base> <task branch>`, taken in the project repository, to the task branch. Only the task's own commits count.
- Keep every existing refusal.
- Add a test with two tasks: task 2 is branched after task 1 merged. Task 2 passes with only its own files, and a task that really touches a file outside its scope is still refused.

## R19C — test-isolation follow-ups (R16A)

- `tests/test_mode1_preview.py` computes `RUNTIME = Path.home()/...` at import, before any fixture runs. Compute it inside the test or a fixture, and mark the test `@pytest.mark.real_home`.
- Remove its entry from `conftest.REAL_HOME_NODE_IDS`, and remove the registry if it becomes empty, keeping the marker mechanism.
- Update `TEST_ISOLATION.md`.

## Checks and report

- Write scope (D102): only the files in your row, plus `reports/<ID>.md`.
- Run the files you touched with `python -m pytest`. The full suite runs in the heavy lane.
- Commit with explicit paths; report; done file; stop.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
