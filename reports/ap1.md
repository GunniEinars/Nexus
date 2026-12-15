# AP1 — Autopilot preflight checklist

## What changed and why

Plan APP_VISION_GAP §7.1 says Start should show a preflight first. Added a pure checklist module and its tests.

- `src/command_center/autopilot_preflight.py`: standard-library only, no I/O, no clock, no environment. `check(facts)` returns `{"ok": bool, "items": [...]}` with the fixed six-item order `principal_wakes`, `keys_present`, `toolchain`, `preconditions`, `budget`, `run_until`. Each item has `key`, plain-English `label`, `state` (`ok`/`warn`/`fail`) and an owner-facing `detail` with no internal ids or decision numbers. `ok` is true only when no item fails; warnings are allowed. Missing or malformed facts never raise: they become `warn` with detail `not reported`, except malformed/missing `run_until`, which fails.
  - `principal_wakes`: fails when paused or parked (parked detail names the until time), warns on 0–2 activations left or when unreported, ok otherwise.
  - `keys_present`: compares only `is True` on `facts["keys"]` for each provider in `facts["providers"]`; fails naming each missing provider, never prints values.
  - `toolchain`: fails naming each missing tool in `facts["needs"]`; ignores tools not needed.
  - `preconditions`: consumes the `preconditions.check` output shape (`ok` plus `missing` entries with `requires`/`reason`), fails listing at most five missing items (preferring the plain-English reason) and appends an "(and N more)" count.
  - `budget`: fails at `deepseek_usd_left <= 0`, warns below 10% of `deepseek_usd_cap`, ok otherwise; missing/non-numeric left warns `not reported`; absent cap still reports the remaining amount as ok.
  - `run_until`: accepts `back`, `hours`, `budget`, `done`; fails on unknown kind, missing/non-numeric/non-positive hours for `hours`, or malformed setting.
- `tests/test_autopilot_preflight.py`: 62 test cases covering the all-good run (six ok items, fixed order; D26 legitimate path), each item's fail/warn/ok cases, key values never appearing in output (including a secret-looking string passed as a value), malformed inputs not raising, and the fixed item order.

## Decisions made alone

- **Report filename:** the assignment body names `reports/ap1.md` and the commit list names `reports/ap1.md`, while the generic finish section says `reports/AP1.md`. On this case-insensitive checkout they are the same path; committed path is `reports/ap1.md`.
- **Malformed `keys`/`providers`/`toolchain`/`needs`:** a fact container that is not the expected type, or a list containing non-string entries, is treated as missing/malformed and becomes `warn` `not reported`.
- **Truthy non-boolean values:** key presence and tool presence require literal `True` (`is True`), so strings/ints are not mistaken for configured keys/tools.
- **Budget without a cap:** if `deepseek_usd_left` is numeric and positive but the cap is missing or non-positive, the low-budget check cannot be computed, so the item is `ok` and reports the amount left.
- **DECISIONS.md:** the assignment restricts the commit to three files, so no `docs/DECISIONS.md` entry was added; the principal may append one during integration.

## Commands and results

- `python -m pytest -q tests/test_autopilot_preflight.py`
  - Attempts 1–3 (including after a 20 s wait) exited 4 with the repository's D144 host-heavy-lane guard (`the host heavy lane is held by ...; ad-hoc tests wait for it`); no tests ran. The guard was not bypassed.
  - Next run after waiting: **62 passed in 0.40s**, exit code 0 (no failed, skipped or error counts printed).
- The full repository suite was not run: the assignment scopes this task to the new module and its test file; the principal re-runs tests during integration.

## Limitations and open questions

- The module is not yet wired into the Start flow or any API; the assignment only asked for the pure checklist module and tests.
- No full-suite regression run was performed in this session.

## Fix 1

- Corrected the `run_until` "back" detail to "Run until you are back." (owner-addressed wording; the other three modes unchanged) and added `test_run_until_back_detail_is_exact_owner_wording` asserting the exact detail.
- `python -m pytest -q tests/test_autopilot_preflight.py`: first attempt exited 4 under the D144 host-heavy-lane guard (no tests ran, guard not bypassed); after waiting, **63 passed in 0.52s**, exit code 0.
