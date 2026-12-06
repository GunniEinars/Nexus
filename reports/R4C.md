# R4C — Conversation checkpoints, anchor mode (WS5; D90)

## Summary

New `src/command_center/checkpoints.py` implements the anchor checkpoint from
`docs/research/conversation-checkpoints.md` §3–§6.4 against a caller-supplied `sqlite3.Connection`. It records the
provider session, git HEAD/tree, the NEXUS event high-water mark and transcript **metadata** (path, size, mtime,
metadata fingerprint) without reading transcript content, and returns stable refusal codes for restore/fork gates.
Snapshots are refused with `snapshots_disabled` (D90). `plan_restore`/`plan_fork` build argv only through an injected
builder and never launch anything.

New `tests/test_checkpoints.py` (39 tests) uses a disposable real-git repository, real git only through the injected
`git(argv, cwd)` callable, and stub transcript files. Every refusal code has its legitimate counterpart (D26).
`tests/fixtures/checkpoints/session.jsonl` is a synthetic fixture transcript; no real transcript content exists in
the repository.

## Files changed

- `src/command_center/checkpoints.py` (new)
  - `SCHEMA_V5_DDL`: exactly the note's three tables (`checkpoints`, `checkpoint_criteria`,
    `checkpoint_operations`) and four indexes.
  - `create_anchor`, `list_checkpoints`, `get_checkpoint`.
  - `validate_restore`, `validate_fork` (return `None` or a stable code).
  - `plan_restore`, `plan_fork` (injected builder; no process).
  - `LiveState`: caller-supplied event seq, transcript metadata, task/run state; the module does not query
    `events`, `tasks` or `runs`.
  - Reason-code constants and `REFUSAL_CODES`.
- `tests/test_checkpoints.py` (new): create/list/get, every reason code with a legitimate path, idempotency
  (same payload, conflicting payload, same-point dedupe), `snapshots_disabled`, plan builder spies, and a
  path-aware open/read guard proving the transcript is only `stat`ed.
- `tests/fixtures/checkpoints/session.jsonl` (new): synthetic stub transcript.
- `reports/R4C.md` (this report).

Nothing outside the assignment's write scope was modified. `store.py`, `commands.py`, `contracts.py`, `gateway.py`,
`api.py` and `orch.py` are untouched.

## Decisions made alone (and why)

1. **Reason codes not symbolised by the note.** The note names some invariants without a code symbol. The module
   adds `command_id_conflict` (D35 payload conflict), `checkpoint_not_found`, `checkpoint_not_valid` (superseded/
   archived/unknown), `confirm_required`, `prompt_required`, and `invalid_input` (malformed/oversized fields). All
   note-named codes are used verbatim. For the note's contradictory create/restore wording, create uses
   `dirty_worktree` (§6.2) and restore/fork use `worktree_dirty` (§6.3).
2. **Missing transcript at create is a refusal.** The note (§3.5.1.4) refuses a normal anchor when the locator is
   absent, so `transcript_path=None` and a missing path both return `transcript_unavailable`. The parameter is
   optional in the signature because the refusal is a stable code, not a `TypeError`.
3. **D35 idempotency has its own durable table.** The note's v5 DDL has no column/table for the command id. The
   module keeps `SCHEMA_V5_DDL` exactly as the note and adds a separate `IDEMPOTENCY_DDL`
   (`checkpoint_commands`), created lazily on the first create. Same `command_id` + same payload returns the
   existing row; a different payload is `command_id_conflict`; a new command id for the same
   `(project, scope, session, head, transcript fingerprint)` returns the existing row (double-click dedupe).
4. **Turn/position fields.** `position` carries `last_event_seq` and `observed_utc`; `turns`, message ids and
   counts are left absent because the module does not read the provider store. Kilo's read-only SQLite metadata
   query is a follow-up for the principal.
5. **`base_head` is `None`.** The assignment does not pass the main checkout. The structure is present so the
   principal can fill it in when wiring.
6. **Goal/criteria.** `goal_id`, `goal_version` and `criteria` are accepted and stored in `criterion_states_json`
   only if provided; the module does not insert `checkpoint_criteria` rows in this task. The goal id is validated
   only when a `goals` table exists. Goal linkage is a principal wiring item, not part of R4C's tests.
7. **List order.** `created_utc DESC, rowid DESC` so anchors created in the same millisecond have a deterministic
   order.
