# QACP1 — edge-case tests for the principal activation allowance

## Status: complete (AWAITING_REVIEW)

Added `tests/test_allowance_edges.py` with the five required edge cases for `allowance.effective` and
`allowance.report`. All five pass. No source file was changed; no existing test was changed.

## What changed

- **New file `tests/test_allowance_edges.py`** (the only source file created). It imports `allowance` exactly as
  `tests/test_allowance.py` does (the `tests/conftest.py` `sys.path` setup) and passes `now_local=` on every call,
  so nothing depends on the wall clock. Fixed reference time: `datetime(2026, 12, 7, 9, 30)`.

| # | Required case | Test |
|---|---------------|------|
| 1 | Temporary limit for another date ignored; permanent default applies | `test_temporary_limit_for_another_date_is_ignored_and_default_applies` |
| 2 | Temporary `limit` that is a bool or a string is ignored | `test_temporary_limit_with_bool_or_string_is_ignored` (bools `True`/`False`, strings `"100"`/`"20"`) |
| 3 | Missing `architect_max_activations_per_day` falls back to `allowance.DEFAULT_DAILY` | `test_missing_default_falls_back_to_default_daily` |
| 4 | `report` on an empty state folder: 0 consumed, full allowance remaining, empty history | `test_report_on_empty_state_folder_reports_zero_consumed_full_remaining_empty_history` |
| 5 | `report` counts only activations whose time starts with the effective date | `test_report_counts_only_activations_on_the_effective_date` |

- **`reports/QACP1.md`** — this report.

## Decisions made without the owner

- **Test 4 uses an existing but empty state directory** (created with `mkdir`), matching the wording "empty state
  folder"; `_read` returns `None` for the absent activations file, so `report` yields the empty result.
- **Test 2 also asserts a well-formed integer is still accepted** on the correct date, so the test cannot pass by
  ignoring every temporary limit.
- **Test 5 asserts `history` length as well**, documenting that history still lists every retained activation while
  `consumed` is date-filtered.
- **No `xfail` was needed.** All five required behaviours match `src/command_center/allowance.py` as written; the
  tests pass against the unmodified source.

## Commands run and results

Run from the task worktree on branch `qacp1-allowance-edges`:

```
python -m pytest -q tests/test_allowance_edges.py
.....                                                                    [100%]
5 passed in 36.40s
```

Counts: 5 passed, 0 failed, 0 skipped, 0 errors, exit code 0.

`git status --short` before the run showed only the two intended new files:

```
?? reports/QACP1.md
?? tests/test_allowance_edges.py
```

## Limitations / open questions

- None affecting correctness. The tests exercise only the documented `effective`/`report` contracts in
  `src/command_center/allowance.py`; they do not touch the supervisor or event pipeline.
