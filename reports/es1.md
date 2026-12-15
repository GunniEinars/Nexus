# ES1 — expiring runtime settings

## Changed

- `src/command_center/runtime_settings.py`:
  - Added `_is_expiring(value)`: recognises the envelope `{"value": v, "expires_utc": iso, "revert_to": v?}` only when
    it is a dict whose keys are a subset of those three and that has both `value` and `expires_utc`; a plain
    `host_map` dict therefore still passes through untouched.
  - Added `_parse_utc(text)`: parses ISO-8601 (including a trailing `Z`), rejects naive datetimes and non-strings,
    normalises aware values to UTC.
  - Added `split_expiring(values) -> (plain, expiring)`: plain values unchanged; envelope yields its bare `value` in
    `plain` and `{"expires_utc": ..., "revert_to": <revert_to or None>}` in `expiring`.
  - Extended `validate(settings, now: datetime | None = None)`: plain values follow the existing `_check` path
    unchanged; expiring envelopes validate the inner `value` and optional `revert_to` with `_check`, require
    `expires_utc` to be an aware ISO-8601 datetime strictly in the future relative to `now` (default: current UTC),
    with errors in the existing `"<key>: ..."` style.
  - Added `due_reverts(expiring, now)`: keys whose `expires_utc <= now`, mapped to `revert_to` or `None` when absent.
  - `apply()` untouched.
- `tests/test_runtime_settings_expiring.py`: regression tests for plain validation (D26 behaviour), valid expiring
  form (including `Z` suffix and host_map payload), bad inner value/revert_to, past/equal/malformed `expires_utc`,
  naive `expires_utc`, `split_expiring`, and `due_reverts` before/at/after expiry with and without `revert_to`.
- `reports/es1.md`: this report.

## Decisions made alone

- Envelope detection requires a dict with `"value"` and `"expires_utc"` and no other keys beyond `value`,
  `expires_utc`, `revert_to`, to avoid confusing a `host_map` plain value for an expiring envelope.
- `split_expiring` always emits both keys in each `expiring` entry, using `revert_to: None` when absent; `None`
  means "revert to default" per the spec.
- `expires_utc` accepts any timezone-aware ISO-8601 datetime and normalises it to UTC (a trailing `Z` is accepted);
  naive datetimes and non-string values are refused with `"<key>: expires_utc must be an aware UTC ISO-8601
  datetime"`. Past/equal timestamps are refused with `"<key>: expires_utc must be in the future"`.
- A naive `now` supplied to `validate`/`due_reverts` is treated as UTC; callers normally pass an aware datetime.
- No `docs/DECISIONS.md` entry was added because the assignment restricts commits to the three named files; that
  documentation update remains a follow-up for the principal.

## Commands and results (final head)

Environment note: the default `python` on the worker shell resolves to a WindowsApps Store alias whose
`sys.executable` is rewritten under the sandbox `USERPROFILE`, which breaks tests that spawn `sys.executable`
(`FileNotFoundError`). Prepending the run's `ES1\bin` shim (Python 3.14.10) avoids that environment defect. (The
first raw-alias run reported 4 failed, 8 passed: 3 existing subprocess-spawning tests failed with that
`FileNotFoundError`, and 1 of my new tests failed due to a mistaken assertion in my test, which I corrected.)

- `$env:Path = "C:\Users\goe\.nexus-agents\dcc-auto\ES1\bin;$env:Path"; python -m pytest -q tests/test_runtime_settings_expiring.py tests/test_runtime_settings.py`
  → 12 passed, 0 failed, exit code 0.
- `& "C:/Users/goe/.nexus-tools/python/3.14.10/python.exe" -m pytest -q tests/test_runtime_settings_expiring.py tests/test_runtime_settings.py`
  → 12 passed, 0 failed, exit code 0.
- Heavy lane was acquired via the broker for this package before running tests and released afterwards.

## Limitations / open questions

- `apply()` still writes whatever it is given; supervisor wiring (writing only plain values and reverting due keys
  via `due_reverts`) is intentionally left to the principal.

## Fix 1

- `validate(settings, now=None, *, allow_expiring=False)`: the default (`False`, what `commands.py` uses) no longer
  recognises the expiring envelope, so it falls through to `_check` and is refused with the exact same wrong-type
  message as before this task (e.g. `max_auto_retries must be a whole number from 0 to 10`). Only
  `allow_expiring=True` enables envelope validation; `split_expiring`, `due_reverts` and `apply()` are unchanged.
- Tests updated: added `test_default_validate_still_refuses_expiring_envelopes_as_wrong_typed_values` covering int,
  bool and int_list keys plus an explicit `allow_expiring=False`; the existing expiring-form tests now pass
  `allow_expiring=True` and still cover valid envelopes, bad inner value/`revert_to`, past/equal/malformed and naive
  `expires_utc`. Plain-value D26 cases are unchanged.
- Commands run (final head of fix 1):
  - `python -m pytest -q tests/test_runtime_settings_expiring.py tests/test_runtime_settings.py` (raw WindowsApps
    alias in the sandbox): 3 failed, 10 passed, exit code 1 — only the 3 existing tests that spawn
    `sys.executable` failed with `FileNotFoundError` due to the sandbox `USERPROFILE` alias defect; all 9 tests in
    `test_runtime_settings_expiring.py` passed.
  - `$env:Path = "C:\Users\goe\.nexus-agents\dcc-auto\ES1\bin;$env:Path"; python -m pytest -q tests/test_runtime_settings_expiring.py tests/test_runtime_settings.py`
    → 13 passed, 0 failed, exit code 0.
