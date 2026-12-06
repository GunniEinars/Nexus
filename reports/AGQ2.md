# AGQ2 Report — Antigravity Usage Parser Edge-Case Tests

## Summary
Added `tests/test_agy_usage_edges.py` with six unit tests covering edge cases in `agy_adapter._usage_remaining` and `agy_adapter.entitlement_check` (`src/command_center/agy_adapter.py`). No source files were modified.

## Changes
- **Added `tests/test_agy_usage_edges.py`**:
  1. `test_several_pools_lowest_remaining_percentage_decides`: verifies that with multiple pools on separate rows, `_usage_remaining` returns the lowest percentage (`12.5` when pools are `80%`, `12.5%`, `100%`) and `entitlement_check` returns `None`, while a `0%` lowest pool causes `entitlement_check` to return `"entitlement_exhausted"`.
  2. `test_decimal_percentage_is_parsed`: verifies that `37.5%` is parsed as `37.5` and passes `entitlement_check` (`None`).
  3. `test_trailing_spaces_and_blank_lines_are_tolerated`: verifies that leading/intervening/trailing blank lines and trailing spaces/tabs on rows are tolerated.
  4. `test_missing_percentage_column_makes_output_unverified`: verifies that a row with a missing or empty percentage column (alone or alongside a valid row) causes `_usage_remaining` to return `None` and `entitlement_check` to return `"entitlement_unverified"`.
  5. `test_extra_fifth_column_makes_output_unverified`: verifies that a row with an extra fifth tab-separated column (alone or alongside a valid row) causes `_usage_remaining` to return `None` and `entitlement_check` to return `"entitlement_unverified"`.
  6. `test_nonzero_exit_mentioning_not_logged_in_yields_not_logged_in`: verifies that non-zero exit codes whose output mentions `"not logged in"` (case-insensitively) return `"not_logged_in"`.

## Decisions
- Imported `agy_adapter` directly as `import agy_adapter`, matching `tests/test_agy_adapter.py`.
- Used `entitlement_check(lambda argv: (code, text))` with literal strings only; no real `agy` process was executed.
- Tested both `_usage_remaining` and `entitlement_check` directly in each relevant case so both the parser return value and the fail-closed entitlement decision are verified.

## Verification
- `python -m pytest -q tests/test_agy_usage_edges.py`: `6 passed in 0.04s` (exit code `0`).

## Limitations / Open Questions
- Only `tests/test_agy_usage_edges.py` was run (per task verification instruction); the full `pytest` suite was not run.
