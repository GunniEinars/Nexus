# R7C — Hostile-path test suite (A13)

## Summary

New `tests/test_hostile_paths.py` exercises every surface named in the assignment with the hostile input set
(traversal, absolute, UNC, device names, alternate data streams, trailing dots/spaces, over-long paths, mixed
separators, empty and NUL-containing values) and, beside each refused set, a legitimate value that must still pass
(D26). The tests are hermetic: an in-process supervisor environment from `make_env`, the existing stub launchers,
injected callables and the loopback servers/helpers the existing tests already use. No source file was changed.

The suite found 6 real defects (10 xfailed cases). Each is kept as `xfail(strict=True)` with the surface, the exact
input and the observed behaviour, so a fix will turn the marker into an XPASS and force the test to be updated.

## Files changed

- `tests/test_hostile_paths.py` (new, 133 test cases: 123 active + 10 xfail)
- `reports/R7C.md` (this report)

Nothing else was modified. `orch.py`, `commands.py`, `store.py`, `gateway.py`, `api.py`, `checkpoints.py`,
`previews.py`, `scope.py`, `make_task.py` and the other protected files are untouched (wiring requests only, below).

## Surfaces and coverage

| Surface | Entry point exercised | Refused set | Legitimate path |
| --- | --- | --- | --- |
| Task ids | `orch.TASK_ID_RE`, `commands.validate("set_priority", …)` | traversal, absolute, UNC, ADS, mixed separators, empty, NUL, >64 and >32k | `R7C`, `TASK-1`, `A`, `R7C-2` |
| Task ids | `orch new --id` (CLI in a `make_env` state dir) | traversal / device name | `R7C-OK` |
| Write scopes | `scope.normalize_pattern`, `scope.in_scope`, broker `register_task` | traversal, absolute, UNC, empty/whitespace | `src/a.py`, `tests/*.py`, `docs/**`, reports |
| Worktree / branch | `orch.BRANCH_RE`, broker `register_task`, `orch new --branch` | traversal, absolute, UNC, `a..b`, ADS, space, mixed separators, empty, NUL, >80, >32k | `r7c-ok`, `feature/ok`, `fix/bug-1`; derived worktree under `worktree_parent` |
| File API | `api.Backend._safe_path` and the live `GET …/tasks/T1/file?path=` route (`test_api`'s `served`/`get`) | traversal, absolute, `\\?\`, ADS, NUL → 400; `/x`, UNC, device names → 404 (confined) | `src/app.py` → 200, `trust: untrusted` |
| Preview names | `previews.parse_previews`, `PreviewManager.start` | full hostile set | `web`, `api-1`, `a`; legitimate start reaches `ready` |
| Checkpoint locators | `checkpoints.create_anchor` (stat-only locator) | absent traversal/absolute/device-path/ADS/trailing-dot/space/mixed/empty/over-long | real synthetic transcript is recorded with `exists_at_capture: true` |

Checks are in-process or use the existing stub launcher. The only HTTP is the loopback server behind the existing
`served` fixture; no provider CLI, no outbound network, no install.

## Decisions made alone (and why)

1. **Reused existing helpers instead of duplicating them.** `served`/`get` from `test_api`, `conn`/`repo`/
   `transcript`/`make` from `test_checkpoints`, and `_spec`/`_manager`/`_ok_get`/`_Handle` from `test_previews`.
   That keeps the new file in the style of `tests/test_security_d72.py` and exercises the same fixtures the
   surface owners use.
2. **UNC locator omitted for the checkpoint surface only.** `checkpoints.py` would `os.stat` a real
   `\\server\share\x`, which can start an SMB lookup; the assignment forbids network access. The device-path form
   `\\?\C:\__dcc_absent_transcript__` covers the UNC syntax with no server lookup. UNC is exercised on every other
   surface, where it is refused before any filesystem access.
3. **Absolute `C:\x` not sent through `orch new`.** `make_task.build` writes the prompt to
   `PROMPTS / f"{tid}.md"`; an absolute id would target the drive root outside `tmp_path`. Absolute ids are covered
   where the validator runs before any write (`TASK_ID_RE` and the broker). The relative traversal `../escape`
   demonstrates the same missing check while staying inside `tmp_path`.
4. **`commands.TASK_RE` accepting `..` and `x.` is not claimed as a defect.** It only gates a registry lookup and
   never forms a path. Those two values are excluded from the command-validation refused set with a comment.
5. **Device-like branch `con.txt` not claimed.** `git check-ref-format --branch con.txt` accepts it as a ref name, so
   a refusal would be a policy choice, not a validator bug. Only `x.` (which git itself rejects) is xfailed.
6. **Long inputs use short pytest ids.** `pytest` puts the parametrize id into `PYTEST_CURRENT_TEST`; a 33k-character
   id made pytest error with "environment variable is longer than 32767 characters". The values are unchanged; only
   the ids are shortened.

## Commands run and results (measured in this session)

Whole suite, from the repo root, with `DCC_DATA_ROOT`, `ADCC_ROLE` and `ADCC_TASK_ID` unset:

```
python -m pytest -q
1120 passed, 10 xfailed in 628.67s (0:10:28)   exit 0
```

The new file alone:

```
python -m pytest tests/test_hostile_paths.py -q -rx
123 passed, 10 xfailed in 34.63s                exit 0
```

`git check-ref-format --branch` was used to ground the `x.` defect: `x.` is rejected by git; `con.txt`, `CON`,
`feature/ok` and `x` are accepted.

## Defects found (all kept as `xfail(strict=True)`)

1. **`orch new --id` does not validate the id (path traversal outside the prompt directory).**
   Input `../escape`. `make_task.build` writes `PROMPTS / "../escape.md"` and `orch new` exits 0, creating
   `<state>/escape.md` (one level above `<state>/prompts`) and registering task `../escape`. Observed:
   `added ../escape (READY)`. Test: `test_new_task_id_cannot_escape_the_prompt_directory`.
2. **`orch new --branch` does not validate the branch (worktree path escape).**
   Input `../../../../escape`. The stored worktree is `<ws>/wt-../../../../escape`, which resolves outside
   `worktree_parent`. Test: `test_new_task_branch_cannot_escape_the_worktree_root`.
3. **`TASK_ID_RE` accepts reserved Windows device names.**
   Inputs `CON`, `NUL`, `COM1`. A task id becomes the prompt file name (`<state>/prompts/<id>.md`); on Windows
   `NUL.md`/`CON.md` resolve to the device, so the recorded `prompt_file` is not a regular file (`NUL.md` reads as
   empty; `CON.md` is the console). Test: `test_task_id_regex_refuses_windows_reserved_device_names` (3 cases).
4. **The principal broker accepts a branch name that git itself rejects.**
   Input `x.`. `BRANCH_RE` (lowercase-leading, `.` allowed) accepts it, but
   `git check-ref-format --branch x.` fails (trailing dot). The task is registered and can only fail later at
   `git worktree add`. Test: `test_broker_refuses_a_branch_name_git_itself_rejects`.
5. **Checkpoint locator with an embedded NUL raises an uncaught `ValueError`.**
   Input `"a\x00b"`. `_text` accepts it, `os.stat` raises `ValueError: embedded null character in path`, and
   `_transcript_metadata` catches only `FileNotFoundError`/`OSError`, so the caller gets `ValueError` instead of a
   stable `CheckpointRefused`. Test: `test_checkpoint_locator_nul_byte_is_a_stable_refusal`.
6. **Checkpoint locator accepts a directory or a character device as a transcript.**
   Inputs `..`, `NUL`, `CON`. `_transcript_metadata` only checks that `os.stat` succeeds; it records
   `exists_at_capture: true` with `path_hint` `..`/`NUL`/`CON`, `kind: unknown`, size 0. Test:
   `test_checkpoint_locator_refuses_directories_and_devices` (3 cases).

## Wiring requests (protected files; not changed here)

- `src/command_center/make_task.py` `build()`: validate `ns.id` with `orch.TASK_ID_RE`, `ns.branch` with
  `orch.BRANCH_RE` plus a `..` check (as the broker already does), and derive the prompt file from a sanitised id.
- `src/command_center/orch.py` `TASK_ID_RE`: reject Windows reserved device names (`CON`, `PRN`, `AUX`, `NUL`,
  `COM1..COM9`, `LPT1..LPT9`, with or without an extension) when the id is used as a filename.
- Branch validation: use `git check-ref-format --branch` (or an equivalent rule that rejects a trailing dot,
  `.lock`, control characters, `..`) before `add_task`/`worktree add`.
- `src/command_center/checkpoints.py` `_transcript_metadata`/`create_anchor`: catch `ValueError` from `os.stat`
  (embedded NUL) and map it to `INVALID_INPUT`; require `stat.S_ISREG(st.st_mode)` before accepting a locator so a
  directory or device is `TRANSCRIPT_UNAVAILABLE`.

## Limitations

- The whole suite takes about 10.5 minutes in this environment, so the assignment's heavy lane applies. Running
  `orch.py heavy acquire --package R7C …` was **refused by the privacy guard** ("recursive enumeration of the user
  profile root (inside a script the command runs)"). Per AGENTS.md I did not work around the guard; the suite was
  run directly instead and its own exit code (0) gated the result. No heavy-lane lease was taken or released.
- Two earlier whole-suite attempts: the first exceeded a 15-minute tool cap at ~930/1130 tests; a second completed
  in 628.67 s. The long run is the test suite's normal duration here (git-heavy tests such as `test_safeint.py`
  alone take ~50 s), not a hang in the new file (34.63 s alone).
- No web access was needed or used; no provider was called; nothing was installed.
- The checkpoint tests run from `tmp_path` so relative hostile locators hit an empty directory; absolute `C:\x`
  was not used as a checkpoint locator because its existence is not guaranteed on another machine.

## Open questions

- Whether a trailing dot (`x.`) or a Windows device name should be rejected for *branch* names as policy, even
  where `git check-ref-format` accepts the device name. This report only claims the `x.` mismatch (git rejects it).