8. **Plan semantics for a snapshot.** `plan_restore` passes `fork=True` to the builder when a snapshot is the source
   (the note's Claude `--resume <copy> --fork-session` requirement); anchor restores pass `fork=False`.
9. **No events, no operations rows.** The module does not write `checkpoint_operations` or `checkpoint.*` events;
   the supervisor (protected modules) owns those writes. The tables are created for the principal's wiring.
10. **Absolute locator.** The transcript path is stored inside the state DB record (the note allows absolute
    locators only inside the state DB). The API read model must redact it; this module is the internal store API.

## Commands and results (final head)

Environment for every run: `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset. No provider CLI, network, install
or `<state>/logs/` content was used.

```
python -m pytest tests/test_checkpoints.py -q
39 passed in 33.19s
PYTEST_EXIT=[0]
```

```
python -m pytest -q            # whole suite, collected 757
757 passed in 595.76s (0:09:55)
PYTEST_EXIT=[0]
```

The whole-suite run was executed through a small Python wrapper (`subprocess.run([sys.executable, "-m", "pytest",
"-q"])`) so the tool printed the child exit code; the first background attempt's shell `PYTEST_EXIT` echo came back
blank, so this run is the evidence reported here. The heavy-lane `orch.py heavy acquire` command was refused by the
privacy guard (it reported recursive enumeration under the user profile) and was not worked around, per AGENTS
rule 3; the suite was run directly instead.

## Wiring request for the principal

### `store.py` — schema v5

1. Bump `SCHEMA_VERSION` from 4 to 5.
2. Add migration `5` with `checkpoints.SCHEMA_V5_DDL` and `checkpoints.IDEMPOTENCY_DDL` (the latter is the D35
   command-id map; it is additive and has no foreign keys). The existing pre-migration backup for a non-empty v4
   database applies unchanged.
3. Keep `checkpoint_criteria.goal_id`/`goal_criteria` order in mind: `goals` and `goal_criteria` already exist in
   v4, so the FK references are satisfied.
4. No other store method is required by this task. The module takes the live connection.

### Three owner-only command kinds (`commands.py`, `contracts.py`, `gateway.py`, `api.py`, `orch.py`)

| Kind | Args (minimum) | Notes |
|---|---|---|
| `checkpoint_create` | `scope`, `task` (worker), `run`, `label`, `reason`, `goal`, `criteria`, `snapshot` | `snapshot` must be false; the executor calls `create_anchor` with a real git wrapper. |
| `checkpoint_restore` | `checkpoint`, `prompt`, `confirm: true` | `prompt` required for worker; optional for principal. Executor calls `validate_restore`, then `plan_restore`, then records the operation. |
| `checkpoint_fork` | `checkpoint`, `task`, `prompt`, `branch`, `confirm: true` | `validate_fork`, `plan_fork`; create the new task/worktree through the existing supervisor procedure; never reset the original. |

- Add all three to `commands.OWNER_ONLY`; agent roles (`ADCC_ROLE=principal`, `ADCC_TASK_ID`) must be refused by the
  existing gate. Remote tier: restricted until passkey step-up.
- Add contract kinds `checkpoint.created` (`checkpoint_id`, `scope`, `head`), `checkpoint.restored`
  (`checkpoint_id`, `state`), `checkpoint.forked` (`checkpoint_id`, `new_task_id`, `new_session_id`),
  `checkpoint.invalidated` (`checkpoint_id`, `reason`). Payloads carry ids/states/hashes only; never a transcript
  path or content.
- The API read model must omit the absolute transcript locator and return only `snapshot_present` and
  `degraded_reason`.
- `orch.py` should pass the injected `git(argv, cwd)` wrapper (its existing git helper) and an argv builder that
  emits `kilo run --session <id> [--fork]` / `claude -p --resume <id> [--fork-session]`. Never pass `subprocess`
  into this module; it does not import it.

## Limitations / open items

- No real provider run, login, network or process launch; `plan_*` only returns argv. Cross-worktree Kilo fork and
  snapshot restore remain unqualified as the note records.
- Snapshots (byte copies, hashes, quotas, retention) are not implemented; D90 keeps them off.
- `checkpoint_operations` and `checkpoint.*` events are not written by this module; the principal owns those
  writes and the task/worktree registration.
- `checkpoint_criteria` rows and `base_head` are not captured in this task.
- The Kilo read-only metadata query (`session.time_updated`, last message id) is not implemented; the caller
  supplies the locator and the module `stat`s it. A Kilo SQLite file is treated as a file locator here.
- The transcript locator path is stored in the state DB record; it must be redacted by the HTTP/desktop read model.
