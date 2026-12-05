# T7B — The local API states which runtime it serves

## What changed

- **`src/command_center/api.py`**
  - Added module attribute `_MODULE_PATH = Path(__file__)`: the file this module was loaded from, kept as an
    attribute so a test can point the helper at a fake runtime path without copying the module.
  - Added `Backend.api_runtime(module_path=None) -> {"serving", "promoted", "stale"}`:
    - `serving`: the first path component under `<data root>/runtime/` when the resolved module path lies there,
      else `None`. Resolved paths are compared component-wise with `os.path.normcase`, so the comparison is
      case-insensitive on Windows while the returned id keeps its on-disk case.
    - `promoted`: `runtime` from `<data root>/runtime/current.json` when it is a non-empty string, else `None`.
    - `stale`: `True` only when both are non-`None` and the ids differ.
    - Never raises: any error (missing/unreadable/corrupt `current.json`, odd/non-path input, resolution errors)
      leaves the affected value `None` and `stale` `False`.
  - `GET /v1/health` now includes `"runtime": <that dict>`; the response stays 200 in every case.
  - `GET /v1/projects/{id}/snapshot` now includes `"api_runtime": <same dict>` (the principal's extension so the
    desktop, which polls the snapshot and never calls `/v1/health`, can surface a stale API without a bridge
    change). No other snapshot field or route changed; authentication, the token and response shapes elsewhere are
    untouched.
- **`tests/test_api.py`**: 11 added cases (7 test functions, one parametrized ×5) covering:
  - running from `<tmp root>/runtime/abc123/...` with `current.json` `abc123` → matching, `stale: false` (D26
    legitimate path, injected through `_MODULE_PATH`);
  - promoted `def456` → `stale: true`;
  - dev checkout outside `<root>/runtime/` → `serving: null`, `promoted` known, `stale: false`;
  - missing / corrupt / non-object / non-string / empty runtime → `promoted: null`, `stale: false`;
  - odd paths (module outside the root, root without `runtime/`) → nulls, no raise;
  - `/v1/health` and `/v1/projects/{id}/snapshot` carry the same block and both stay 200 after a later promotion
    makes them stale;
  - missing then corrupt `current.json` leaves health and snapshot 200 with null promoted values.
- **`reports/T7B.md`**: this report.

No other files were touched. `git status` after the code commit showed only the report pending.

## Decisions made alone (and why)

1. **Module path injected both ways.** `api_runtime` accepts an optional `module_path` parameter and otherwise
   reads the module attribute `_MODULE_PATH`. Tests use both: the attribute path for the "real" matching case (so
   the attribute is exercised as production uses it) and the parameter for the remaining edge cases. This keeps
   the production path one call (`self.api_runtime()`) with no copy of the module.
2. **Component-wise `os.path.normcase` instead of string-prefix matching.** Comparing normalized `Path.parts` is
   case-insensitive on Windows, does not confuse `runtime/abc` with `runtime/abc123`, and keeps the returned id in
   its original case. On non-Windows `normcase` is the identity, so the behaviour is portable.
3. **`stale` uses exact id equality.** Runtime ids are lowercase hex values written by promotion; comparing them
   exactly matches the task's wording ("both are non-null and differ"). Path comparison stays case-insensitive.
4. **The snapshot call recomputes the block per request.** It reads only `current.json` plus `Path.resolve`; there
   is no cache to go stale and no new state. It is read-only and never raises, so it cannot change snapshot
   behaviour.
5. **No `docs/DECISIONS.md` entry.** The task's write scope is limited to `api.py`, `tests/test_api.py` and this
   report, so the required behaviour-change record was left for the principal (see Limitations).

## Commands run and results (this session)

All Python runs used the interpreter on `PATH` (`Python 3.12.10`) from the worktree root. Early runs piped output
through `tail`, so their shell exit code came from `tail`; the exit codes below are the pytest outcome (a failure
implies 1), and the last two runs were re-run (or run) with `echo "pytest_exit=$?"` to measure them directly.

- `python -m pytest tests/test_api.py -q` → **26 passed in 19.82s** (exit 0); re-run after the report commit with a
  measured exit → **26 passed in 21.94s, `pytest_exit=0`**.
- `python -m pytest -q`, first attempt with only `DCC_DATA_ROOT` unset → **8 failed, 494 passed, 1 warning in
  507.22s (0:08:27)**. The failures were all supervisor/owner-command tests
  (`test_authority_commands`, `test_goals`, `test_profiles`, `test_security_d72`) and were caused by the
  supervisor-injected worker environment (`ADCC_TASK_ID`, `ADCC_CONFIG`, …), which makes owner commands refuse; the
  same tests pass once those variables are cleared (see next lines). Not a code failure, but the counts are
  reported as printed.
- Re-ran the eight failing node ids together → **8 failed in 222.65s**; one of them alone
  (`test_profiles.py::test_set_execution_command_validates_stores_and_resets`) → **1 failed in 1.45s**; the same
  test after clearing `ADCC_CONFIG ADCC_STATE_DIR ADCC_ATTEMPT ADCC_SLOT ADCC_DONE_FILE ADCC_TASK_ID
  DCC_PROJECT_ID DCC_RUNTIME ADCC_ROLE` (and `DCC_DATA_ROOT`) → **1 passed in 5.44s**. This isolates the cause to
  the ambient worker environment, not the T7B change.
- `python -m pytest -q` with `DCC_DATA_ROOT` **and** the supervisor-injected `ADCC_*` / `DCC_PROJECT_ID` /
  `DCC_RUNTIME` variables unset, after the code/test commit `a946b1c` → **502 passed in 304.05s (0:05:04),
  `pytest_exit=0`**. This is the authoritative whole-suite receipt for the final head.

## Limitations and open questions

- The run command's documented heavy lane
  (`orch.py heavy acquire --package T7B …`) was attempted but the privacy guard refused it as touching a protected
  location ("recursive enumeration of the user profile root (inside a script the command runs)"). Per the guard
  rules I did not work around it, so the full suite ran single-lane. It finished in ~5–6 minutes, just over the
  5-minute heavy-lane threshold.
- The suite needed more than `DCC_DATA_ROOT` unset to be hermetic in this worker: the supervisor exports
  `ADCC_CONFIG`, `ADCC_STATE_DIR`, `ADCC_ATTEMPT`, `ADCC_SLOT`, `ADCC_DONE_FILE`, `ADCC_TASK_ID`, `DCC_PROJECT_ID`
  and `DCC_RUNTIME`, and several tests refuse owner commands when those are present. The principal's own re-run
  should clear them too (or run outside a managed worker) to reproduce **502 passed**.
- `docs/DECISIONS.md` was not updated because it is outside the T7B write scope; a one-line entry recording the
  new health/snapshot field belongs there and is the principal's to add at integration.
- Unchanged, unadded fields are out of scope: no T7C desktop changes were made here.
