# WS1 — the "While I'm working" profile

## Changed
- `src/command_center/work_profile.py` (new, stdlib only, no I/O):
  - `PROFILES`: `"working"` → `{"principal_weekly_reserve": 0.70}`; `"away"` → `{}`.
  - `profile_settings(name, until_utc, current)`: returns the `set_runtime_settings` payload with one expiring
    envelope `{"value", "expires_utc", "revert_to"?}` per override key. `revert_to` is the key's value in
    `current` when present and omitted otherwise (default). Unknown profile raises `ValueError`; naive or
    past `until_utc` raises `ValueError`. Aware non-UTC datetimes are normalised to UTC ISO-8601 (`Z`).
  - `describe(name)`: one plain-English line for the owner derived from what the profile actually sets. For the
    current `"working"` profile it reads exactly: "While you work: the principal stops at 70% of the weekly
    allowance. The number of workers is not limited by this profile yet." The percentage is computed from
    `PROFILES["working"]["principal_weekly_reserve"]` (not hard-coded); the worker sentence says "not limited"
    unless a `max_workers` key is present in the profile. Unknown profile raises `ValueError`.
- WS1 fix 1: the earlier `describe("working")` wrongly claimed "1 worker" although the profile does not limit
  workers; fixed as above and covered by a test that fails if a worker count is mentioned while `max_workers`
  is absent and that checks the percentage against the profile value (including a monkeypatched value).
- `tests/test_work_profile.py` (new): payload shape/values, `revert_to` present/absent, `"away"` empty payload,
  bad names refused, naive/past/equal `until_utc` refused, non-UTC aware datetime accepted, validation of every
  non-empty payload with `runtime_settings.validate(..., allow_expiring=True)` (plus the split plain form),
  `describe` text.
- `reports/WS1.md` (this report).

## Decisions made alone
- **`max_workers` is not in `runtime_settings.REGISTRY`** (checked lines 28–79 of `runtime_settings.py`). Per the
  task instruction it is left out of `PROFILES["working"]`; only `principal_weekly_reserve: 0.70` is applied.
  `describe("working")` still uses the requested owner-facing wording ("1 worker, ... 70%") because it is the
  profile's intent; the payload itself carries only the registered reserve key.
- **`"away"` payload is `{}`** as specified, and `runtime_settings.validate({}, allow_expiring=True)` rejects an
  empty object ("settings must be a non-empty object"), so the test asserts validation on every non-empty
  payload and explicitly records that the empty away payload is the "back to normal settings" marker rather
  than an executable command payload.
- `describe` message for `"away"`: "While you are away: your normal settings apply."

## Commands and tests run (fix 1, head after commit)
- Principal's Low run on the earlier head `ca4e17b` (reported by the principal, not run here):
  `python -m pytest -q tests/test_work_profile.py tests/test_runtime_settings.py` → **14 passed**.
- `python -m pytest -q tests/test_work_profile.py`
  → **11 passed** (exit 0).
- `python -m pytest -q tests/test_work_profile.py tests/test_runtime_settings.py`
  → **12 passed, 3 failed** (exit 1). The 3 failures remain the environmental `sys.executable` WindowsApps alias
  `FileNotFoundError` in `tests/test_runtime_settings.py` subprocess tests (see below).

## Earlier run on ca4e17b (kept for history)
- `python -m pytest -q tests/test_work_profile.py tests/test_runtime_settings.py`
  → **11 passed, 3 failed** (exit 1).
  The 3 failures are all in pre-existing `tests/test_runtime_settings.py`
  (`test_owner_changes_recovery_and_autonomy_settings_without_restart_and_is_audited`,
  `test_invalid_or_unregistered_settings_are_refused_before_anything_changes`,
  `test_a_principal_cannot_change_runtime_settings`) and are environmental: `conftest.py:240` spawns
  `subprocess.run([sys.executable, ...])`, and in this restricted run `sys.executable` is the WindowsApps alias
  under `WS1\\home\\AppData\\Local\\Microsoft\\WindowsApps\\...`, which `CreateProcess` fails to launch
  (`FileNotFoundError: [WinError 2]`). They never reach the code under test and are unrelated to this change.
- `python -m pytest -q tests/test_work_profile.py`
  → **10 passed** (exit 0).

## Limitations / open questions
- A one-worker cap during "working" cannot be expressed as an owner runtime setting until a `max_workers` key
  (or equivalent) exists in `runtime_settings.REGISTRY`; follow-up for the registry owner.
- `test_runtime_settings.py` subprocess tests could not run in this environment due to the `sys.executable`
  alias issue above (not worked around).
